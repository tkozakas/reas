#!/usr/bin/env bash
#SBATCH --partition=main
#SBATCH --nodes=1
#SBATCH --cpus-per-task=48
#SBATCH --mem=64G
#SBATCH --time=06:00:00
set -euo pipefail

REPO=${HPC_REPO:-/scratch/lustre/home/$USER/reas}
export PATH="$HOME/.local/bin:$PATH"
cd "$REPO"

vampire --version | head -1
eprover --version | head -1
uv sync --frozen

# Every prover limit runs on this one node, so all prover times come from the same hardware.
uv run reas run-atp --suite "${1:-tptp}" --sweep --workers 46
