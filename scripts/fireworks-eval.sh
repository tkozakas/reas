#!/usr/bin/env bash
# Serves a tuned model on a preemptible Fireworks deployment, runs every RUN (one string of run-llm
# arguments without --model and --workers) on it in parallel and deletes the deployment on exit.
# ALIAS reaches that deployment through the exported FIREWORKS_DEPLOYMENT.
set -euo pipefail

usage="usage: FIREWORKS_ACCOUNT=<account> scripts/fireworks-eval.sh MODEL_ID DEPLOYMENT_ID ALIAS [RUN...]"
[[ $# -ge 3 ]] || { echo "$usage" >&2; exit 2; }
account=${FIREWORKS_ACCOUNT:?$usage}
model=$1
deployment=$2
export FIREWORKS_DEPLOYMENT=$deployment
alias=$3
if [[ $# -ge 4 ]]; then
    runs=("${@:4}")
else
    runs=("--suite tptp --mode hybrid" "--suite tptp --mode verdict")
fi
shape=${SHAPE:-accounts/fireworks/deploymentShapes/vj94fipc}
run_timeout=${RUN_TIMEOUT:-3600}
log_dir=${LOG_DIR:-/tmp}

repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$repo"
export PATH="$HOME/.elan/bin:$PATH" PYTHONUNBUFFERED=1
key=$(grep '^FIREWORKS_API_KEY=' .env 2>/dev/null | cut -d= -f2- || true)
[[ -n "$key" ]] || { echo "FIREWORKS_API_KEY is missing from $repo/.env" >&2; exit 1; }
api=https://api.fireworks.ai/v1/accounts/$account
served="accounts/$account/models/$model#accounts/$account/deployments/$deployment"

delete() {
    echo "delete $(date +%H:%M)"
    curl -s -X DELETE "$api/deployments/$deployment?ignoreChecks=true" \
        -H "Authorization: Bearer $key" | head -c 200
    echo
}
trap delete EXIT

echo "create $(date +%H:%M)"
curl -s -X POST "$api/deployments?deploymentId=$deployment" \
    -H "Authorization: Bearer $key" -H "Content-Type: application/json" \
    -d "{\"baseModel\":\"accounts/$account/models/$model\",\"deploymentShape\":\"$shape\",\"preemptible\":true,\"minReplicaCount\":1,\"maxReplicaCount\":1}" \
    | head -c 200
echo

code=0
for _ in $(seq 1 50); do
    code=$(curl -s -o /dev/null -w "%{http_code}" -m 120 https://api.fireworks.ai/inference/v1/chat/completions \
        -H "Authorization: Bearer $key" -H "Content-Type: application/json" \
        -d "{\"model\":\"$served\",\"messages\":[{\"role\":\"user\",\"content\":\"yes or no: is 17 prime\"}],\"max_tokens\":50}" \
        || true)
    [[ "$code" == 200 ]] && break
    sleep 45
done
echo "ready $code $(date +%H:%M)"
[[ "$code" == 200 ]] || exit 1
sleep 60

limit=()
if command -v timeout >/dev/null; then
    limit=(timeout "$run_timeout")
fi
pids=()
for run in "${runs[@]}"; do
    read -r -a words <<<"$run"
    workers=32
    [[ " ${words[*]-} " == *" --mode hybrid "* ]] && workers=48
    slug=$(printf '%s' "$run" | tr -cs 'A-Za-z0-9' '-')
    slug=${slug#-}
    slug=${slug%-}
    log="$log_dir/$alias-$slug.log"
    echo "run-llm $run, log in $log"
    ${limit[@]+"${limit[@]}"} uv run reas run-llm ${words[@]+"${words[@]}"} --model "$alias" \
        --workers "$workers" >"$log" 2>&1 &
    pids+=($!)
done
status=0
for pid in "${pids[@]}"; do
    wait "$pid" || status=1
done
echo "runs done $(date +%H:%M)"
exit "$status"
