#!/usr/bin/env bash
# Slurm template: prepare one dataset on one node (download, exact ground truth, formats), e.g.
#   sbatch -t 1-00:00:00 datasets/prepare.sbatch all DEEP100M
#   sbatch -t 04:00:00   datasets/prepare.sbatch learn            # DEEP learn set, for experiments/7_skew
#SBATCH -J didi-data
#SBATCH -N 1
#SBATCH --exclusive
#SBATCH --mem=0
#SBATCH -o %x_%j.log
ROOT="${SLURM_SUBMIT_DIR}"; while [[ ! -f "${ROOT}/env.example.sh" && "${ROOT}" != / ]]; do ROOT="$(dirname "${ROOT}")"; done
cd "${ROOT}"
source ./env.sh
exec python3 datasets/prepare.py "$@"
