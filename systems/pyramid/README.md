# Pyramid*

Our version of [EBUCILONG/Distributed-HNSW](https://github.com/EBUCILONG/Distributed-HNSW) (commit
`f84faad`): MIPS pipeline, multi-threaded routing and search, routing fix (all K nearest centroids),
optional native RDMA transport (CMake option `PYR_RDMA`).
Binaries: `single_machine`, `single_machine_mips`, `single_machine_mips_symfix` (phase A: clustering,
meta-HNSW, partition), `bug_<N>_k10`, `bug_mips_<N>_k10`, `bug_msm_<N>_k10` (phase B and queries,
N = number of shards). Built by `../build_all.sh`.
