# GP-ANN*

Our distributed version of [larsgottesbueren/gp-ann](https://github.com/larsgottesbueren/gp-ann)
(commit `df5efb4`): queries routed and searched over MPI (one shard per rank, 16 threads per rank),
fixed-machines overlap mode, optional native RDMA transport (CMake option `GP_RDMA`).
Binaries: `Partition`, `QueryAttribution` (index), `DistributedBench` (queries; probed shards fixed at
compile time with `DISTBENCH_SHARDS_PROBE`). Built by `../build_all.sh`.
