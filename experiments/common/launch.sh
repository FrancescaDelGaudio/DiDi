# Launchers of the five systems. Source from a run.sh, inside a Slurm allocation (sbatch / salloc).
#
#   <system>_build_index DATASET NODES          build the index into $INDEX_DIR/<system>/<DATASET>_<NODES>n
#   <system>_search      DATASET NODES OUT [RUN...]
#                                               one process launch per search configuration; RUN in the
#                                               format of didi.py runs (default: all runs of search.yaml)
# Environment knobs used by the experiments:
#   DRY_RUN=1        print the commands instead of running them
#   VARIANT=...      binary variant (gp-ann: l2/mips/mpi_l2/rdma_l2; pyramid: mpi/rdma; cotra: Np/8p_prof;
#                    harmony: release/instr)
#   QUERY_FBIN_OVERRIDE / GT_OVERRIDE / GT_COTRA_OVERRIDE / PYR_QUERY / PYR_GT / HMY_DATASET
#                    replace the query set and its ground truth (skewed workloads, experiment 7)
#   EXTRA_ENV="A=1 B=2"   extra environment for the launched processes (e.g. GP_COMM_ONLY=1)
#
# The command lines reproduce the ones of the paper runs (see configs/ and experiments/*/params.yaml).

COMMON="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DIDI="python3 ${COMMON}/didi.py"
CORES_PER_NODE="${CORES_PER_NODE:-$(nproc)}"

log()  { echo "[$(date -Is)] $*"; }
run()  { if [[ "${DRY_RUN:-0}" == 1 ]]; then echo "+ $*"; else log "+ $*"; "$@"; fi; }
runlog() { local f=$1; shift; if [[ "${DRY_RUN:-0}" == 1 ]]; then echo "+ $* > $f"; else log "+ $* > $f"; "$@" > "$f" 2>&1; fi; }
load_kv() { local l; while IFS= read -r l; do [[ -n "$l" ]] && export "$l"; done < <($DIDI "$@"); }
hosts()   { if [[ -n "${HOSTS:-}" ]]; then tr ',' '\n' <<< "$HOSTS"; else scontrol show hostnames "${SLURM_JOB_NODELIST:?run inside a Slurm allocation or set HOSTS}"; fi; }
host_list() { hosts | head -n "$1" | awk '{printf "%s%s:1", (NR > 1 ? "," : ""), $1}'; }
mkd()     { [[ "${DRY_RUN:-0}" == 1 ]] || mkdir -p "$@"; }
apply_extra() { local v; for v in ${EXTRA_ENV:-}; do export "${v?}"; done; }      # call before extra_x
extra_x()  { local v; for v in ${EXTRA_ENV:-}; do printf -- '-x %s ' "${v%%=*}"; done; }
idx_dir()  { echo "${INDEX_DIR:?}/$1/$2_$3n"; }

# ---------------------------------------------------------------------------------------------- GP-ANN*
gp_metric() { load_kv dataset "$1"; if [[ "$METRIC" == ip ]]; then echo mips; else echo l2; fi; }

gp-ann_build_index() (  # DATASET NODES
  local ds=$1 n=$2 m; load_kv dataset "$ds"; load_kv index gp-ann "$ds" "$n"; m=$(gp_metric "$ds")
  local dir; dir=$(idx_dir gp-ann "$ds" "$n"); mkd "$dir"
  local part="${dir}/base.partition.k=${n}.GP.o=${OVERLAP}"
  export PARTITION_EPS="$EPS" OMP_NUM_THREADS="${BUILD_THREADS:-$CORES_PER_NODE}"
  # 1) overlapping graph partition (one node, all cores)
  run srun -n 1 -N 1 --cpu-bind=cores "${BUILD_DIR}/gp-ann/${m}_tools/Partition" \
    "$BASE_FBIN" "${dir}/base.partition" "$n" GP "$KAMINPAR" "$OVERLAP" "$PARTITION_MODE" \
    "$((MEMORY_BUDGET_GB * 1024 * 1024 * 1024))"
  # 2) routing index (KRT + HNSW), written next to the partition as <partition>.routing_index
  run srun -n 1 -N 1 --cpu-bind=cores "${BUILD_DIR}/gp-ann/${m}_tools/QueryAttribution" \
    "$BASE_FBIN" "$QUERY_FBIN" "$GT" 10 "$part" "${dir}/qa" GP "$n"
  # 3) the shard HNSWs are built by DistributedBench at the first search and cached in ${dir}/shards
)

