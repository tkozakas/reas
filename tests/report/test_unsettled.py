import json
from typing import TYPE_CHECKING

from reas.config import UNSETTLED_SUITE
from reas.jsonl import write_jsonl
from reas.records import UNKNOWN_TRUTH
from reas.report.finetune import TUNED
from reas.report.runs import CATEGORIES
from reas.report.unsettled import unsettled_numbers

if TYPE_CHECKING:
    from pathlib import Path

    from reas.config import Settings

CARBON = "gemini-4-carbon"
BASE_UNSETTLED = "deepseek-v4.1-flash-flex"
BASE_FOLIO = "deepseek-v4.1-flash"


def _attempt(fid: str, attempt: int, *, accepted: bool, seconds: float) -> dict[str, object]:
    return {
        "id": fid,
        "attempt": attempt,
        "accepted": accepted,
        "finish_reason": "stop" if accepted else "length",
        "llm_seconds": seconds,
        "check_seconds": 0.0,
        "cost_usd": None,
        "output_tokens": 100,
        "reply": json.dumps({"verdict": "valid", "proof": "exact h"}) if accepted else "",
    }


def _formula(fid: str) -> dict[str, object]:
    return {"id": fid, "truth": UNKNOWN_TRUTH}


def test_missing_sources_give_no_macros(settings: Settings) -> None:
    assert unsettled_numbers(settings) == {}


def test_unscored_answers_count_as_solved(settings: Settings) -> None:
    suite = settings.for_suite(UNSETTLED_SUITE)
    suite.runs_dir.mkdir(parents=True)
    settings.tables_dir.mkdir(parents=True)
    write_jsonl(suite.formulas_path, [_formula(fid) for fid in ("a", "b", "c")])
    stats = {
        "library_per_status": {"Unknown": 9, "Open": 2},
        "selected_per_status": {"Open": 1},
        "domains": {"GEO": 2, "SET": 1},
    }
    suite.stats_path.write_text(json.dumps(stats))
    write_jsonl(
        suite.runs_dir / f"{CARBON}_hybrid.jsonl",
        [
            _attempt("a", 1, accepted=False, seconds=50.0),
            _attempt("a", 2, accepted=True, seconds=50.0),
            _attempt("b", 1, accepted=False, seconds=10.0),
        ],
    )
    write_jsonl(
        suite.runs_dir / f"{CARBON}_hybrid_l32.jsonl",
        [
            _attempt("a", 1, accepted=True, seconds=20.0),
            _attempt("b", 1, accepted=False, seconds=10.0),
            _attempt("c", 1, accepted=True, seconds=800.0),
        ],
    )
    write_jsonl(
        suite.runs_dir / f"{BASE_UNSETTLED}_hybrid.jsonl",
        [
            _attempt("a", 1, accepted=True, seconds=30.0),
            _attempt("b", 1, accepted=True, seconds=950.0),
        ],
    )

    out = unsettled_numbers(settings)

    assert out == {
        "unsettledLibrary": "11",
        "unsettledSelected": "3",
        "unsettledGeometry": "2",
        "unsettledCarbonLongSolved": "2",
        "unsettledCarbonLongAttempts": "3",
        "unsettledCarbonLongCutAttempts": "1",
    }
    assert not (settings.plots_dir / "unsettled_rejections.dat").exists()
    assert not (settings.plots_dir / "unsettled_rejections_long.dat").exists()
    table = (settings.tables_dir / "unsettled.tex").read_text()
    assert "  Model & Limit & Solved \\\\\n  \\hline\n  Carbon & 16000 & 1 \\\\\n" in table
    assert "   & 32000 & 2 \\\\\n  \\hline DeepSeek Flash & 16000 & 2 \\\\\n  \\hline\n" in table


def _answer(fid: str, attempt: int, tokens: int) -> dict[str, object]:
    return {**_attempt(fid, attempt, accepted=True, seconds=40.4), "output_tokens": tokens}


def _paid(line: dict[str, object], cost: float) -> dict[str, object]:
    return {**line, "cost_usd": cost}


def test_accepted_answers_fill_the_solved_table(settings: Settings) -> None:
    suite = settings.for_suite(UNSETTLED_SUITE)
    suite.runs_dir.mkdir(parents=True)
    settings.tables_dir.mkdir(parents=True)
    write_jsonl(suite.formulas_path, [_formula(fid) for fid in ("a+1", "b+1", "c+1")])
    stats = {"library_per_status": {"Unknown": 3}, "domains": {"GEO": 3}}
    suite.stats_path.write_text(json.dumps(stats))
    write_jsonl(suite.runs_dir / f"{TUNED}_hybrid.jsonl", [_answer("c+1", 1, 300)])
    write_jsonl(
        suite.runs_dir / f"{CARBON}_hybrid_l32.jsonl",
        [
            _paid(_answer("b+1", 1, 700), 0.25),
            _paid(_attempt("a+1", 1, accepted=False, seconds=10.0), 0.25),
            _paid(_answer("a+1", 2, 900), 0.5),
            _paid(_attempt("a+1", 3, accepted=False, seconds=10.0), 1.0),
            _paid(_attempt("c+1", 1, accepted=False, seconds=10.0), 1.0),
        ],
    )

    unsettled_numbers(settings)

    table = (settings.tables_dir / "unsettled_solved.tex").read_text()
    header = "Problem & Model & Limit & Attempt & Seconds & Output tokens & Cost"
    assert f"  {header} \\\\\n" in table
    assert (
        "  \\hline\n"
        "  a+1 & Carbon & 32000 & 2 & 50 & 900 & 0.75 \\\\\n"
        "  b+1 & Carbon & 32000 & 1 & 40 & 700 & 0.25 \\\\\n"
        "  c+1 & Tuned model & 16000 & 1 & 40 & 300 &  \\\\\n"
        "  \\hline\n"
    ) in table


