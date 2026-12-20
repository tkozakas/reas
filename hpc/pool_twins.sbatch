#!/usr/bin/env bash
#SBATCH --partition=main
#SBATCH --nodes=1
#SBATCH --exclusive
#SBATCH --cpus-per-task=48
#SBATCH --mem=0
#SBATCH --time=02:00:00
set -euo pipefail

REPO=${HPC_REPO:-/scratch/lustre/home/$USER/reas}
export PATH="$HOME/.local/bin:$HOME/.elan/bin:$PATH"
umask 077
cd "$REPO"
uv sync --frozen
# Mace4 and Vampire each take one core and little memory, so 46 workers fit a 48-core node.
POOL_WORKERS=46 uv run python hpc/pool_twins.py
