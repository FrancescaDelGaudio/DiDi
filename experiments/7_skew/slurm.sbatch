#!/usr/bin/env bash
# Slurm template: skew. Choose the node count on the command line, e.g.
#   sbatch -N 8 -t 12:00:00 slurm.sbatch --step runs --system pyramid --workload r1a_p50
# Two task slots per node: Pyramid* runs <nodes> + 2 processes, Harmony <nodes> + 1.
#SBATCH -J didi-skew
#SBATCH --ntasks-per-node=2
#SBATCH --exclusive
#SBATCH --mem=0
#SBATCH -o %x_%j.log
# Slurm runs a copy of this file: find the repository from the submission directory (root or any subfolder).
ROOT="${SLURM_SUBMIT_DIR}"; while [[ ! -f "${ROOT}/env.example.sh" && "${ROOT}" != / ]]; do ROOT="$(dirname "${ROOT}")"; done
exec "${ROOT}/experiments/7_skew/run.sh" "$@"
