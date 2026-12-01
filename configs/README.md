# Configurations

Parameters of the paper runs, one folder per system: `index.yaml` (index construction) and
`search.yaml` (configurations of the recall / QPS sweeps, per dataset and node count).
`datasets.yaml` gives the input files of every dataset as each system reads them;
`operating_points.yaml` gives the configuration chosen at each recall target (Fig. 6, Fig. 11).

| System | Index (main parameters) | Search sweep |
|---|---|---|
| GP-ANN* | overlapping graph partition (KaMinPar), overlap 0.2, ε 0.05 (10M) / 0.35 (100M); KRT router; shard HNSW M 32, efC 200 | probed shards 1–8, ef 10–2000 |
| Pyramid* | 10,000 centroids, meta-HNSW and sub-HNSW M 32, efC 100, KaHIP partition; MIPS: n0 = 100,000, R = 300 | K 1–100, ef 50–6400 |
| Harmony | IVF, nlist = ⌊√n⌋ (3,162 for 10M, 10,000 for 100M), k-means 20 iterations | nprobe 1–384 |
| CoTra | Vamana R 48, L 500, α 1.2, 2 replicas per vector, HNSW top index M 16 on 1 % of the base | ef 3–700 |
| DistributedANN* | K = 32 (10M) / 256 (100M) clusters, ε 0.2, Vamana R 72, L 100, α 1.2, PQ 16 bytes, head index on 5 % of the nodes | BW 8–4096, H 10–40, L 400–16384 |
