# Experiments

One folder per section of the paper. Each folder has `run.sh` (runs inside a Slurm allocation),
`slurm.sbatch` (template), `collect.py` (logs → CSV of the figure) and, where needed, `params.yaml`.

| Folder | Paper |
|---|---|
| `1_index_construction` | Fig. 4, Table 2 |
| `2_search_performance` | Fig. 5, Fig. 6 |
| `3_time_breakdown` | Fig. 7 |
| `4_comm_replay` | Fig. 8, Fig. 9, Table 3 |
| `5_native_rdma` | Fig. 10 |
| `6_load_balance` | Fig. 11 |
| `7_skew` | Fig. 12 |
| `common` | launchers, configuration resolver, log parsers |
