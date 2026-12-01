# 5 — MPI vs native RDMA (Fig. 10)

Same protocol, only the transport changes: GP-ANN* and Pyramid* built with MPI and with native RDMA,
run alternately (ABBA), DEEP100M on 8 nodes.

- `run.sh --system gp-ann|pyramid` — real runs and communication-only runs, MPI and RDMA
- `slurm.sbatch` — Slurm template
- `collect.py` — `rdma.csv`: communication time, saving, bound, QPS
- `params.yaml` — configurations, repeats, RDMA ring size, jobs of the paper
