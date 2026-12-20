#!/usr/bin/env bash
# Rechecks that the axioms of TPTP Axioms/GEO004+0.ax are contradictory: Lean on the proof in
# data/unsettled/geo004/inconsistent.lean, then Vampire on the lemma chain in steps/.
# Usage: scripts/check-geo004.sh [TPTP directory]
set -euo pipefail

root=$(cd "$(dirname "$0")/.." && pwd)
tptp=$(cd "${1:-$root/data/raw/tptp/TPTP-v10.0.0}" && pwd)
dir=$root/data/unsettled/geo004
cd "$root"

command -v lean >/dev/null || PATH="$HOME/.elan/bin:$PATH"

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
failed=0

# Runs the command after the first argument, storing its output in $work/out and the wall
# time in seconds in $1.
timed() {
    local var=$1
    shift
    local TIMEFORMAT=%R
    { time "$@" >"$work/out" 2>&1 || true; } 2>"$work/time"
    printf -v "$var" '%s' "$(<"$work/time")"
}

timed secs lean "$dir/inconsistent.lean"
if grep -q "'geo004_axioms_inconsistent' does not depend on any axioms" "$work/out"; then
    result="no axioms"
else
    result=failed
    failed=1
fi
printf '%-34s %-14s %6ss\n' inconsistent.lean "$result" "$secs"

steps=("$dir"/steps/*.p)
last=${steps[${#steps[@]} - 1]}
for step in "${steps[@]}"; do
    if [[ $step == "$last" ]]; then
        want=Unsatisfiable
    else
        want=Theorem
    fi
    timed secs vampire --mode casc -t 120 --include "$tptp" "$step"
    result=$(sed -n '/^% SZS status /{s/^% SZS status \([A-Za-z]*\).*/\1/p;q;}' "$work/out")
    [[ $result == "$want" ]] || failed=1
    printf '%-34s %-14s %6ss\n' "$(basename "$step")" "${result:-none}" "$secs"
done

if ((failed == 0)); then
    echo "GEO004+0 axioms are inconsistent: all checks passed"
else
    echo "some checks failed" >&2
fi
exit "$failed"
