# 3 — Query-time breakdown (Fig. 7)

Routing / local search / merge / communication shares of the query time, DEEP100M on 8 nodes, at the
configurations of `params.yaml` (GP-ANN*, Pyramid*, CoTra, DistributedANN*).

- `run.sh --system S` — instrumented runs (repeats and build variants in `params.yaml`)
- `slurm.sbatch` — Slurm template
- `collect.py` — `breakdown.csv` (formulas in `../common/breakdown.py`)
- `params.yaml` — configuration of each recall target, repeats, build variants
