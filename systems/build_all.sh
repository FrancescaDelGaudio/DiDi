#!/usr/bin/env bash
# Build every binary used by the experiments into $BUILD_DIR/<system>/<variant>.
#
#   ./systems/build_all.sh                 # all systems
#   ./systems/build_all.sh gp-ann cotra    # some systems
#
# Variants (compile-time parameters of the original code):
#   gp-ann         l2_np<p>, mips_np<p> (p = probed shards, 1..8): DistributedBench
#                  l2_tools, mips_tools: Partition, QueryAttribution
#                  rdma_l2_np<p>, mpi_l2_np<p> (p = 1..4): DistributedBench with / without GP_RDMA (exp. 5)
#   pyramid        mpi: bug_<N>_k10 / bug_mips_<N>_k10 / bug_msm_<N>_k10 / *_k100, single_machine,
#                  single_machine_mips(_symfix), recover_single_machine
#                  rdma: bug_8_k10 with PYR_RDMA (exp. 5)
#   distributedann release: build_* and run_query_batch
#   cotra          <N>p (N = 4, 6, 8): scala_index, scala_anns (MACHINE_NUM fixed at compile time)
#                  8p_prof: same with patches/instrumentation.patch (exp. 3)
#   harmony        release: query;  instr: query + bench/harmony_comm_replay with the instrumentation patch
#   replay         transport_replay (exp. 4)
set -eo pipefail   # no -u: the cluster module scripts read unset variables
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
source "${ROOT}/env.sh"
SYS="${ROOT}/systems"
JOBS="${JOBS:-$(nproc)}"
mkdir -p "${BUILD_DIR}"

log() { echo "[build $(date +%T)] $*"; }

