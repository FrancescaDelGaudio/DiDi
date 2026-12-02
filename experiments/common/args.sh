# Shared argument parsing and environment for experiments/*/run.sh.
#   --system S   gp-ann | pyramid | harmony | cotra | distributedann
#   --dataset D  DEEP10M | DEEP100M | TTI10M | TTI100M | MSMARCO10M | MSMARCO100M
#   --nodes N    4 | 6 | 8
#   --runs "r1;r2;..."   subset of the configurations (default: all of configs/<system>/search.yaml)
#   --dry-run    print the commands only
set -euo pipefail
DIDI_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
# shellcheck source=/dev/null
source "${DIDI_ROOT}/env.sh"
source "${DIDI_ROOT}/experiments/common/launch.sh"

SYSTEM="" DATASET="" NODES="" RUNS=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --system) SYSTEM=$2; shift 2 ;;
    --dataset) DATASET=$2; shift 2 ;;
    --nodes) NODES=$2; shift 2 ;;
    --runs) IFS=';' read -r -a RUNS <<< "$2"; shift 2 ;;
    --dry-run) export DRY_RUN=1; shift ;;
    -h|--help) sed -n '2,/^set -euo/p' "$0" | sed '$d'; exit 0 ;;
    *) echo "unknown argument $1" >&2; exit 1 ;;
  esac
done
need() { local v; for v in "$@"; do [[ -n "${!v}" ]] || { echo "missing --${v,,}" >&2; exit 1; }; done; }
case "${SYSTEM:-gp-ann}" in gp-ann|pyramid|harmony|cotra|distributedann) ;; *) echo "unknown system $SYSTEM" >&2; exit 1 ;; esac
# run-time environment of the system (modules / MPI / libraries of env.sh, the same as for the build)
if [[ -n "$SYSTEM" ]]; then set +u; "toolchain_${SYSTEM}" >/dev/null 2>&1; set -u; fi
