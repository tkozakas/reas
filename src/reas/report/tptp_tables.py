import math
from typing import TYPE_CHECKING, Any

from reas.dataset.tptp import NEAR_MISS_KIND
from reas.llm.client import MODELS
from reas.report.latex import escape, table
from reas.report.stats import num, pct
from reas.report.tptp_data import (
    HYBRID,
    bands,
    hybrids_at,
    ids_in_band,
    median_seconds,
    overlap,
    per_solved,
    provers_at,
    run_at,
    time_label,
)

if TYPE_CHECKING:
    from pathlib import Path

    from reas.records import FormulaRow
    from reas.report.tptp_data import Inputs, System
    from reas.report.tptp_limit import Limits

UNAVAILABLE = "n/a"


def _band_row(label: str, members: list[FormulaRow], candidates: object) -> list[str]:
    valid = sum(1 for f in members if f["truth"] == "valid")
    near = sum(1 for f in members if f.get("kind") == NEAR_MISS_KIND)
    return [
        label,
        str(candidates),
        str(len(members)),
        str(valid),
        str(len(members) - valid - near),
        str(near),
    ]


def _band_rows(formulas: list[FormulaRow], stats: dict[str, Any]) -> list[list[str]]:
    candidates = stats.get("candidates_per_band", {})
    rows = [
        _band_row(
            band, [f for f in formulas if f.get("band") == band], candidates.get(band, UNAVAILABLE)
        )
        for band in bands(formulas)
    ]
    total = sum(candidates.values()) if candidates else UNAVAILABLE
    rows.append(_band_row("\\hline Total", formulas, total))
    return rows


def dataset_table(path: Path, inputs: Inputs) -> None:
    header = ["Band", "Candidates", "Selected", "Valid", "Not valid", "Near-miss"]
    table(path, "l" + " r" * 5, header, _band_rows(inputs.formulas, inputs.stats))


def _outcomes(system: System) -> list[str]:
    right = len(system.solved)
    wrong = len(system.answered) - right if system.family != HYBRID else 0
    total = len(system.ids)
    return [str(right), str(wrong), str(total - right - wrong), pct(right, total)]


def _speed(system: System) -> list[str]:
    cost = per_solved(system.cost, system)
    return [
        num(median_seconds(system), 2) if system.solved else UNAVAILABLE,
        "" if math.isnan(cost) else num(cost, 3),
    ]


def _by_result(aliases: list[str], systems: dict[str, System]) -> list[str]:
    return sorted(aliases, key=lambda a: -len(systems[a].solved) if a in systems else 0)


def _within(system: System | None, seconds: float) -> str:
    if system is None:
        return UNAVAILABLE
    return str(sum(1 for t in system.solved.values() if t <= seconds))


def proof_table(path: Path, inputs: Inputs, limits: Limits, times: tuple[float, float]) -> None:
    short, long = times
    rows = [
        [
            escape(s.label),
            "",
            _within(s, short),
            _within(run_at(inputs, s, long), long),
            *_speed(s),
        ]
        for s in inputs.provers
    ]
    for alias in _by_result(inputs.models, inputs.hybrids):
        name = "\\hline " + escape(MODELS[alias].label)
        for label, tokens, system in (
            (name, limits.short_tokens, inputs.hybrids.get(alias)),
            ("", limits.long_tokens, limits.long_hybrids.get(alias)),
        ):
            speed = _speed(system) if system is not None else [UNAVAILABLE] * 2
            rows.append([label, str(tokens), _within(system, short), _within(system, long), *speed])
    header = [
        "System",
        "Limit",
        f"Solved within {time_label(short)}",
        f"Solved within {time_label(long)}",
        "Median s",
        "Cost per solved",
    ]
    table(path, "l r r r r r", header, rows)


def verdict_table(path: Path, inputs: Inputs, limits: Limits) -> None:
    # A prover answers only with a finished proof or countermodel, so its answers are all right.
    rows = [
        [escape(s.label), "", *_outcomes(s)[:3], "100.0\\%", *_speed(s)] for s in inputs.provers
    ]
    for alias in _by_result(inputs.models, inputs.verdicts):
        name = "\\hline " + escape(MODELS[alias].label)
        for label, tokens, system in (
            (name, limits.short_tokens, inputs.verdicts.get(alias)),
            ("", limits.long_tokens, limits.long_verdicts.get(alias)),
        ):
            values = [*_outcomes(system), *_speed(system)] if system else [UNAVAILABLE] * 6
            rows.append([label, str(tokens), *values])
    header = [
        "System",
        "Limit",
        "Right",
        "Wrong",
        "No answer",
        "Accuracy",
        "Median s",
        "Cost per solved",
    ]
    table(path, "l r r r r r r r", header, rows)


def overlap_table(path: Path, inputs: Inputs, limit: float) -> None:
    provers = provers_at(inputs, limit)
    hybrids = list(hybrids_at(inputs, limit).values())
    rows = []
    for band in bands(inputs.formulas):
        counts = overlap(provers, hybrids, ids_in_band(inputs.formulas, band))
        rows.append([band, *(str(c) for c in counts)])
    table(path, "l r r r r", ["Band", "Both", "Provers only", "Models only", "Neither"], rows)
