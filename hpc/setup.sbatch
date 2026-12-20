#!/usr/bin/env bash
#SBATCH --partition=main
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=04:00:00
set -euo pipefail

REPO=${HPC_REPO:-/scratch/lustre/home/$USER/reas}
export PATH="$HOME/.local/bin:$HOME/.elan/bin:$PATH"
cd "$REPO"

if ! command -v uv >/dev/null; then
    curl -LsSf https://astral.sh/uv/install.sh | sh
fi

if ! command -v elan >/dev/null; then
    curl -sSfL https://raw.githubusercontent.com/leanprover/elan/master/elan-init.sh \
        | sh -s -- -y --no-modify-path --default-toolchain "$(cat lean-toolchain)"
fi
elan toolchain install "$(cat lean-toolchain)"
lean --version

scripts/install-provers.sh "$HOME/.local/bin"

uv sync
