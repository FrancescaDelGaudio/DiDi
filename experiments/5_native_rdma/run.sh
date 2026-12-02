#!/usr/bin/env bash
# Fig. 10 — MPI vs native RDMA with the same protocol (GP-ANN*, Pyramid*), DEEP100M on 8 nodes.
#
#   ./run.sh --system gp-ann|pyramid [--dry-run]
#
# Run inside an allocation of 8 nodes. Builds: gp-ann mpi_l2_np<p> / rdma_l2_np<p>, pyramid mpi / rdma.
# MPI and RDMA runs alternate (ABBA): repeat r runs MPI first when r is odd, RDMA first when r is even.
#   real runs           GP-ANN* 5 repeats, Pyramid* 6 repeats       (QPS, Fig. 10a)
#   communication-only  3 repeats (GP_COMM_ONLY=1 / PYR_COMM_ONLY=1)  (Fig. 10b, 10c)
# Output: $OUTPUT_DIR/5_native_rdma/<system>/{real,comm}/{mpi,rdma}/rep<r>/
source "$(dirname "$0")/../common/args.sh"
need SYSTEM
DATASET=DEEP100M NODES=8 REPEATS_COMM=3
OUT="${OUTPUT_DIR}/5_native_rdma/${SYSTEM}"
mapfile -t CFG < <($DIDI exp-runs 5 "$SYSTEM")

case "$SYSTEM" in
  gp-ann)  REPEATS_REAL=5; RING=128; COMM=GP_COMM_ONLY; V_MPI=mpi_l2; V_RDMA=rdma_l2 ;;
  pyramid) REPEATS_REAL=6; RING=16;  COMM=PYR_COMM_ONLY; V_MPI=mpi; V_RDMA=rdma ;;
  *) echo "$SYSTEM: not part of this experiment" >&2; exit 1 ;;
esac

ab() {  # mode repeats   (per repeat and configuration: MPI and RDMA back to back, order alternated)
  local mode=$1 reps=$2 rep c v extra
  for rep in $(seq 1 "$reps"); do
    local order=(mpi rdma); (( rep % 2 == 0 )) && order=(rdma mpi)
    for c in "${CFG[@]}"; do
      for v in "${order[@]}"; do
        extra="GP_RDMA_RING_MB=${RING}"; [[ $mode == comm ]] && extra+=" ${COMM}=1"
        local vv=$V_MPI; [[ $v == rdma ]] && vv=$V_RDMA
        VARIANT=$vv EXTRA_ENV="$extra" "${SYSTEM}_search" "$DATASET" "$NODES" "${OUT}/${mode}/${v}/rep${rep}" "$c"
      done
    done
  done
}
ab real "$REPEATS_REAL"
ab comm "$REPEATS_COMM"
