#!/usr/bin/env bash
#SBATCH --partition=main
#SBATCH --nodes=1
#SBATCH --cpus-per-task=48
#SBATCH --mem=0
#SBATCH --time=02:30:00
set -euo pipefail

REPO=${HPC_REPO:-/scratch/lustre/home/$USER/reas}
export PATH="$HOME/.local/bin:$HOME/.elan/bin:$PATH"
cd "$REPO"
uv sync --frozen
# 24 E workers capped at 12 GB each stay inside the node memory.
export REAS_E_MEMORY_MB=12000
uv run python hpc/fixups.py
