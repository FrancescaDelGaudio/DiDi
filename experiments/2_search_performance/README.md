# 2 — Search performance (Fig. 5, Fig. 6)

Recall@10 / QPS sweeps with the configurations of `configs/<system>/search.yaml`, on the indexes of
`1_index_construction`.

- `run.sh --system S --dataset D --nodes N` — one sweep
- `slurm.sbatch` — Slurm template
- `collect.py` — every point, the Pareto front of each setup (Fig. 5) and the operating point of each recall
  target with its load imbalance and bytes per query (Fig. 6, input of Fig. 11)
- `params.yaml` — how the Pareto front and the communication volume are computed
