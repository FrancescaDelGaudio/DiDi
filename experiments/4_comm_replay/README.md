# 4 — Communication split by replay (Fig. 8, Fig. 9, Table 3)

Splits the communication of `3_time_breakdown` into transfer, protocol and waiting with a
communication-only run and a transfer-only replay (MPI vs native RDMA) of the logged messages.

- `run.sh --system S` — communication-only runs, traces and replays (GP-ANN*, Pyramid*, DistributedANN*)
- `slurm.sbatch` — Slurm template
- `collect.py` — `comm_split.csv`, with the throughput-gain bounds of Table 3
- `transport_replay.cpp`, `gen_trace_gp.py`, `gen_trace_pyramid.py` — replay tool and trace generators
- `params.yaml` — configurations, repeats, replay settings