gp-ann_search() (  # DATASET NODES OUT [nprobe ef]...
  local ds=$1 n=$2 out=$3; shift 3; load_kv dataset "$ds"; load_kv index gp-ann "$ds" "$n"
  local dir m variant; dir=$(idx_dir gp-ann "$ds" "$n"); m=$(gp_metric "$ds"); variant="${VARIANT:-$m}"
  local part="${dir}/base.partition.k=${n}.GP.o=${OVERLAP}" q="${QUERY_FBIN_OVERRIDE:-$QUERY_FBIN}" gt="${GT_OVERRIDE:-$GT}"
  local -a runs; if [[ $# -gt 0 ]]; then runs=("$@"); else mapfile -t runs < <($DIDI runs gp-ann "$ds" "$n"); fi
  # GP_SHARD_CACHE=0: every run builds its shard graphs in memory before the timer, as in the paper runs of experiments 2 and 7;
  # otherwise they are loaded from the cache written by experiment 1, as in the paper runs of experiments 3-5
  export QA_THREADS="${THREADS:-16}" GP_SHARD_INDEX_DIR=""; mkd "$out"
  [[ "${GP_SHARD_CACHE:-1}" == 1 ]] && { GP_SHARD_INDEX_DIR="${dir}/shards"; mkd "$GP_SHARD_INDEX_DIR"; }
  local r np ef x; apply_extra; x=$(extra_x)
  for r in "${runs[@]}"; do
    read -r np ef <<< "$r"
    runlog "${out}/gp_np${np}_ef${ef}.log" mpirun -n "$n" --host "$(host_list "$n")" -x LD_LIBRARY_PATH -x PATH -x QA_THREADS -x GP_SHARD_INDEX_DIR $x \
      --map-by ppr:1:node --bind-to none \
      "${BUILD_DIR}/gp-ann/${variant}_np${np}/DistributedBench" "$BASE_FBIN" "$q" "$gt" 10 \
      "$part" "${part}.routing_index" "$ef"
  done
)

# ---------------------------------------------------------------------------------------------- Pyramid*
pyr_bin() {  # DATASET NODES -> bug binary name
  case "$1" in DEEP*) echo "bug_$2_k10" ;; TTI*) echo "bug_mips_$2_k10" ;; MSMARCO*) echo "bug_msm_$2_k10" ;; esac
}
pyr_rankfile() {  # NODES FILE SHARED(0|1): shards 0..N-1 on the N nodes, sender N and receiver N+1 on nodes 0, 1
  local n=$1 f=$2 half=$((CORES_PER_NODE / 2)) all="0-$((CORES_PER_NODE - 1))" i; local -a h; mapfile -t h < <(hosts)
  [[ "${DRY_RUN:-0}" == 1 ]] && f=/dev/stdout
  [[ "$f" == /dev/stdout ]] || : > "$f"
  for ((i = 0; i < n; i++)); do
    if [[ $3 == 1 && $i -lt 2 ]]; then echo "rank $i=${h[i]} slot=0-$((half - 1))" >> "$f"; else echo "rank $i=${h[i]} slot=$all" >> "$f"; fi
  done
  if [[ $3 == 1 ]]; then
    echo "rank $n=${h[0]} slot=${half}-$((CORES_PER_NODE - 1))" >> "$f"; echo "rank $((n + 1))=${h[1]} slot=${half}-$((CORES_PER_NODE - 1))" >> "$f"
  else
    echo "rank $n=${h[0]} slot=$all" >> "$f"; echo "rank $((n + 1))=${h[1]} slot=$all" >> "$f"
  fi
}

