import statistics
from collections import Counter
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from reas.llm.client import MODELS
from reas.report.latex import stack, table
from reas.report.runs import PROVERS
from reas.report.tptp_data import (
    bands,
    hybrids_at,
    ids_in_band,
    provers_at,
    time_label,
)
from reas.report.tptp_plots import write_dat

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence
    from pathlib import Path

    from reas.report.tptp_data import Inputs, System

ALL_LABEL = "All systems"
EMPTY = 0.0
LONG_SOLVED_KEYS = ("Carbon", "Kimi", "Flash")
LONG_COST_KEYS = ("Carbon", "Flash")
VAMPIRE_PAIR_KEY = "Carbon"


@dataclass(frozen=True)
class Member:
    label: str
    solved: dict[str, float]
    seconds: dict[str, float]
    cost: dict[str, float]
    is_model: bool
    # Macro and plot-column name, letters only, while label is the text shown in tables.
    key: str = ""


@dataclass(frozen=True)
class Row:
    label: str
    solved: frozenset[str]
    by_model: int
    model_first: frozenset[str]
    mean: float
    cost: float


def _prover(system: System) -> Member:
    return Member(system.name, system.solved, system.seconds, {}, is_model=False, key=system.name)


def _hybrid(label: str, key: str, system: System) -> Member:
    seconds: dict[str, float] = {}
    cost: dict[str, float] = {}
    for fid, lines in system.attempts.items():
        paid = [x for x in lines if not x.get("reused")]
        seconds[fid] = sum(x["llm_seconds"] + x["check_seconds"] for x in paid)
        cost[fid] = sum(x["cost_usd"] or EMPTY for x in paid)
    return Member(label, system.solved, seconds, cost, is_model=True, key=key)


def available(inputs: Inputs) -> bool:
    return len(inputs.provers) == len(PROVERS) and bool(inputs.hybrids)


def members(inputs: Inputs, limit: float) -> tuple[list[Member], list[Member]]:
    # Every member gets the same time per problem. A prover uses its shortest run that covers
    # the limit, and every member keeps only the problems it solved within the limit.
    provers = [_prover(s) for s in provers_at(inputs, limit)]
    hybrids = hybrids_at(inputs, limit)
    models = [_hybrid(MODELS[a].label, MODELS[a].plot_key, s) for a, s in hybrids.items()]
    return provers, models


def _name(parts: Sequence[Member]) -> str:
    labels = [m.label for m in parts]
    return labels[0] if len(labels) == 1 else f"{', '.join(labels[:-1])} and {labels[-1]}"


def _spent(model: Member, fid: str, stop: float) -> float:
    cost, seconds = model.cost.get(fid, EMPTY), model.seconds.get(fid, EMPTY)
    if seconds <= stop:
        return cost
    # A request cancelled when another member answers or the time runs out is billed up to then.
    return cost * stop / seconds


def race(parts: Sequence[Member], ids: Collection[str], limit: float) -> Row:
    times: dict[str, float] = {}
    model_first: set[str] = set()
    cost = EMPTY
    for fid in ids:
        finishers = [(m.solved[fid], m.is_model) for m in parts if fid in m.solved]
        stop, won_by_model = min(finishers) if finishers else (limit, False)
        if finishers:
            times[fid] = stop
            if won_by_model:
                model_first.add(fid)
        cost += sum(_spent(m, fid, stop) for m in parts if m.is_model)
    values = list(times.values())
    return Row(
        label=_name(parts),
        solved=frozenset(times),
        by_model=len(model_first),
        model_first=frozenset(model_first),
        mean=statistics.fmean(values) if values else EMPTY,
        cost=cost,
    )


def _groups(provers: list[Member], models: list[Member]) -> list[list[Member]]:
    vampire = provers[0]
    return [
        *([p] for p in provers),
        provers,
        *([vampire, m] for m in models),
        *([*provers, m] for m in models),
        [*provers, *models],
    ]


def _races(inputs: Inputs, limit: float) -> list[Row]:
    ids = frozenset(f["id"] for f in inputs.formulas)
    groups = _groups(*members(inputs, limit))
    rows = [race(g, ids, limit) for g in groups]
    return [*rows[:-1], replace(rows[-1], label=ALL_LABEL)]


