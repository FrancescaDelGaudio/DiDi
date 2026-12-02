#!/usr/bin/env bash
# Slurm template: compile every binary on one compute node (same CPU as the experiments: -march=native).
#   sbatch -p <partition> systems/build.sbatch [system ...]
#SBATCH -J didi-build
#SBATCH -N 1
#SBATCH --exclusive
#SBATCH -t 08:00:00
#SBATCH -o build_%j.log
ROOT="${SLURM_SUBMIT_DIR}"; while [[ ! -f "${ROOT}/env.example.sh" && "${ROOT}" != / ]]; do ROOT="$(dirname "${ROOT}")"; done
cd "${ROOT}"
exec ./systems/build_all.sh "$@"
