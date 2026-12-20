from concurrent.futures import ThreadPoolExecutor
from functools import partial
from typing import TYPE_CHECKING

from reas.checking.lean import lean_available, lean_version
from reas.jsonl import merge_json, write_jsonl
from reas.provers.runner import race_vampire, run_e, tool_version, with_tptp_file
from reas.provers.szs import verdict_of
from reas.records import UNKNOWN_TRUTH, AtpRow, FormulaRow, load_formulas

if TYPE_CHECKING:
    from pathlib import Path

    from reas.config import Settings

SOLVERS = ("vampire", "eprover")


def run_formula(solver: str, limit: float, row: FormulaRow) -> AtpRow:
    with with_tptp_file(row["tptp"]) as path:
        res = race_vampire(path, limit) if solver == "vampire" else run_e(path, limit)
    verdict = verdict_of(res.status)
    scored = verdict != "none" and row["truth"] != UNKNOWN_TRUTH
    return {
        "id": row["id"],
        "status": res.status,
        "verdict": verdict,
        "seconds": round(res.seconds, 3),
        "correct": verdict == row["truth"] if scored else None,
        "limit": limit,
    }


def run_solver(
    settings: Settings, solver: str, rows: list[FormulaRow], limit: float
) -> list[AtpRow]:
    # Timings are wall-clock: keep the pool small so provers do not compete for cores.
    workers = settings.prover_workers
    if solver == "vampire":
        workers = max(1, workers // 2)
    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(partial(run_formula, solver, limit), rows))


def output_path(settings: Settings, solver: str, limit: float) -> Path:
    if limit == settings.prover_limit:
        return settings.atp_dir / f"{solver}.jsonl"
    return settings.atp_dir / "sweep" / f"{solver}_{limit:g}.jsonl"


def sweep_limits(settings: Settings, *, sweep: bool) -> list[float]:
    limits = {float(settings.prover_limit)}
    if sweep:
        limits |= set(settings.limit_sweep)
    return sorted(limits)


def run_atp(settings: Settings, *, sweep: bool = False) -> None:
    rows = load_formulas(settings.formulas_path)
    versions = {name: tool_version(name) for name in SOLVERS}
    if lean_available():
        versions["lean"] = lean_version()
    merge_json(settings.tools_path, versions)
    for solver in SOLVERS:
        for limit in sweep_limits(settings, sweep=sweep):
            results = run_solver(settings, solver, rows, limit)
            write_jsonl(output_path(settings, solver, limit), results)
            solved = [r for r in results if r["verdict"] != "none"]
            wrong = [r["id"] for r in solved if r["correct"] is False]
            print(
                f"{solver} @{limit:g}s: solved {len(solved)}/{len(results)}, "
                f"incorrect {len(wrong)} {wrong}"
            )
