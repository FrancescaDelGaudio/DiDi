#!/usr/bin/env bash
# Fig. 4 / Table 2 — build the index of one system for one dataset and node count.
#
#   ./run.sh --system cotra --dataset DEEP100M --nodes 8 [--dry-run]
#
# Run inside an allocation of NODES nodes (see slurm.sbatch). Parameters: configs/<system>/index.yaml.
# Output: $INDEX_DIR/<system>/<dataset>_<nodes>n (the index) and
#         $OUTPUT_DIR/1_index_construction/<system>/<dataset>_<nodes>n/{build.log,build_time.tsv}
# Harmony builds one index per dataset (independent of the node count).
source "$(dirname "$0")/../common/args.sh"
need SYSTEM DATASET NODES

OUT="${OUTPUT_DIR}/1_index_construction/${SYSTEM}/${DATASET}_${NODES}n"
mkd "$OUT"
start=$(date +%s)
"${SYSTEM}_build_index" "$DATASET" "$NODES" 2>&1 | { if [[ "${DRY_RUN:-0}" == 1 ]]; then cat; else tee "$OUT/build.log"; fi; }
end=$(date +%s)
if [[ "${DRY_RUN:-0}" != 1 ]]; then
  printf 'system\tdataset\tnodes\tslurm_job\tstart\tend\tseconds\n%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
    "$SYSTEM" "$DATASET" "$NODES" "${SLURM_JOB_ID:-}" "$start" "$end" "$((end - start))" > "$OUT/build_time.tsv"
fi
