#!/usr/bin/env bash
# Slurm template: time_breakdown. Choose the node count on the command line, e.g.
#   sbatch -N 8 -t 12:00:00 slurm.sbatch --system pyramid
# Two task slots per node: Pyramid* runs <nodes> + 2 processes, Harmony <nodes> + 1.
#SBATCH -J didi-time_breakdown
#SBATCH --ntasks-per-node=2
#SBATCH --exclusive
#SBATCH --mem=0
#SBATCH -o %x_%j.log
cd "${SLURM_SUBMIT_DIR}"
exec ./run.sh "$@"