def portfolio_table(path: Path, inputs: Inputs, limits: tuple[float, float]) -> None:
    short, long = limits
    pairs = sorted(
        zip(_races(inputs, short), _races(inputs, long), strict=True),
        key=lambda p: (-len(p[1].solved), -len(p[0].solved), p[1].mean),
    )
    rows = [
        [
            b.label,
            str(len(a.solved)),
            str(a.by_model),
            str(len(b.solved)),
            str(b.by_model),
            f"{b.mean:.1f}",
            f"{b.cost:.2f}",
        ]
        for a, b in pairs
    ]
    header = [
        "Systems",
        stack("Solved within", time_label(short)),
        stack("Model first", f"within {time_label(short)}"),
        stack("Solved within", time_label(long)),
        stack("Model first", f"within {time_label(long)}"),
        "Mean s",
        "Cost",
    ]
    table(path, "l c c | c c | r r", header, rows)


def portfolio_plot(path: Path, inputs: Inputs, limit: float) -> None:
    provers, models = members(inputs, limit)
    header = ["band", provers[0].key, "Provers", *(f"ProversWith{m.key}" for m in models), "All"]
    rows: list[list[float | str]] = []
    for band in bands(inputs.formulas):
        ids = frozenset(ids_in_band(inputs.formulas, band))
        groups = [[provers[0]], provers, *([*provers, m] for m in models), [*provers, *models]]
        counts = [len(race(g, ids, limit).solved) for g in groups]
        rows.append([band, *counts])
    write_dat(path, header, rows)


def _first_bands(inputs: Inputs, limit: float) -> dict[str, Counter[str]]:
    provers, models = members(inputs, limit)
    band = {f["id"]: f.get("band", "") for f in inputs.formulas}
    return {
        m.label: Counter(band[fid] for fid in race([*provers, m], band, limit).model_first)
        for m in models
    }


def first_bands_table(path: Path, inputs: Inputs, limits: tuple[float, float]) -> None:
    short, long = limits
    at_long, at_short = _first_bands(inputs, long), _first_bands(inputs, short)
    shown = sorted({b for c in at_long.values() for b in c}, key=float)
    rows = [
        [
            label,
            *(str(counts[b]) for b in shown),
            str(sum(counts.values())),
            str(sum(at_short[label].values())),
        ]
        for label, counts in sorted(at_long.items(), key=lambda kv: -sum(kv[1].values()))
    ]
    header = [
        "Model",
        *(f"Band {b}" for b in shown),
        f"Total within {time_label(long)}",
        f"Total within {time_label(short)}",
    ]
    table(path, "l" + " r" * (len(header) - 1), header, rows)


def first_bands_numbers(inputs: Inputs, limit: float) -> dict[str, str]:
    counts = _first_bands(inputs, limit)
    shown = sorted({b for c in counts.values() for b in c}, key=float)
    words = f"{', '.join(shown[:-1])} and {shown[-1]}" if len(shown) > 1 else "".join(shown)
    return {"tptpRaceFirstBands": words}


def _short_numbers(inputs: Inputs, limit: float) -> dict[str, str]:
    provers, models = members(inputs, limit)
    ids = frozenset(f["id"] for f in inputs.formulas)
    return {
        "tptpRaceVampireShort": str(len(race([provers[0]], ids, limit).solved)),
        "tptpProversSolvedShort": str(len(race(provers, ids, limit).solved)),
        "tptpAllSolvedShort": str(len(race([*provers, *models], ids, limit).solved)),
    }


def _long_numbers(inputs: Inputs, limit: float) -> dict[str, str]:
    provers, models = members(inputs, limit)
    ids = frozenset(f["id"] for f in inputs.formulas)
    out = {
        "tptpRaceVampireLong": str(len(race([provers[0]], ids, limit).solved)),
        "tptpProversSolvedLong": str(len(race(provers, ids, limit).solved)),
    }
    for model in models:
        if model.key not in LONG_SOLVED_KEYS:
            continue
        row = race([*provers, model], ids, limit)
        prefix = f"tptpProversWith{model.key}"
        out[f"{prefix}SolvedLong"] = str(len(row.solved))
        if model.key in LONG_COST_KEYS:
            out[f"{prefix}ByModelLong"] = str(row.by_model)
            out[f"{prefix}CostLong"] = f"{row.cost:.2f}"
        if model.key == VAMPIRE_PAIR_KEY:
            pair = race([provers[0], model], ids, limit)
            out[f"tptpVampireWith{model.key}SolvedLong"] = str(len(pair.solved))
    return out


def portfolio_numbers(inputs: Inputs, limits: tuple[float, float]) -> dict[str, str]:
    short, long = limits
    return {**_short_numbers(inputs, short), **_long_numbers(inputs, long)}