pyramid_build_index() (  # DATASET NODES
  local ds=$1 n=$2; load_kv dataset "$ds"; load_kv index pyramid "$ds" "$n"
  local out; out=$(idx_dir pyramid "$ds" "$n"); mkd "$out"
  local B="${BUILD_DIR}/pyramid/mpi"
  # phase A (one node): clustering, meta-HNSW, KaHIP partition of the centroids
  if [[ "$MIPS" == 1 ]]; then
    local a=single_machine_mips; [[ "$SYMFIX" == 1 ]] && a=single_machine_mips_symfix
    run srun -n 1 -N 1 "$B/$a" --dim "$DIM" --num_centroid "$NUM_CENTROID" --num_subhnsw "$n" \
      --mips_sample_n0 "$MIPS_SAMPLE_N0" --mips_replica_r "$MIPS_REPLICA_R" -b "$PYRAMID_DIR/base.fvecs" --out_dir "$out/"
  else
    run srun -n 1 -N 1 "$B/single_machine" --dim "$DIM" --num_centroid "$NUM_CENTROID" --num_subhnsw "$n" \
      -b "$PYRAMID_DIR/base.fvecs" --out_dir "$out/"
  fi
  # phase B (N nodes + sender + receiver): one sub-HNSW per shard, all cores of every node
  mkd "$out/subset"   # bug writes subset/slave<i> there and does not create the directory
  pyr_rankfile "$n" "$out/rankfile.build" 0
  run mpirun -np $((n + 2)) --rankfile "$out/rankfile.build" --bind-to none -x LD_LIBRARY_PATH "$B/$(pyr_bin "$ds" "$n")" \
    --dim "$DIM" --num_centroid "$NUM_CENTROID" --num_subhnsw "$n" --wakeup_rate 10 \
    -b "$PYRAMID_DIR/base.fvecs" -q "$PYRAMID_DIR/query.fvecs" -g "$PYRAMID_DIR/gt_k10.lshbox" \
    --hnsw_dir "$out" --subset_dir "$out/subset" --centroids_file "$out/centroids" --cluster_file "$out/clusters" \
    --mode_code 1 --sender_ef 100 --slave_ef 100 --print_results 0
)