def _checked(fid: str, attempt: int, category: str) -> dict[str, object]:
    accepted = category == "ok"
    line = _attempt(fid, attempt, accepted=accepted, seconds=10.0)
    reason = "length" if category == "truncated" else "stop"
    return {**line, "check_category": category, "finish_reason": reason}


def _rejections(path: Path) -> dict[str, list[str]]:
    rows = [line.split() for line in path.read_text().splitlines()]
    return {row[0]: row[1:] for row in rows}


def test_rejected_attempts_are_plotted_per_reason_and_limit(settings: Settings) -> None:
    suite = settings.for_suite(UNSETTLED_SUITE)
    suite.runs_dir.mkdir(parents=True)
    settings.tables_dir.mkdir(parents=True)
    settings.plots_dir.mkdir(parents=True)
    write_jsonl(suite.formulas_path, [_formula(fid) for fid in ("a", "b")])
    stats = {"library_per_status": {"Unknown": 2}, "domains": {"SET": 2}}
    suite.stats_path.write_text(json.dumps(stats))
    runs = {
        f"{CARBON}_hybrid": [
            _checked("a", 1, "truncated"),
            _checked("a", 2, "whitelist"),
            _checked("a", 3, "ok"),
        ],
        f"{BASE_UNSETTLED}_hybrid": [_checked("a", 1, "truncated"), _checked("b", 1, "truncated")],
        f"{TUNED}_hybrid": [_checked("a", 1, "syntax")],
        f"{CARBON}_hybrid_l32": [_checked("a", 1, "ok")],
        f"{BASE_UNSETTLED}_hybrid_l32": [
            *(_checked("a", k, "not_falsified") for k in (1, 2, 3)),
            _checked("b", 1, "json"),
        ],
        f"{TUNED}_hybrid_l32": [_checked("a", 1, "truncated")],
    }
    for name, lines in runs.items():
        write_jsonl(suite.runs_dir / f"{name}.jsonl", lines)

    out = unsettled_numbers(settings)

    assert out["unsettledRejectionsMax"] == "3"
    assert out["unsettledGeometry"] == "0"
    short = _rejections(settings.plots_dir / "unsettled_rejections.dat")
    assert short["category"] == ["Carbon", "Base", "Tuned"]
    assert short["truncated"] == ["1.000", "2.000", "0.000"]
    assert short["whitelist"] == ["1.000", "0.000", "0.000"]
    assert short["syntax"] == ["0.000", "0.000", "1.000"]
    assert sum(float(n) for row in list(short.values())[1:] for n in row) == 5
    long = _rejections(settings.plots_dir / "unsettled_rejections_long.dat")
    assert long["category"] == ["Carbon", "Base", "Tuned"]
    assert long["not_falsified"] == ["0.000", "3.000", "0.000"]
    assert long["json"] == ["0.000", "1.000", "0.000"]
    assert long["truncated"] == ["0.000", "0.000", "1.000"]
    assert list(long)[1:] == [*CATEGORIES, "countermodel_shape"]


def test_folio_unknown_label_counts_accepted_proofs(settings: Settings) -> None:
    folio = settings.for_suite("folio")
    folio.runs_dir.mkdir(parents=True)
    write_jsonl(
        folio.formulas_path,
        [
            {"id": "u1", "kind": "open", "truth": "not_valid"},
            {"id": "u2", "kind": "open", "truth": "not_valid"},
            {"id": "t1", "kind": "entailed", "truth": "valid"},
        ],
    )
    write_jsonl(
        folio.runs_dir / f"{CARBON}_hybrid.jsonl",
        [
            _attempt("u1", 1, accepted=False, seconds=1.0),
            _attempt("u1", 2, accepted=True, seconds=1.0),
            _attempt("u2", 1, accepted=False, seconds=1.0),
            _attempt("t1", 1, accepted=True, seconds=1.0),
        ],
    )
    write_jsonl(
        folio.runs_dir / f"{BASE_UNSETTLED}_hybrid.jsonl",
        [_attempt("u2", 1, accepted=False, seconds=1.0)],
    )
    write_jsonl(
        folio.runs_dir / f"{BASE_FOLIO}_hybrid.jsonl",
        [_attempt("u2", 1, accepted=True, seconds=1.0)],
    )
    write_jsonl(
        folio.runs_dir / f"{TUNED}_hybrid.jsonl",
        [_attempt("u1", 1, accepted=True, seconds=1.0)],
    )

    out = unsettled_numbers(settings)

    assert out["folioUnknown"] == "2"
    assert out["folioUnknownCarbonProved"] == "1"
    assert out["folioUnknownBaseProved"] == "0"
    assert "folioUnknownTunedProved" not in out