cmake_build() {  # src dir targets... -- cmake args...
  local src=$1 dir=$2; shift 2
  local targets=(); while [[ $# -gt 0 && $1 != "--" ]]; do targets+=("$1"); shift; done; shift
  cmake -S "$src" -B "$dir" -DCMAKE_BUILD_TYPE=Release "$@" > "${dir}.configure.log" 2>&1
  cmake --build "$dir" -j "$JOBS" ${targets[@]:+--target "${targets[@]}"} > "${dir}.build.log" 2>&1
}

patched_copy() {  # system -> copy of the sources with patches/instrumentation.patch applied
  local s=$1 dst="${BUILD_DIR}/$1/src_instr"
  rm -rf "$dst"; mkdir -p "$dst"
  (cd "${SYS}/$s" && tar --exclude=./patches -cf - .) | (cd "$dst" && tar -xf -)
  (cd "$dst" && patch -p1 -s < "${SYS}/$s/patches/instrumentation.patch")
  echo "$dst"
}

build_gp-ann() {
  toolchain_gp-ann
  local B="${BUILD_DIR}/gp-ann" mpi=(-DCMAKE_C_COMPILER=mpicc -DCMAKE_CXX_COMPILER=mpicxx -DTBB_DIR="${TBB_DIR}")
  mkdir -p "$B"
  for m in l2 mips; do
    local mips=OFF; [[ $m == mips ]] && mips=ON
    log "gp-ann ${m}_tools"; cmake_build "${SYS}/gp-ann" "$B/${m}_tools" Partition QueryAttribution -- "${mpi[@]}" -DMIPS_DISTANCE=$mips
    for p in 1 2 3 4 5 6 8; do
      log "gp-ann ${m}_np$p"; cmake_build "${SYS}/gp-ann" "$B/${m}_np$p" DistributedBench -- "${mpi[@]}" -DMIPS_DISTANCE=$mips -DDISTBENCH_SHARDS_PROBE=$p
    done
  done
  for p in 1 2 3 4; do
    for v in mpi rdma; do
      local r=OFF; [[ $v == rdma ]] && r=ON
      log "gp-ann ${v}_l2_np$p"; cmake_build "${SYS}/gp-ann" "$B/${v}_l2_np$p" DistributedBench -- "${mpi[@]}" -DMIPS_DISTANCE=OFF -DDISTBENCH_SHARDS_PROBE=$p -DGP_RDMA=$r
    done
  done
}

build_pyramid() {
  toolchain_pyramid
  local B="${BUILD_DIR}/pyramid" args=(-DBUILD_MPI_ONLY=ON -DCMAKE_C_COMPILER="$(command -v mpicc)" -DCMAKE_CXX_COMPILER="$(command -v mpicxx)"
        -DCMAKE_BUILD_TYPE=RelWithDebInfo -DCMAKE_CXX_FLAGS="-I${EIGEN_INCLUDE} -include cstdint"
        -DFAISS_INCLUDE_DIR="${FAISS_ROOT}" -DFAISS_LIBRARY="${FAISS_BUILD_DIR}/faiss/libfaiss.so")
  mkdir -p "$B"
  log "pyramid mpi"; cmake_build "${SYS}/pyramid" "$B/mpi" -- "${args[@]}"
  log "pyramid rdma"; cmake_build "${SYS}/pyramid" "$B/rdma" bug_8_k10 -- "${args[@]}" -DPYR_RDMA=ON
}

build_distributedann() {
  toolchain_distributedann
  mkdir -p "${BUILD_DIR}/distributedann"
  log "distributedann release"; cmake_build "${SYS}/distributedann" "${BUILD_DIR}/distributedann/release" --
}

build_cotra() {
  toolchain_cotra
  local B="${BUILD_DIR}/cotra" args=(-DCMAKE_PREFIX_PATH="${COTRA_DEPS_PREFIX}" -DCOTRA_DEPS_PREFIX="${COTRA_DEPS_PREFIX}"
        -DFAISS_ROOT="${FAISS_ROOT}" -DFAISS_BUILD_DIR="${FAISS_BUILD_DIR}" -DGPERFTOOLS_ROOT="${COTRA_DEPS_PREFIX}"
        -DCMAKE_CXX_COMPILER="$(command -v g++)" -DCMAKE_C_COMPILER="$(command -v gcc)"
        -DCMAKE_EXE_LINKER_FLAGS="${COTRA_LINK_FLAGS:-}" -DCMAKE_SHARED_LINKER_FLAGS="${COTRA_LINK_FLAGS:-}")
  mkdir -p "$B"
  for n in 4 6 8; do
    local sfx="_${n}p"; [[ $n == 4 ]] && sfx=""
    log "cotra ${n}p"; cmake_build "${SYS}/cotra" "$B/${n}p" "scala_index$sfx" "scala_anns$sfx" -- "${args[@]}" -DCOTRA_MACHINE_NUM=$n
  done
  log "cotra 8p_prof"; cmake_build "$(patched_copy cotra)" "$B/8p_prof" scala_anns_8p -- "${args[@]}" -DCOTRA_MACHINE_NUM=8
}

build_harmony() {
  toolchain_harmony
  local libcxx ldflags; libcxx="$(dirname "$("$CXX" -print-file-name=libstdc++.so)")"
  ldflags="-Wl,-rpath,${libcxx} -Wl,--allow-shlib-undefined"   # gcc >= 13 runtime; conda compilers do not see /usr/lib64
  local B="${BUILD_DIR}/harmony" args=(-DCMAKE_PREFIX_PATH="${GTEST_ROOT}" -DFAISS_OPT_LEVEL=generic -DHARMONY_ENABLE_AVX512=OFF -DCMAKE_C_COMPILER="$CC" -DCMAKE_CXX_COMPILER="$CXX"
    -DCMAKE_EXE_LINKER_FLAGS="$ldflags" -DCMAKE_SHARED_LINKER_FLAGS="$ldflags")
  mkdir -p "$B"
  log "harmony release"; cmake_build "${SYS}/harmony" "$B/release" query -- "${args[@]}"
  local src; src="$(patched_copy harmony)"
  log "harmony instr"; cmake_build "$src" "$B/instr" query -- "${args[@]}"
  mpicxx -O2 -std=c++17 -o "$B/instr/harmony_comm_replay" "$src/bench/harmony_comm_replay.cpp"
}

build_replay() {
  toolchain_replay
  mkdir -p "${BUILD_DIR}/replay"
  log "transport_replay"
  mpicxx -O2 -std=c++17 -Wall -Wextra -o "${BUILD_DIR}/replay/transport_replay" \
    "${ROOT}/experiments/4_comm_replay/transport_replay.cpp" -libverbs
  toolchain_pyramid   # Pyramid* runs on its own MPI: replay its traces with the same library
  mpicxx -O2 -std=c++17 -Wall -Wextra -o "${BUILD_DIR}/replay/transport_replay_pyramid" \
    "${ROOT}/experiments/4_comm_replay/transport_replay.cpp" -libverbs
}

for s in ${@:-gp-ann pyramid distributedann cotra harmony replay}; do
  "build_$s"
done
log "done"
