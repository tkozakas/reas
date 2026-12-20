import math
import statistics
from collections import Counter
from typing import TYPE_CHECKING

from reas.llm.client import MODELS
from reas.report.runs import CATEGORIES
from reas.report.tptp_data import (
    NAN,
    bands,
    hybrids_at,
    ids_in_band,
    percent,
    provers_at,
    share,
    share_by_attempt,
)

if TYPE_CHECKING:
    from pathlib import Path

    from reas.report.tptp_data import Inputs, System
    from reas.report.tptp_limit import Limits

REJECTION_CATEGORIES = (*CATEGORIES, "countermodel_shape")
FIGURE_DIGITS = 3


def _cell(value: float | str) -> str:
    if isinstance(value, str):
        return value
    return "nan" if math.isnan(value) else f"{value:.{FIGURE_DIGITS}f}"


def write_dat(path: Path, header: list[str], rows: list[list[float | str]]) -> None:
    lines = [" ".join(header), *(" ".join(_cell(c) for c in row) for row in rows)]
    path.write_text("\n".join(lines) + "\n")


def band_solve(path: Path, inputs: Inputs, limit: float) -> None:
    systems = _matrix_systems(inputs, limit)
    rows: list[list[float | str]] = []
    for band in bands(inputs.formulas):
        ids = ids_in_band(inputs.formulas, band)
        rows.append([band, *(sum(1 for fid in ids if fid in s.solved) for s in systems)])
    write_dat(path, ["band", *(s.name for s in systems)], rows)


def band_time(path: Path, inputs: Inputs, limit: float) -> None:
    systems = _matrix_systems(inputs, limit)
    rows: list[list[float | str]] = []
    for band in bands(inputs.formulas):
        ids = ids_in_band(inputs.formulas, band)
        times = [[t for fid, t in s.solved.items() if fid in ids] for s in systems]
        rows.append([band, *(statistics.median(t) if t else NAN for t in times)])
    write_dat(path, ["band", *(s.name for s in systems)], rows)


def _matrix_systems(inputs: Inputs, limit: float) -> list[System]:
    return [*provers_at(inputs, limit), *hybrids_at(inputs, limit).values()]


def _matrix_label(system: System) -> str:
    labels = {m.plot_key: m.label for m in MODELS.values()}
    return labels.get(system.name, system.name)


# Cells at or above this share are dark in the figure, so their number is printed in white.
DARK_CELL = 55.0


def band_matrix(path: Path, inputs: Inputs, limit: float) -> None:
    rows: list[list[float | str]] = []
    for y, system in enumerate(_matrix_systems(inputs, limit)):
        for x, band in enumerate(bands(inputs.formulas)):
            ids = ids_in_band(inputs.formulas, band)
            value = share(system, ids)
            solved = sum(1 for fid in ids if fid in system.solved)
            label = "{}" if math.isnan(value) else str(solved)
            dark = "1" if value >= DARK_CELL else "0"
            rows.append([str(x), str(y), value, label, dark])
    write_dat(path, ["x", "y", "value", "label", "dark"], rows)


def band_matrix_numbers(inputs: Inputs) -> dict[str, str]:
    band_list = bands(inputs.formulas)
    systems = [*inputs.provers, *inputs.hybrids.values()]
    return {
        "bandMatrixBands": ",".join(band_list),
        "bandMatrixLastX": str(len(band_list) - 1),
        "bandMatrixCols": str(len(band_list)),
        "tptpBandMatrixRows": ",".join(_matrix_label(s) for s in systems),
        "tptpBandMatrixLastY": str(len(systems) - 1),
    }


MODEL_LIMITS = (100.0, 300.0, 1000.0)


def _within(system: System, limit: float) -> float:
    return percent(sum(1 for s in system.solved.values() if s <= limit), len(system.ids))


def limit_sweep(path: Path, inputs: Inputs, limits: tuple[float, ...]) -> None:
    models = list(inputs.hybrids.values())
    rows: list[list[float | str]] = []
    for limit in sorted({*limits, *(MODEL_LIMITS if models else ())}):
        row: list[float | str] = [f"{limit:g}"]
        for prover in inputs.provers:
            system = inputs.sweep.get(prover.name, {}).get(limit)
            row.append(share(system) if system else NAN)
        row.extend(_within(model, limit) for model in models)
        if not all(isinstance(c, float) and math.isnan(c) for c in row[1:]):
            rows.append(row)
    keys = [MODELS[a].plot_key for a in inputs.hybrids]
    write_dat(path, ["limit", *(p.name for p in inputs.provers), *keys], rows)


def attempts_plot(path: Path, inputs: Inputs, attempts: int) -> None:
    columns = {MODELS[a].plot_key: s for a, s in inputs.hybrids.items()}
    rows: list[list[float | str]] = [
        [str(k), *(share_by_attempt(s, k) for s in columns.values())]
        for k in range(1, attempts + 1)
    ]
    write_dat(path, ["attempt", *columns], rows)


def rejection_counts(systems: dict[str, System]) -> dict[str, Counter[str]]:
    return {
        system.name: Counter(
            line["check_category"]
            for lines in system.attempts.values()
            for line in lines
            if not line["accepted"]
        )
        for system in systems.values()
    }


def rejections_plot(path: Path, systems: dict[str, System]) -> None:
    counts = rejection_counts(systems)
    rows: list[list[float | str]] = [
        [category, *(float(c[category]) for c in counts.values())]
        for category in REJECTION_CATEGORIES
    ]
    write_dat(path, ["category", *counts], rows)


def rejection_max(*runs: dict[str, System]) -> str:
    peak = max(
        (n for systems in runs for c in rejection_counts(systems).values() for n in c.values()),
        default=0,
    )
    return str(peak)


def limit_plot(path: Path, limits: Limits) -> None:
    rows: list[list[float | str]] = [
        [MODELS[alias].plot_key, short.solved, long.solved, short.cut, long.cut]
        for alias, (short, long) in limits.rows.items()
    ]
    write_dat(path, ["model", "short", "long", "shortcut", "longcut"], rows)
