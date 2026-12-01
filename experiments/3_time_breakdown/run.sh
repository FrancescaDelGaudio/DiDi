#!/usr/bin/env bash
# Fig. 7 — query-time breakdown, DEEP100M on 8 nodes, at the configurations of params.yaml.
#
#   ./run.sh --system gp-ann|pyramid|cotra|distributedann [--dry-run]
#
# Run inside an allocation of 8 nodes (see slurm.sbatch), after 1_index_construction for DEEP100M 8 nodes.
#   gp-ann, pyramid    5 real runs per configuration
#   cotra              profiled pass (build variant 8p_prof) + plain pass (8p)
#   distributedann     profiled runs (--profile_comm 1), which also dump the exchange traces used by
#                      4_comm_replay
# Output: $OUTPUT_DIR/3_time_breakdown/<system>/
source "$(dirname "$0")/../common/args.sh"
need SYSTEM
DATASET=DEEP100M NODES=8 REPEATS=5
OUT="${OUTPUT_DIR}/3_time_breakdown/${SYSTEM}"
mapfile -t CFG < <($DIDI exp-runs 3 "$SYSTEM")

case "$SYSTEM" in
  gp-ann|pyramid)
    for rep in $(seq 1 "$REPEATS"); do "${SYSTEM}_search" "$DATASET" "$NODES" "${OUT}/real/rep${rep}" "${CFG[@]}"; done ;;
  cotra)
    VARIANT=8p_prof cotra_search "$DATASET" "$NODES" "${OUT}/prof" "${CFG[@]}"
    VARIANT=8p cotra_search "$DATASET" "$NODES" "${OUT}/base" "${CFG[@]}" ;;
  distributedann)
    mkd "${OUT}/traces"
    for c in "${CFG[@]}"; do
      read -r bw h l <<< "$c"
      DA_EXTRA_ARGS="--profile_comm 1 --floor_iters 5 --link_gbps 100 --dump_sizes ${OUT}/traces/da_bw${bw}_L${l}_H${h}.trace" \
        distributedann_search "$DATASET" "$NODES" "${OUT}/profiled" "$c"
    done ;;
  *) echo "$SYSTEM: not part of this experiment" >&2; exit 1 ;;
esac
