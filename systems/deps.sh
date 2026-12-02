#!/usr/bin/env bash
# Builds the third-party libraries that are not usually installed system-wide, into $DEPS_DIR:
#
#   faiss   Faiss 1.8.0 (sources bundled in systems/harmony/third_party/faiss), shared library,
#           CPU only, generic optimisation level, BLAS = MKL      -> $FAISS_BUILD_DIR   (Pyramid*, CoTra)
#   cotra   libaio 0.3.113, libevent 2.1.12, memcached 1.6.28, libmemcached 1.0.18, gperftools 2.15, fmt 10.2.1
#                                                                 -> $COTRA_DEPS_PREFIX (CoTra)
#   gtest   GoogleTest 1.16.0                                     -> $GTEST_ROOT        (Harmony)
#
# Same versions as the paper; every tarball is checked against its SHA-256.
#
#   ./systems/deps.sh            # all three
#   ./systems/deps.sh faiss      # one of them
#
# Needs: curl, tar, unzip, make, and the toolchains of env.sh (toolchain_faiss, toolchain_cotra, toolchain_harmony).
set -eo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "${ROOT}/env.sh"
JOBS="${JOBS:-16}"
SRC="${DEPS_DIR}/src"
mkdir -p "$SRC"

fetch() {  # name url sha256 -> extracted directory under $SRC
  local name=$1 url=$2 sum=$3 tgz="${SRC}/$1.tar.gz"
  [[ -f "$tgz" ]] || curl -fL --retry 3 -o "$tgz" "$url"
  echo "${sum}  ${tgz}" | sha256sum -c --quiet - || { echo "checksum mismatch: $tgz" >&2; exit 1; }
  rm -rf "${SRC:?}/$name"; mkdir -p "${SRC}/$name"
  tar -xzf "$tgz" -C "${SRC}/$name" --strip-components=1
  echo "${SRC}/$name"
}

autotools() {  # source dir, configure args...
  local d=$1; shift
  (cd "$d" && ./configure --prefix="${COTRA_DEPS_PREFIX}" "$@" && make -j"$JOBS" && make install)
}

deps_faiss() {
  toolchain_faiss
  local mkl_lib="" d   # directory of the MKL loaded by the toolchain, recorded as rpath of libfaiss.so
  for d in ${LD_LIBRARY_PATH//:/ }; do [[ -f "$d/libmkl_core.so" ]] && { mkl_lib=$d; break; }; done
  [[ -n "$mkl_lib" ]] || { echo "MKL not found in LD_LIBRARY_PATH (toolchain_faiss)" >&2; exit 1; }
  cmake -S "${FAISS_ROOT}" -B "${FAISS_BUILD_DIR}" -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=ON \
    -DCMAKE_SHARED_LINKER_FLAGS="-Wl,-rpath,${mkl_lib}" \
    -DFAISS_ENABLE_GPU=OFF -DFAISS_ENABLE_PYTHON=OFF -DFAISS_ENABLE_RAFT=OFF -DFAISS_ENABLE_C_API=OFF \
    -DFAISS_OPT_LEVEL=generic -DBUILD_TESTING=OFF \
    -DCMAKE_C_COMPILER="$(command -v gcc)" -DCMAKE_CXX_COMPILER="$(command -v g++)"
  cmake --build "${FAISS_BUILD_DIR}" --target faiss -j"$JOBS"
  test -f "${FAISS_BUILD_DIR}/faiss/libfaiss.so"
}

deps_cotra() {
  toolchain_cotra
  mkdir -p "${COTRA_DEPS_PREFIX}"
  local d
  d=$(fetch libaio-0.3.113 https://deb.debian.org/debian/pool/main/liba/libaio/libaio_0.3.113.orig.tar.gz \
        2c44d1c5fd0d43752287c9ae1eb9c023f04ef848ea8d4aafa46e9aedb678200b)
  (cd "$d" && make -j"$JOBS" prefix="${COTRA_DEPS_PREFIX}" && make install prefix="${COTRA_DEPS_PREFIX}")

  d=$(fetch libevent-2.1.12-stable \
        https://github.com/libevent/libevent/releases/download/release-2.1.12-stable/libevent-2.1.12-stable.tar.gz \
        92e6de1be9ec176428fd2367677e61ceffc2ee1cb119035037a27d346b0403bb)
  autotools "$d" --disable-shared --enable-static --disable-openssl

  d=$(fetch memcached-1.6.28 https://memcached.org/files/memcached-1.6.28.tar.gz \
        b1d02d7e9887d80f4885a024931c8bbe9c16d333200d2dcadde8597892c54855)
  autotools "$d" --with-libevent="${COTRA_DEPS_PREFIX}"

  d=$(fetch libmemcached-1.0.18 https://launchpad.net/libmemcached/1.0/1.0.18/+download/libmemcached-1.0.18.tar.gz \
        e22c0bb032fde08f53de9ffbc5a128233041d9f33b5de022c0978a2149885f82)
  sed -i 's/if (opt_servers == false)/if (!opt_servers)/' "$d/clients/memflush.cc"   # does not compile with gcc >= 7
  autotools "$d" --disable-build-docs

  d=$(fetch gperftools-2.15 https://github.com/gperftools/gperftools/releases/download/gperftools-2.15/gperftools-2.15.tar.gz \
        c69fef855628c81ef56f12e3c58f2b7ce1f326c0a1fe783e5cae0b88cbbe9a80)
  autotools "$d"

  local zip="${SRC}/fmt-10.2.1.zip"   # fmt 10.2.1 (coromem)
  [[ -f "$zip" ]] || curl -fL --retry 3 -o "$zip" https://github.com/fmtlib/fmt/archive/refs/tags/10.2.1.zip
  echo "d368f9c39a33a3aef800f5be372ec1df1c12ad57ada1f60adc62f24c0e348469  ${zip}" | sha256sum -c --quiet -
  rm -rf "${SRC:?}/fmt-10.2.1"; (cd "$SRC" && unzip -q "$zip")
  cmake -S "${SRC}/fmt-10.2.1" -B "${SRC}/fmt-10.2.1-build" -DCMAKE_BUILD_TYPE=Release -DFMT_DOC=OFF -DFMT_TEST=OFF \
    -DCMAKE_INSTALL_PREFIX="${COTRA_DEPS_PREFIX}" -DCMAKE_CXX_COMPILER="$(command -v g++)"
  cmake --build "${SRC}/fmt-10.2.1-build" -j"$JOBS" --target install
}

deps_gtest() {
  toolchain_harmony
  local d
  d=$(fetch googletest-1.16.0 https://github.com/google/googletest/releases/download/v1.16.0/googletest-1.16.0.tar.gz \
        78c676fc63881529bf97bf9d45948d905a66833fbfa5318ea2cd7478cb98f399)
  cmake -S "$d" -B "$d-build" -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="${GTEST_ROOT}" \
    -DCMAKE_C_COMPILER="$CC" -DCMAKE_CXX_COMPILER="$CXX"
  cmake --build "$d-build" -j"$JOBS" --target install
}

for s in ${@:-faiss cotra gtest}; do
  "deps_$s"
done
echo "dependencies installed in ${DEPS_DIR}"
