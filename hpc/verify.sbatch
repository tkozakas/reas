#!/usr/bin/env bash
#SBATCH --partition=main
#SBATCH --nodes=1
#SBATCH --cpus-per-task=48
#SBATCH --mem=64G
#SBATCH --time=04:00:00
set -euo pipefail

REPO=${HPC_REPO:-/scratch/lustre/home/$USER/reas}
export PATH="$HOME/.local/bin:$HOME/.elan/bin:$PATH"
cd "$REPO"

lean --version
uv sync --frozen

# Every answer the checker accepted on the laptop is checked again here, with the same Lean.
uv run reas verify-accepted --suite "${1:-tptp}" --workers 46
