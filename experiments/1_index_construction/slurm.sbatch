#!/usr/bin/env bash
# Slurm template: one index build. Choose the node count on the command line, e.g.
#   sbatch -N 8 -t 2-00:00:00 slurm.sbatch --system cotra --dataset DEEP100M --nodes 8
# Two task slots per node: Pyramid* runs <nodes> + 2 processes, Harmony <nodes> + 1.
#SBATCH -J didi-index
#SBATCH --ntasks-per-node=2
#SBATCH --exclusive
#SBATCH --mem=0
#SBATCH -o %x_%j.log
# Slurm runs a copy of this file: find the repository from the submission directory (root or any subfolder).
ROOT="${SLURM_SUBMIT_DIR}"; while [[ ! -f "${ROOT}/env.example.sh" && "${ROOT}" != / ]]; do ROOT="$(dirname "${ROOT}")"; done
exec "${ROOT}/experiments/1_index_construction/run.sh" "$@"
