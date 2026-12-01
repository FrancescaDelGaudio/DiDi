# common — shared launchers and parsers

- `launch.sh` — `<system>_build_index` and `<system>_search` for the five systems: the only place where
  `mpirun` / `srun` are called (process placement, threads, binaries)
- `didi.py` — reads `configs/` and the experiments' `params.yaml` (paths, index parameters, runs)
- `args.sh` — command-line options shared by the `run.sh` scripts
- `parse.py` — log parsers: recall, QPS, load imbalance, bytes per query
- `breakdown.py` — query-time breakdown and communication split (experiments 3, 4, 5)
- `cotra/` — CoTra bootstrap (cluster configuration file, memcached)
