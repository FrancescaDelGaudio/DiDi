#!/usr/bin/env bash
# Fig. 5 / Fig. 6 — recall@10 / QPS sweep of one system for one dataset and node count.
#
#   ./run.sh --system pyramid --dataset DEEP100M --nodes 8 [--runs "10 100;20 200"] [--dry-run]
#
# Run inside an allocation of NODES nodes (see slurm.sbatch), after 1_index_construction.
# Configurations: configs/<system>/search.yaml (or --runs, in the format of didi.py runs).
# Output: $OUTPUT_DIR/2_search_performance/<system>/<dataset>_<nodes>n/*.log
source "$(dirname "$0")/../common/args.sh"
need SYSTEM DATASET NODES

OUT="${OUTPUT_DIR}/2_search_performance/${SYSTEM}/${DATASET}_${NODES}n"
GP_SHARD_CACHE=0 "${SYSTEM}_search" "$DATASET" "$NODES" "$OUT" "${RUNS[@]}"