pyramid_search() (  # DATASET NODES OUT [K ef]...
  local ds=$1 n=$2 out=$3; shift 3; load_kv dataset "$ds"; load_kv index pyramid "$ds" "$n"
  local dir; dir=$(idx_dir pyramid "$ds" "$n")
  local q="${PYR_QUERY:-$PYRAMID_DIR/query.fvecs}" gt="${PYR_GT:-$PYRAMID_DIR/gt_k10.lshbox}"
  local -a runs; if [[ $# -gt 0 ]]; then runs=("$@"); else mapfile -t runs < <($DIDI runs pyramid "$ds" "$n"); fi
  mkd "$out"; pyr_rankfile "$n" "$out/rankfile" 1
  export OMP_NUM_THREADS="${THREADS:-16}"
  local r k ef x; apply_extra; x=$(extra_x)
  for r in "${runs[@]}"; do
    read -r k ef <<< "$r"
    runlog "${out}/pyr_K${k}_ef${ef}.log" mpirun -np $((n + 2)) --rankfile "$out/rankfile" --bind-to none -x LD_LIBRARY_PATH -x OMP_NUM_THREADS $x \
      "${BUILD_DIR}/pyramid/${VARIANT:-mpi}/$(pyr_bin "$ds" "$n")" \
      --dim "$DIM" --num_centroid "$NUM_CENTROID" --num_subhnsw "$n" \
      -b "$PYRAMID_DIR/base.fvecs" -q "$q" -g "$gt" \
      --hnsw_dir "$dir" --subset_dir "$dir/subset" --centroids_file "$dir/centroids" --cluster_file "$dir/clusters" \
      --mode_code 0 --sender_ef "$ef" --slave_ef "$ef" --wakeup_rate "$k" --print_results 0 \
     
  done
)

# ---------------------------------------------------------------------------------------------- Harmony
# Harmony keeps its index inside its benchmark directory: $DATA_DIR/<harmony name>/index (one per dataset).
# C++ runtime of the Harmony compiler (gcc >= 13) ahead of the older one of the MPI module
harmony_env() { export LD_LIBRARY_PATH="$(dirname "$("${CXX:?toolchain_harmony sets CXX}" -print-file-name=libstdc++.so)"):${LD_LIBRARY_PATH:-}"; }

harmony_build_index() (  # DATASET [NODES ignored]
  harmony_env; local ds=$1; load_kv dataset "$ds"; load_kv index harmony "$ds" 1
  export OMP_NUM_THREADS="${BUILD_THREADS:-$CORES_PER_NODE}"
  local idx="${DATA_DIR}/${HARMONY}/index/index_nlist_${NLIST}_opt_${OPT_LEVELS}_subNprobeRatio_${SUB_NPROBE_RATIO}.index"
  local stamp; stamp=$(mktemp); trap 'rm -f "$stamp"' EXIT
  # --train_only returns from main without MPI_Finalize, so mpirun exits with 1: success = index file rewritten
  run mpirun -np 1 --bind-to none "${BUILD_DIR}/harmony/release/bin/query" \
    --benchmarks_path "$DATA_DIR" --dataset "$HARMONY" --input_format fvecs --output_format bin \
    --mode original --block 0 --k 10 --nlist "$NLIST" --nprobes 1 --metric "$METRIC" --train_only --verbose || true
  [[ "${DRY_RUN:-0}" == 1 || "$idx" -nt "$stamp" ]] || { echo "harmony: index not written: $idx" >&2; exit 1; }
)

harmony_search() (  # DATASET NODES OUT [nprobe]...
  harmony_env; local ds=$1 n=$2 out=$3; shift 3; load_kv dataset "$ds"; load_kv index harmony "$ds" "$n"
  local g t; case "$n" in 4) g=2 t=2 ;; 6) g=4 t=3 ;; 8) g=4 t=4 ;; esac   # configs/harmony/search.yaml
  local hds="${HMY_DATASET:-$HARMONY}"
  local -a runs; if [[ $# -gt 0 ]]; then runs=("$@"); else mapfile -t runs < <($DIDI runs harmony "$ds" "$n"); fi
  export OMP_NUM_THREADS="${THREADS:-16}" OMP_PROC_BIND=spread OMP_PLACES=cores; mkd "$out"
  local np x; apply_extra; x=$(extra_x)
  for np in "${runs[@]}"; do
    # coordinator (rank 0) and worker 1 share the first node, one worker on every other node (paper layout)
    runlog "${out}/hmy_nprobe${np}.log" mpirun -np $((n + 1)) --host "$(host_list "$n" | sed 's/:1/:2/')" \
      --bind-to none -x LD_LIBRARY_PATH -x OMP_NUM_THREADS -x OMP_PROC_BIND -x OMP_PLACES $x \
      "${BUILD_DIR}/harmony/${VARIANT:-release}/bin/query" \
      --benchmarks_path "$DATA_DIR" --dataset "$hds" --input_format fvecs --output_format bin \
      --mode group --group "$g" --team "$t" --block 5 --k 10 --nlist "$NLIST" --nprobes "$np" \
      --metric "$METRIC" --cache --verbose
  done
)

# ---------------------------------------------------------------------------------------------- CoTra
cotra_bin() { if [[ $2 == 4 ]]; then echo "${BUILD_DIR}/cotra/${VARIANT:-4p}/tests/$1"; else echo "${BUILD_DIR}/cotra/${VARIANT:-$2p}/tests/$1_$2p"; fi; }
cotra_setup() {  # NODES OUT: cluster conf + memcached on the leader (CoTra's bootstrap)
  export COTRA_MACHINE_NUM=$1 COTRA_CONF_DIR="$2" COTRA_IB_DEV="${IB_DEVICE:-mlx5_0}"
  [[ "${DRY_RUN:-0}" == 1 ]] && { echo "+ generate_cluster_conf; start_memcached_leader.sh"; CONF_FILE="$2/cluster.conf"; return; }
  source "${COMMON}/cotra/generate_cluster_conf.sh"; generate_cluster_conf
  bash "${COMMON}/cotra/start_memcached_leader.sh"
  srun -N "$1" -n "$1" --ntasks-per-node=1 --cpus-per-task=1 bash "${COMMON}/cotra/verify_ip_config.sh"
}

cotra_build_index() (  # DATASET NODES
  local ds=$1 n=$2; load_kv dataset "$ds"; load_kv index cotra "$ds" "$n"
  local dir; dir=$(idx_dir cotra "$ds" "$n"); mkd "$dir"; cotra_setup "$n" "$dir"
  local stamp; stamp=$(mktemp); trap 'rm -f "$stamp"' EXIT
  # scala_index aborts at exit (std::system_error) after saving, also in the original runs (e.g. 6977527):
  # success = top index, the last file it writes, rewritten by this run
  run srun -N "$n" -n "$n" --ntasks-per-node=1 --cpus-per-task="$BUILD_THREADS" --kill-on-bad-exit=1 "$(cotra_bin scala_index "$n")" \
    -d "${IB_DEVICE:-mlx5_0}" --config_file "$CONF_FILE" --graph_type scalagraph_v3 --data_type float \
    --dist_fn "$DIST_FN" --data_path "$BASE_FBIN" --index_path_prefix "$dir/merged_index" \
    -R "$R" -L "$L" -B "$B" -M "$M" -T "$BUILD_THREADS" --scala_v3 -s "$MILLION" -t "$BUILD_THREADS" || true
  [[ "${DRY_RUN:-0}" == 1 || "$dir/merged_index_top.index" -nt "$stamp" ]] || { echo "cotra: index not written: $dir/merged_index_top.index" >&2; exit 1; }
)

cotra_search() (  # DATASET NODES OUT [ef]...   (one process launch sweeps all ef values: COTRA_EFS)
  local ds=$1 n=$2 out=$3; shift 3; load_kv dataset "$ds"; load_kv index cotra "$ds" "$n"
  local dir q gt; dir=$(idx_dir cotra "$ds" "$n"); q="${QUERY_FBIN_OVERRIDE:-$QUERY_FBIN}"; gt="${GT_COTRA_OVERRIDE:-$GT_COTRA}"
  local -a runs; if [[ $# -gt 0 ]]; then runs=("$@"); else mapfile -t runs < <($DIDI runs cotra "$ds" "$n"); fi
  mkd "$out"; cotra_setup "$n" "$out"
  local qsize t="${THREADS:-16}"; qsize=$(od -An -t u4 -N 4 "$q" 2>/dev/null | tr -d ' ') || true
  if [[ -z "$qsize" ]]; then
    [[ "${DRY_RUN:-0}" == 1 ]] || { echo "cotra: cannot read the query file $q" >&2; exit 1; }
    qsize="<queries in $q>"
  fi
  export COTRA_EFS; COTRA_EFS=$(IFS=,; echo "${runs[*]}")
  apply_extra
  runlog "${out}/cotra_sweep.log" srun -N "$n" -n "$n" --ntasks-per-node=1 --cpus-per-task="$t" --kill-on-bad-exit=1 "$(cotra_bin scala_anns "$n")" \
    -d "${IB_DEVICE:-mlx5_0}" --config_file "$CONF_FILE" --app_type scala_v3 --graph_type scalagraph_v3 \
    --data_type float --dist_fn "$DIST_FN" --data_path "$BASE_FBIN" --query_path "$q" --gt_path "$gt" \
    --index_path_prefix "$dir/merged_index" --res_knn 10 -Q "$qsize" \
    -R "$R" -L "$L" -B "$B" -M "$M" -T "$t" --scala_v3 -s "$MILLION" -t "$t"
)

# ---------------------------------------------------------------------------------------------- DistributedANN*
distributedann_build_index() (  # DATASET NODES
  local ds=$1 n=$2; load_kv dataset "$ds"; load_kv index distributedann "$ds" "$n"
  local dir B="${BUILD_DIR}/distributedann/release/bin"; dir=$(idx_dir distributedann "$ds" "$n"); mkd "$dir"
  export OMP_NUM_THREADS="${BUILD_THREADS:-8}"
  local mpi=(mpirun -np "$n" --host "$(host_list "$n")" --map-by ppr:1:node --bind-to none -x LD_LIBRARY_PATH -x PATH -x OMP_NUM_THREADS)
  run "${mpi[@]}" "$B/build_index" --base_path "$BASE_FVECS" --index_dir "$dir" --K "$K" --kmeans_iter "$KMEANS_ITER" \
    --kmeans_tol "$KMEANS_TOL" --epsilon "$EPSILON" --max_replicas "$MAX_REPLICAS" --replica_r "$REPLICA_R" --metric "$METRIC"
  run "${mpi[@]}" "$B/build_graph" --base_path "$BASE_FVECS" --index_dir "$dir" --R "$R" --L "$L" --alpha "$ALPHA" \
    --passes "$PASSES" --threads "$OMP_NUM_THREADS"
  run "${mpi[@]}" "$B/build_stitch" --base_path "$BASE_FVECS" --index_dir "$dir" --R "$R" --alpha "$ALPHA"
  run "${mpi[@]}" "$B/build_pq" --base_path "$BASE_FVECS" --index_dir "$dir" --m "$PQ_M" --train_size "$PQ_TRAIN" --iters "$PQ_ITERS"
  run "${mpi[@]}" "$B/build_head" --base_path "$BASE_FVECS" --index_dir "$dir" --head_frac "$HEAD_FRAC" --M "$HEAD_M" \
    --efc "$HEAD_EFC" --method "$HEAD_METHOD"
  run "${mpi[@]}" "$B/build_kvstore" --base_path "$BASE_FVECS" --index_dir "$dir"
)

distributedann_search() (  # DATASET NODES OUT [BW H L]...
  local ds=$1 n=$2 out=$3; shift 3; load_kv dataset "$ds"
  local dir chunk q gt; dir=$(idx_dir distributedann "$ds" "$n"); q="${QUERY_FBIN_OVERRIDE:-$QUERY_FBIN}"; gt="${GT_OVERRIDE:-$GT}"
  case "$ds" in TTI*) chunk=1000 ;; *) chunk=0 ;; esac          # configs/distributedann/search.yaml
  local -a runs; if [[ $# -gt 0 ]]; then runs=("$@"); else mapfile -t runs < <($DIDI runs distributedann "$ds" "$n"); fi
  export OMP_NUM_THREADS="${THREADS:-16}"; mkd "$out"
  local r bw h l x; apply_extra; x=$(extra_x)
  for r in "${runs[@]}"; do
    read -r bw h l <<< "$r"
    runlog "${out}/da_bw${bw}_h${h}_l${l}.log" mpirun -np "$n" --host "$(host_list "$n")" --map-by ppr:1:node --bind-to none -x LD_LIBRARY_PATH -x PATH -x OMP_NUM_THREADS $x \
      "${BUILD_DIR}/distributedann/release/bin/run_query_batch" --index_dir "$dir" --query_path "$q" --gt_path "$gt" \
      --k 10 --L "$l" --BW "$bw" --H "$h" --k_head 200 --ef_head 400 --warmup 10 --num_queries 0 \
      --threads "$OMP_NUM_THREADS" --chunk "$chunk" ${DA_EXTRA_ARGS:-}
  done
)
