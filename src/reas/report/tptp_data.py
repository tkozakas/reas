import math
import statistics
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any

from reas.llm.client import MODELS

if TYPE_CHECKING:
    from collections.abc import Collection

    from reas.records import AtpRow, AttemptRow, FormulaRow
    from reas.report.runs import AttemptsById

NAN = math.nan
HYBRID = "hybrid"
VERDICT = "verdict"
PROVER = "prover"
TUNED_ALIAS_SUFFIX = "-tuned"


@dataclass(frozen=True)
class System:
    name: str
    label: str
    family: str
    ids: frozenset[str]
    answered: frozenset[str]
    solved: dict[str, float]
    cost: float | None = None
    attempts: AttemptsById = field(default_factory=dict)
    seconds: dict[str, float] = field(default_factory=dict)


def _wall(line_seconds: list[tuple[float, float]]) -> float:
    return sum(llm + check for llm, check in line_seconds)


def prover_system(name: str, rows: list[AtpRow]) -> System:
    answered = {r["id"] for r in rows if r["verdict"] != "none"}
    return System(
        name=name,
        label=name,
        family=PROVER,
        ids=frozenset(r["id"] for r in rows),
        answered=frozenset(answered),
        solved={r["id"]: r["seconds"] for r in rows if r["id"] in answered and r["correct"]},
        seconds={r["id"]: r["seconds"] for r in rows},
    )


def _paid(lines: list[AttemptRow]) -> list[AttemptRow]:
    return [x for x in lines if not x.get("reused")]


def _total_cost(lines: list[AttemptRow]) -> float | None:
    costs = [x["cost_usd"] for x in lines if x["cost_usd"] is not None]
    return sum(costs) if costs else None


def hybrid_system(name: str, label: str, runs: AttemptsById) -> System:
    solved = {}
    for fid, lines in runs.items():
        accepted = [line for line in lines if line["accepted"]]
        if accepted:
            upto = accepted[0]["attempt"]
            solved[fid] = _wall(
                [(x["llm_seconds"], x["check_seconds"]) for x in lines if x["attempt"] <= upto]
            )
    return System(
        name=name,
        label=label,
        family=HYBRID,
        ids=frozenset(runs),
        answered=frozenset(solved),
        solved=solved,
        cost=_total_cost([x for ls in runs.values() for x in _paid(ls)]),
        attempts=runs,
    )


def verdict_system(name: str, label: str, runs: AttemptsById, truth: dict[str, str]) -> System:
    first = {fid: lines[0] for fid, lines in runs.items()}
    answered = {fid for fid, line in first.items() if line["claimed_verdict"] is not None}
    return System(
        name=name,
        label=label,
        family=VERDICT,
        ids=frozenset(runs),
        answered=frozenset(answered),
        solved={
            fid: line["llm_seconds"] + line["check_seconds"]
            for fid, line in first.items()
            if line["claimed_verdict"] == truth[fid]
        },
        cost=sum(line["cost_usd"] or 0.0 for line in first.values()),
        attempts=runs,
    )


def percent(n: float, d: float) -> float:
    return 100 * n / d if d else NAN


def truncated_share(runs: AttemptsById) -> float:
    lines = [x for ls in runs.values() for x in ls]
    return percent(sum(1 for x in lines if x.get("finish_reason") == "length"), len(lines))


def share(system: System, within: Collection[str] | None = None) -> float:
    ids = system.ids if within is None else system.ids & set(within)
    return percent(sum(1 for fid in ids if fid in system.solved), len(ids))


def share_by_attempt(system: System, attempt: int) -> float:
    solved = sum(
        1
        for lines in system.attempts.values()
        if any(x["accepted"] and x["attempt"] <= attempt for x in lines)
    )
    return percent(solved, len(system.ids))


def median_seconds(system: System) -> float:
    return statistics.median(system.solved.values()) if system.solved else NAN


def per_solved(total: float | None, system: System) -> float:
    return total / len(system.solved) if total is not None and system.solved else NAN


def bands(formulas: list[FormulaRow]) -> list[str]:
    return sorted({f.get("band", "") for f in formulas}, key=float)


def ids_in_band(formulas: list[FormulaRow], band: str) -> set[str]:
    return {f["id"] for f in formulas if f.get("band") == band}


def run_at(inputs: Inputs, system: System, limit: float) -> System:
    # A prover run with a longer limit answers every problem it solves within a shorter one at
    # the same time, so the shortest run that covers the limit stands for it.
    runs = inputs.sweep.get(system.name, {})
    longer = sorted(t for t in runs if t >= limit)
    return runs[longer[0]] if longer else system


def within(system: System, limit: float) -> System:
    return replace(system, solved={fid: t for fid, t in system.solved.items() if t <= limit})


def provers_at(inputs: Inputs, limit: float) -> list[System]:
    return [within(run_at(inputs, s, limit), limit) for s in inputs.provers]


def hybrids_at(inputs: Inputs, limit: float) -> dict[str, System]:
    return {alias: within(s, limit) for alias, s in inputs.hybrids.items()}


# Limits of a minute or more read better in minutes.
MINUTE_LABEL_FROM = 60


def time_label(seconds: float) -> str:
    return f"{seconds / 60:g} min" if seconds >= MINUTE_LABEL_FROM else f"{seconds:g} s"


def overlap(
    provers: list[System], hybrids: list[System], ids: set[str]
) -> tuple[int, int, int, int]:
    by_prover = {fid for s in provers for fid in s.solved if fid in ids}
    by_hybrid = {fid for s in hybrids for fid in s.solved if fid in ids}
    both = len(by_prover & by_hybrid)
    return (
        both,
        len(by_prover - by_hybrid),
        len(by_hybrid - by_prover),
        len(ids) - both - len(by_prover ^ by_hybrid),
    )


@dataclass(frozen=True)
class Inputs:
    formulas: list[FormulaRow]
    stats: dict[str, Any]
    provers: list[System]
    sweep: dict[str, dict[float, System]]
    hybrids: dict[str, System]
    verdicts: dict[str, System]

    @property
    def models(self) -> list[str]:
        return [alias for alias in MODELS if alias in self.hybrids or alias in self.verdicts]

    @property
    def systems(self) -> list[System]:
        return [*self.provers, *self.hybrids.values(), *self.verdicts.values()]

    def comparison(self) -> Inputs:
        # The comparison chapter covers the models as they are, so tuned models stay out of it.
        hybrids = {a: s for a, s in self.hybrids.items() if not a.endswith(TUNED_ALIAS_SUFFIX)}
        verdicts = {a: s for a, s in self.verdicts.items() if not a.endswith(TUNED_ALIAS_SUFFIX)}
        return replace(self, hybrids=hybrids, verdicts=verdicts)
