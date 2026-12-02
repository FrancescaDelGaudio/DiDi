#!/usr/bin/env bash
# Fig. 8-9 / Table 3 — communication split by replay, DEEP100M on 8 nodes.
#
#   ./run.sh --system gp-ann|pyramid|distributedann [--dry-run]
#
# Run inside an allocation of 8 nodes, after 3_time_breakdown (its real runs give C_real; for
# DistributedANN* its profiled runs also give the traces).
#   gp-ann     communication-only runs (GP_COMM_ONLY=1, 3 repeats) -> trace of the first one -> replay
#   pyramid    communication-only runs (PYR_COMM_ONLY=1, 3 repeats, destinations dumped in the first)
#              -> trace -> replay with the same MPI as Pyramid* (transport_replay_pyramid)
#   distributedann   replay of the traces dumped by 3_time_breakdown
# transport_replay: 7 passes (first = warm-up), MPI and RDMA alternated, 100 Gb/s link.
# Output: $OUTPUT_DIR/4_comm_replay/<system>/
source "$(dirname "$0")/../common/args.sh"
need SYSTEM
DATASET=DEEP100M NODES=8 REPEATS=3 PASSES=7
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="${OUTPUT_DIR}/4_comm_replay/${SYSTEM}"
mapfile -t CFG < <($DIDI exp-runs 4 "$SYSTEM")
mkd "${OUT}/traces"
replay() (  # trace binary [mpirun placement...]   (runs with the toolchain the binary was built with)
  local tr=$1 bin=$2; shift 2
  set +u; if [[ $bin == transport_replay_pyramid ]]; then toolchain_pyramid; else toolchain_replay; fi >/dev/null 2>&1; set -u
  runlog "${OUT}/replay_$(basename "$tr" .trace).log" mpirun "$@" -x LD_LIBRARY_PATH -x PATH "${BUILD_DIR}/replay/${bin}" "$tr" "$PASSES" 100
)

case "$SYSTEM" in
  gp-ann)
    for rep in $(seq 1 "$REPEATS"); do
      EXTRA_ENV="GP_COMM_ONLY=1 GP_LOG_BYTES=1" gp-ann_search "$DATASET" "$NODES" "${OUT}/comm/rep${rep}" "${CFG[@]}"
    done
    for c in "${CFG[@]}"; do
      read -r np ef <<< "$c"
      run python3 "${HERE}/gen_trace_gp.py" "${OUT}/comm/rep1/gp_np${np}_ef${ef}.log" "${OUT}/traces/gp_np${np}_ef${ef}.trace"
      replay "${OUT}/traces/gp_np${np}_ef${ef}.trace" transport_replay -np "$NODES" --host "$(host_list "$NODES")" --map-by ppr:1:node --bind-to none
    done ;;
  pyramid)
    for rep in $(seq 1 "$REPEATS"); do
      for c in "${CFG[@]}"; do
        read -r k ef <<< "$c"
        dest=""; [[ $rep == 1 ]] && dest="${OUT}/traces/pyramid_K${k}_ef${ef}.dest"
        EXTRA_ENV="PYR_COMM_ONLY=1 PYR_DUMP_DEST=${dest}" pyramid_search "$DATASET" "$NODES" "${OUT}/comm/rep${rep}" "$c"
      done
    done
    pyr_rankfile "$NODES" "${OUT}/rankfile" 1
    for c in "${CFG[@]}"; do
      read -r k ef <<< "$c"
      run python3 "${HERE}/gen_trace_pyramid.py" "${OUT}/traces/pyramid_K${k}_ef${ef}.dest" "$NODES" "${OUT}/traces/pyramid_K${k}_ef${ef}.trace"
      replay "${OUT}/traces/pyramid_K${k}_ef${ef}.trace" transport_replay_pyramid -np $((NODES + 2)) --rankfile "${OUT}/rankfile" --bind-to none
    done ;;
  distributedann)
    shopt -s nullglob; traces=("${OUTPUT_DIR}"/3_time_breakdown/distributedann/traces/*.trace)
    [[ ${#traces[@]} -gt 0 || "${DRY_RUN:-0}" == 1 ]] || { echo "run 3_time_breakdown --system distributedann first" >&2; exit 1; }
    [[ ${#traces[@]} -gt 0 ]] || echo "+ transport_replay of every trace in ${OUTPUT_DIR}/3_time_breakdown/distributedann/traces/ (none yet)"
    for tr in "${traces[@]}"; do
      replay "$tr" transport_replay -np "$NODES" --host "$(host_list "$NODES")" --map-by ppr:1:node --bind-to none
    done ;;
  *) echo "$SYSTEM: not part of this experiment" >&2; exit 1 ;;
esac
