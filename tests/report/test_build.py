import json
from typing import TYPE_CHECKING

import pytest

from reas.jsonl import write_jsonl
from reas.report import report

if TYPE_CHECKING:
    from collections.abc import Callable

    from reas.config import Settings
    from reas.records import FormulaRow

STATS = {
    "loaded": 3,
    "parsed": 2,
    "consistent": 2,
    "unsupported": 1,
    "disagree": 0,
    "available_per_kind": {"entailed": 1, "refuted": 1, "open": 0},
    "sampled": 2,
    "ok_outside_sampled_stories": 0,
    "sampled_per_kind": {"entailed": 1, "refuted": 1},
    "loaded_per_label": {"True": 1, "False": 1, "Uncertain": 1},
    "stage_by_label": {"unsupported": {"Uncertain": 1}},
}


def _write_data(settings: Settings, example_row: Callable[[str, str], FormulaRow]) -> None:
    rows = [
        {**example_row("Van(astro)", "valid"), "id": "f1", "kind": "entailed"},
        {**example_row("Van(luminaAPV)", "not_valid"), "id": "f2", "kind": "refuted"},
    ]
    write_jsonl(settings.formulas_path, rows)
    settings.stats_path.write_text(json.dumps(STATS))


def _attempt(fid: str, claimed: str, *, accepted: bool) -> dict[str, object]:
    return {
        "id": fid,
        "attempt": 1,
        "claimed_verdict": claimed,
        "check_category": "ok",
        "check_message": "",
        "llm_seconds": 1.0,
        "check_seconds": 0.5,
        "input_tokens": 1,
        "output_tokens": 1,
        "cost_usd": 0.01,
        "served_by": None,
        "accepted": accepted,
        "reply": "",
        "reasoning": None,
    }


def test_report_writes_numbers_and_listings(
    settings: Settings, example_row: Callable[[str, str], FormulaRow]
) -> None:
    _write_data(settings, example_row)
    report(settings)
    numbers = settings.numbers_path.read_text()
    assert "\\newcommand{\\nLoaded}{3}" in numbers
    assert (settings.tables_dir / "dataset.tex").exists()
    assert (settings.listings_dir / "example.lean").exists()


def test_report_removes_stale_outputs(
    settings: Settings, example_row: Callable[[str, str], FormulaRow]
) -> None:
    _write_data(settings, example_row)
    settings.tables_dir.mkdir(parents=True)
    stale = settings.tables_dir / "stale.tex"
    stale.write_text("old")
    report(settings)
    assert not stale.exists()


def test_soundness_violation_aborts(
    settings: Settings, example_row: Callable[[str, str], FormulaRow]
) -> None:
    _write_data(settings, example_row)
    write_jsonl(
        settings.runs_dir / "gemma-4-31b_hybrid.jsonl", [_attempt("f2", "valid", accepted=True)]
    )
    with pytest.raises(SystemExit, match="SOUNDNESS VIOLATION"):
        report(settings)
