#!/usr/bin/env bash
# Fig. 12 — QPS under spatial query skew, DEEP100M on 8 nodes.
#
#   ./run.sh --step workloads                               generate the skewed workloads (one node)
#   ./run.sh --step runs --system S --workload W [--dry-run]  search sweep of S on workload W (8 nodes)
#
# Workloads (params.yaml): r1a_p25, r1a_p50, r1a_p75, r1a_p100 (r1a_p90 is generated too, not used), and
# uniform_rep1, uniform_rep2 = the original queries run again (the uniform baseline is the per-configuration
# median of the 2_search_performance sweep and the two repetitions).
# Configurations: every configuration of configs/<system>/search.yaml for DEEP100M on 8 nodes.
# Output: $OUTPUT_DIR/7_skew/workloads/  and  $OUTPUT_DIR/7_skew/runs/<workload>/<system>/
HERE="$(cd "$(dirname "$0")" && pwd)"
STEP="" WORKLOAD="" ARGS=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --step) STEP=$2; shift 2 ;;
    --workload) WORKLOAD=$2; shift 2 ;;
    *) ARGS+=("$1"); shift ;;
  esac
done
set -- "${ARGS[@]}"
source "${HERE}/../common/args.sh"
W="${OUTPUT_DIR}/7_skew/workloads"
SKEWGEN=(python3 "${HERE}/skewgen.py")

case "$STEP" in
  workloads)
    mkd "$W"
    run "${SKEWGEN[@]}" region --outdir "$W" --C 16 --ntrain 1000000 --iters 25 --nlearn 4000000 --rng 2026
    run "${SKEWGEN[@]}" gt --name r1a --part 0/2 --outdir "$W/hot"
    run "${SKEWGEN[@]}" gt --name r1a --part 1/2 --outdir "$W/hot"
    run "${SKEWGEN[@]}" assemble --plan "${HERE}/plan_r1a.json" --hotdir "$W/hot" --outdir "$W/wl" --rng 11 --harmony-bench "$DATA_DIR"
    run "${SKEWGEN[@]}" assemble --plan "${HERE}/plan_v2_p.json" --hotdir "$W/hot" --outdir "$W/wl" --rng 25 --harmony-bench "$DATA_DIR"
    run "${SKEWGEN[@]}" check --outdir "$W" ;;
  runs)
    need SYSTEM WORKLOAD
    OUT="${OUTPUT_DIR}/7_skew/runs/${WORKLOAD}/${SYSTEM}"
    if [[ "$WORKLOAD" != uniform_rep* ]]; then
      WD="$W/wl/${WORKLOAD}"
      [[ -d "$WD" || "${DRY_RUN:-0}" == 1 ]] || { echo "missing workload $WD (run --step workloads)" >&2; exit 1; }
      export QUERY_FBIN_OVERRIDE="$WD/query.fbin" GT_OVERRIDE="$WD/GT.bin" GT_COTRA_OVERRIDE="$WD/GT_cotra.bin" \
             PYR_QUERY="$WD/query.fvecs" PYR_GT="$WD/gt_k10.lshbox"
      HMY_DATASET="$(cat "$WD/harmony_dataset.txt" 2>/dev/null || echo "DEEP100M_${WORKLOAD}")"; export HMY_DATASET
    fi
    GP_SHARD_CACHE=0 "${SYSTEM}_search" DEEP100M 8 "$OUT" ;;
  *) echo "use --step workloads | --step runs" >&2; exit 1 ;;
esac
