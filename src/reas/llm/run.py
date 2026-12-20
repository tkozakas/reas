from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING

from reas.checking.lean import lean_version
from reas.jsonl import append_jsonl, merge_json
from reas.llm.client import (
    ChatClient,
    Model,
    is_transport_error,
    require_key,
    resolve_model,
)
from reas.llm.loop import Generate, solve_hybrid, solve_verdict
from reas.records import AttemptRow, FormulaRow, load_attempts, load_formulas

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from reas.config import Settings


def run_file_name(alias: str, mode: str, feedback: str, tag: str = "") -> str:
    suffix = "" if feedback == "error" else f"_{feedback}"
    tagged = f"_{tag}" if tag else ""
    return f"{alias}_{mode}{suffix}{tagged}.jsonl"


def solved_ids(runs_dir: Path, alias: str) -> set[str]:
    """Problems with an accepted proof-mode answer in the model's untagged or tagged runs."""
    return {
        line["id"]
        for path in runs_dir.glob(f"{alias}_hybrid*.jsonl")
        for line in load_attempts(path)
        if line["accepted"]
    }


type Job = tuple[FormulaRow, list[AttemptRow]]


def _solve(
    generate: Generate, model: Model, mode: str, settings: Settings, job: Job
) -> list[AttemptRow] | None:
    row, prior = job
    try:
        if mode == "hybrid":
            return solve_hybrid(generate, model, row, settings, prior)
        return solve_verdict(generate, model, row, settings.feedback)
    except Exception as exc:
        if not is_transport_error(exc):
            raise
        print(f"skipped {row['id']} after transport failures: {exc}")
        return None


def _reused_firsts(settings: Settings, alias: str, feedback: str) -> dict[str, AttemptRow]:
    path = settings.runs_dir / run_file_name(alias, "hybrid", "error")
    if not path.exists():
        return {}
    firsts = {}
    for line in load_attempts(path):
        if line["attempt"] == 1:
            copy = line.copy()
            copy["feedback"] = feedback
            copy["reused"] = True
            firsts[line["id"]] = copy
    return firsts


def _generator(settings: Settings, model: Model, generate: Generate | None) -> Generate:
    if generate is not None:
        return generate
    return ChatClient(model.provider, require_key(settings, model.provider), settings).generate


def _run_jobs(
    solve: Callable[[Job], list[AttemptRow] | None],
    jobs: list[Job],
    out: Path,
    workers: int,
    *,
    prior_stored: bool,
) -> None:
    with ThreadPoolExecutor(workers) as pool:
        futures = {pool.submit(solve, job): job for job in jobs}
        try:
            for future in as_completed(futures):
                skip = len(futures[future][1]) if prior_stored else 0
                for line in (future.result() or [])[skip:]:
                    append_jsonl(out, line)
        except Exception:
            pool.shutdown(wait=False, cancel_futures=True)
            raise


@dataclass(frozen=True)
class Selection:
    """Which problems a run takes and where it writes. The defaults give the plain run."""

    limit: int | None = None
    tag: str = ""
    unsolved_only: bool = False
    max_band: float | None = None
    unsolved_by: tuple[str, ...] = ()
    only_ids: frozenset[str] | None = None


def _selected(
    rows: list[FormulaRow], settings: Settings, alias: str, pick: Selection
) -> list[FormulaRow]:
    if pick.max_band is not None:
        rows = [r for r in rows if "band" not in r or float(r["band"]) <= pick.max_band]
    if pick.only_ids is not None:
        rows = [r for r in rows if r["id"] in pick.only_ids]
    skip_solved_by = (*((alias,) if pick.unsolved_only else ()), *pick.unsolved_by)
    for other in skip_solved_by:
        solved = solved_ids(settings.runs_dir, other)
        rows = [r for r in rows if r["id"] not in solved]
    return rows if pick.limit is None else rows[: pick.limit]


def run_llm(
    settings: Settings,
    model_name: str,
    mode: str,
    pick: Selection | None = None,
    generate: Generate | None = None,
) -> None:
    pick = pick or Selection()
    model = resolve_model(model_name)
    generate = _generator(settings, model, generate)
    rows = _selected(load_formulas(settings.formulas_path), settings, model.alias, pick)
    out_path = settings.runs_dir / run_file_name(model.alias, mode, settings.feedback, pick.tag)
    done = {r["id"] for r in load_attempts(out_path)} if out_path.exists() else set()
    todo = [r for r in rows if r["id"] not in done]
    firsts: dict[str, AttemptRow] = {}
    if mode == "hybrid" and settings.feedback != "error":
        firsts = _reused_firsts(settings, model.alias, settings.feedback)
        missing = sum(1 for r in todo if r["id"] not in firsts)
        if missing:
            print(f"skipped {missing} formulas without attempt 1 in the error run")
        todo = [r for r in todo if r["id"] in firsts]
    print(f"{model.alias} {mode}: {len(done)} done, {len(todo)} to run")
    jobs: list[Job] = [(r, [firsts[r["id"]]] if r["id"] in firsts else []) for r in todo]
    if mode == "hybrid":
        merge_json(settings.tools_path, {"lean": lean_version()})
    solve = partial(_solve, generate, model, mode, settings)
    _run_jobs(solve, jobs, out_path, settings.llm_workers, prior_stored=False)


def continue_hybrid(settings: Settings, model_name: str, generate: Generate | None = None) -> None:
    model = resolve_model(model_name)
    out_path = settings.runs_dir / run_file_name(model.alias, "hybrid", settings.feedback)
    by_id: dict[str, list[AttemptRow]] = {}
    for line in load_attempts(out_path):
        by_id.setdefault(line["id"], []).append(line)
    rows = {r["id"]: r for r in load_formulas(settings.formulas_path)}
    jobs: list[Job] = [
        (rows[fid], sorted(lines, key=lambda line: line["attempt"]))
        for fid, lines in by_id.items()
        if len(lines) < settings.max_attempts and not any(line["accepted"] for line in lines)
    ]
    print(f"{model.alias} hybrid: {len(jobs)} runs stopped early without an accepted answer")
    merge_json(settings.tools_path, {"lean": lean_version()})
    solve = partial(_solve, _generator(settings, model, generate), model, "hybrid", settings)
    _run_jobs(solve, jobs, out_path, settings.llm_workers, prior_stored=True)
