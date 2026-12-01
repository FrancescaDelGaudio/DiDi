# 7 — Skewed workloads (Fig. 12)

Queries concentrated in one region of DEEP100M (8.5 % of the base): a fraction p ∈ {0.25, 0.5, 0.75, 1}
of the 10,000 queries is drawn from the learn set inside that region. Every system runs its DEEP100M
8-node sweep on each workload; the comparison is at the same configuration.

- `run.sh --step workloads` — generate the workloads (`skewgen.py`, plans `plan_r1a.json`, `plan_v2_p.json`)
- `run.sh --step runs --system S --workload W` — one system on one workload
- `slurm.sbatch` — Slurm template
- `collect.py` — `skew.csv` (uniform baseline = median of three runs)
- `params.yaml` — generation parameters and seeds, configurations, jobs of the paper
