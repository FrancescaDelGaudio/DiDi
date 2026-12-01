# 1 — Index construction (Fig. 4, Table 2)

Builds the index of one system for one dataset and node count with the parameters of
`configs/<system>/index.yaml`, and records its build time and peak memory per node.

- `run.sh --system S --dataset D --nodes N` — build (inside a Slurm allocation; `--dry-run` prints the commands)
- `slurm.sbatch` — Slurm template that calls `run.sh`
- `collect.py` — build time and peak memory (Slurm accounting) of every build → `build.csv`
