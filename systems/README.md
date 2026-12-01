# Systems

One folder per system, with the version used for all the results of the paper. `build_all.sh` compiles
every variant used by the experiments into `$BUILD_DIR/<system>/<variant>` (see its header);
`build.sbatch` runs it on a compute node.

| Folder | System | Original code (commit) | Our changes |
|---|---|---|---|
| `gp-ann/` | GP-ANN* | [larsgottesbueren/gp-ann](https://github.com/larsgottesbueren/gp-ann) (`df5efb4`) | distributed query processing via MPI (one shard per rank, queries and local top-k exchanged), 16 threads per rank for routing and search, fixed-machines overlap mode, native RDMA transport (`src/rdma_transport.h`, CMake option `GP_RDMA`) |
| `pyramid/` | Pyramid* | [EBUCILONG/Distributed-HNSW](https://github.com/EBUCILONG/Distributed-HNSW) (`f84faad`) | end-to-end MIPS pipeline (`apps/single_machine_mips.cpp`, `trainer/mips_trainer.hpp`, `apps/bug_mips.cpp`), multi-threaded routing and search (sender 15 + 1 threads, shards 15 + 1), routing fix (all K nearest centroids instead of ⌈K/2⌉), native RDMA transport (`src/include/pyr_rdma.h`, CMake option `PYR_RDMA`), undirected meta graph for KaHIP on MSMARCO (target `single_machine_mips_symfix`) |
| `distributedann/` | DistributedANN* | no public code | full implementation from the published design |
| `cotra/` | CoTra | [xiangyuzhi/CoTra](https://github.com/xiangyuzhi/CoTra) (`b2f4954`) | none to the algorithm; build changes (number of nodes as CMake option `COTRA_MACHINE_NUM`, `MAX_VEC_LEN` 4096 for 768-d vectors); instrumentation in `patches/instrumentation.patch` |
| `harmony/` | Harmony | [xuqianmamba/Harmony](https://github.com/xuqianmamba/Harmony) (`9ebc1ab`) | none to the algorithm; instrumentation and communication-replay bench in `patches/instrumentation.patch` |

The instrumentation patches of CoTra and Harmony are applied by `build_all.sh` to a copy of the sources
(build variants `cotra/8p_prof` and `harmony/instr`); the plain builds use the unpatched code.

Third-party libraries (KaMinPar, parlaylib, hnswlib, faiss, DiskANN, KaHIP, …) are included in the system
folders with their own license files.

## Credits and licenses

GP-ANN, Pyramid (Distributed-HNSW), CoTra and Harmony are the work of their authors; please cite their
papers and refer to the original repositories above. Harmony is distributed under the MIT license
(`harmony/LICENSE`); CoTra's repository states the MIT license in its README.
