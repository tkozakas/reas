#!/usr/bin/env bash
set -euo pipefail

usage() {
    echo "usage: hpc/submit.sh [--no-wait] [--time HH:MM:SS] <job.sbatch> [args...]" >&2
    echo "HPC_USER comes from the environment or from .env" >&2
    exit 2
}

LOCAL=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
if [[ -f "$LOCAL/.env" ]]; then
    set -a
    # shellcheck disable=SC1091
    . "$LOCAL/.env"
    set +a
fi

wait_for_job=1
sbatch_opts=""
while [[ "${1:-}" == --* ]]; do
    case $1 in
        --no-wait) wait_for_job=0; shift ;;
        --time) sbatch_opts+=" --time $2"; shift 2 ;;
        *) usage ;;
    esac
done
[[ $# -ge 1 ]] || usage
[[ -n "${HPC_USER:-}" ]] || { echo "HPC_USER is not set" >&2; usage; }

job=$1
shift

HPC_HOST=${HPC_HOST:-hpc.mif.vu.lt}
REPO=${HPC_REPO:-/scratch/lustre/home/$HPC_USER/reas}

SSH_OPTS=(-o ServerAliveInterval=30 -o ServerAliveCountMax=6)
if [[ -n "${HPC_KEY:-}" ]]; then
    SSH_OPTS+=(-i "$HPC_KEY")
fi
remote() { ssh "${SSH_OPTS[@]}" "$HPC_USER@$HPC_HOST" "$@"; }

pull_results() {
    local dir name
    for dir in "$LOCAL"/data/*/; do
        name=$(basename "$dir")
        [[ "$name" == raw ]] && continue
        rsync -az -e "ssh ${SSH_OPTS[*]}" --include 'atp/***' --include verify.json --exclude '*' \
            "$HPC_USER@$HPC_HOST:$REPO/data/$name/" "$dir" 2>/dev/null || true
    done
    mkdir -p "$LOCAL/hpc/logs"
    rsync -az -e "ssh ${SSH_OPTS[*]}" "$HPC_USER@$HPC_HOST:$REPO/hpc/logs/" "$LOCAL/hpc/logs/"
}

remote "mkdir -p '$REPO'"
rsync -az -e "ssh ${SSH_OPTS[*]}" \
    --exclude .venv --exclude .git --exclude data/raw --exclude docs/.build \
    --exclude hpc/logs --exclude __pycache__ \
    "$LOCAL/" "$HPC_USER@$HPC_HOST:$REPO/"

job_name=$(basename "$job" .sbatch)
quoted_args=$(printf ' %q' "$@")
job_id=$(remote "cd '$REPO' && mkdir -p hpc/logs && HPC_REPO='$REPO' sbatch --parsable$sbatch_opts --job-name '$job_name' --chdir '$REPO' --output 'hpc/logs/%x-%j.out' '$job'$quoted_args")
job_id=${job_id%%;*}
echo "submitted job $job_id"

if [[ $wait_for_job -eq 0 ]]; then
    exit 0
fi

log="$REPO/hpc/logs/$job_name-$job_id.out"

ssh "${SSH_OPTS[@]}" "$HPC_USER@$HPC_HOST" "tail -F -n +1 '$log' 2>/dev/null" &
tail_pid=$!
trap 'kill "$tail_pid" 2>/dev/null || true; echo; echo "stopped streaming, job $job_id keeps running"; exit 130' INT

while remote "squeue -h -j $job_id" | grep -q .; do
    sleep 20
done

sleep 2
kill "$tail_pid" 2>/dev/null || true
wait "$tail_pid" 2>/dev/null || true
trap - INT

pull_results
state=$(remote "sacct -n -X -P -j $job_id -o State" | head -n 1)
echo "job $job_id finished: $state"
[[ "$state" == COMPLETED* ]]
