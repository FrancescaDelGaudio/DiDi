# Copy to env.sh and edit. Sourced by systems/build_all.sh and by every experiments/*/run.sh.
# Default values are the ones of the cluster used for the paper.

export DIDI_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ---------------------------------------------------------------- paths
export DATA_DIR=/path/to/vectors          # datasets, layout of configs/datasets.yaml
export INDEX_DIR=/path/to/indexes         # built indexes: $INDEX_DIR/<system>/<dataset>_<nodes>n
export OUTPUT_DIR=/path/to/output         # logs and measurements: $OUTPUT_DIR/<experiment>/...
export BUILD_DIR="${DIDI_ROOT}/build"     # binaries: $BUILD_DIR/<system>/<variant>

# ---------------------------------------------------------------- external dependencies
export TBB_DIR=/path/to/oneapi/tbb/lib/cmake/tbb      # GP-ANN*
export DEPS_DIR="${DIDI_ROOT}/deps"                    # libraries built by systems/deps.sh
export FAISS_ROOT="${DIDI_ROOT}/systems/harmony/third_party/faiss"   # Faiss 1.8.0 sources (Pyramid*, CoTra)
export FAISS_BUILD_DIR="${DEPS_DIR}/faiss"             # its build (systems/deps.sh faiss)
export COTRA_LINK_FLAGS=""                             # extra linker flags for CoTra (e.g. -L/-rpath of libstdc++)
export GTEST_ROOT="${DEPS_DIR}/gtest"                  # GoogleTest (Harmony; systems/deps.sh gtest)
export COTRA_DEPS_PREFIX="${DEPS_DIR}/cotra"           # libaio, memcached, libmemcached, gperftools (systems/deps.sh cotra)
export EIGEN_INCLUDE=/path/to/eigen3/include/eigen3    # Pyramid*
export EIGEN3_ROOT=/path/to/eigen3                     # Harmony (uses $EIGEN3_ROOT/include)
export MKLROOT="${MKLROOT:-/path/to/mkl}"               # Harmony, CoTra (Intel MKL; set by the MKL module)
export INTEL_ONEAPI_ROOT=/path/to/intel/oneapi         # CoTra (libiomp5)
export IB_DEVICE=mlx5_0                                # InfiniBand device (CoTra, RDMA builds)

# ---------------------------------------------------------------- toolchains (one per system)
# Each function loads the compiler / MPI used for that system in the paper.
load_modules() { [[ -f /etc/profile.d/modules.sh ]] && source /etc/profile.d/modules.sh; module purge; }
export OMPI_411_ROOT=/softs/openmpi/gcc-10.3.0/4.1.1   # Open MPI 4.1.1 used with gcc 11 (GP-ANN*, replay)
use_ompi_411() { export PATH="${OMPI_411_ROOT}/bin:${PATH}" LD_LIBRARY_PATH="${OMPI_411_ROOT}/lib:${LD_LIBRARY_PATH:-}"; }
toolchain_gp-ann()         { load_modules; module load gcc/11.3.0 cmake/3.29.1; use_ompi_411; }
toolchain_pyramid()        { load_modules; module load gcc/15.3.0 openmpi/gcc-15.3.0/4.1.8 cmake/3.29.1; }
toolchain_distributedann() { load_modules; module load gcc/10.3.0 openmpi/gcc-10.3.0/4.1.1 cmake/3.29.1; }
toolchain_cotra()          { load_modules; module load gcc/10.3.0 cmake/3.29.1; }
toolchain_faiss()          { load_modules; module load gcc/10.3.0 cmake/3.29.1 intel/20U4/mkl; }   # Faiss with MKL (systems/deps.sh)
toolchain_harmony()        { load_modules; module load cmake/3.29.1 intel/20U4/mkl eigen/3.4.0 openmpi/gcc-10.3.0/4.1.1
                             export CC=/path/to/gcc13/bin/gcc CXX=/path/to/gcc13/bin/g++; }   # Harmony needs C++20 (gcc >= 13)
toolchain_replay()         { load_modules; module load gcc/11.3.0; use_ompi_411; }

# ---------------------------------------------------------------- run-time
export THREADS=16                          # threads per process (all systems)
export SLURM_ACCOUNT=your_account
export SLURM_PARTITION=your_partition
