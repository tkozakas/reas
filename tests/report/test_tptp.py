import json
from typing import TYPE_CHECKING, Any, cast

import pytest

from reas.fol.lean import PROOF_PLACEHOLDER
from reas.jsonl import write_jsonl
from reas.report import report
from reas.report.tptp import model_numbers, prover_numbers, soundness_numbers
from reas.report.tptp_data import (
    Inputs,
    hybrid_system,
    overlap,
    prover_system,
    share_by_attempt,
)
from reas.report.tptp_tables import overlap_table

if TYPE_CHECKING:
    from pathlib import Path

    from reas.config import Settings
    from reas.records import AtpRow, AttemptRow, FormulaRow
    from reas.report.runs import AttemptsById

STATS = {
    "candidates": 9,
    "candidates_per_band": {"0.1": 4, "0.5": 5},
    "selected_per_kind": {"entailed": 2, "open": 2},
}
RUN_FILE = "gemma-4-31b_hybrid.jsonl"
LONG_LIMIT = 900.0


def _formula(fid: str, band: str, truth: str) -> dict[str, Any]:
    return {
        "id": fid,
        "band": band,
        "truth": truth,
        "domain": "SET",
        "n_premises": 3,
        "n_atoms": 7,
        "kind": "entailed",
        "premises_fol": ["P(a)", "∀x (P(x) → Q(x))"],
        "conclusion_fol": "Q(a)",
        "lean_statement": f"theorem t := by\n{PROOF_PLACEHOLDER}",
    }


def _atp(fid: str, verdict: str, *, correct: bool | None, seconds: float) -> AtpRow:
    return {
        "id": fid,
        "status": "x",
        "verdict": verdict,
        "seconds": seconds,
        "correct": correct,
        "limit": 60.0,
    }


def _attempt(
    fid: str, attempt: int, category: str, claimed: str | None, proof: str = "simp"
) -> AttemptRow:
    accepted = category == "ok"
    row: AttemptRow = {
        "id": fid,
        "attempt": attempt,
        "claimed_verdict": claimed,
        "check_category": category,
        "check_message": "" if accepted else f"error in {fid}",
        "llm_seconds": float(attempt),
        "check_seconds": 0.5 if attempt == 1 else 1.0,
        "input_tokens": 1,
        "output_tokens": 1,
        "cost_usd": 0.5,
        "served_by": None,
        "accepted": accepted,
        "reply": json.dumps({"verdict": claimed, "proof": proof}),
        "reasoning": None,
        "finish_reason": "stop",
        "feedback": "error",
    }
    return row


def _write_suite(settings: Settings) -> Settings:
    tptp = settings.for_suite("tptp")
    formulas = [
        _formula("a1", "0.1", "valid"),
        _formula("a2", "0.1", "not_valid"),
        _formula("b1", "0.5", "valid"),
        _formula("b2", "0.5", "not_valid"),
    ]
    write_jsonl(tptp.formulas_path, formulas)
    tptp.stats_path.write_text(json.dumps(STATS))
    return tptp


def _write_provers(tptp: Settings) -> None:
    write_jsonl(
        tptp.atp_dir / "vampire.jsonl",
        [
            _atp("a1", "valid", correct=True, seconds=0.1),
            _atp("a2", "none", correct=None, seconds=60.0),
            _atp("b1", "not_valid", correct=False, seconds=1.0),
            _atp("b2", "not_valid", correct=True, seconds=2.0),
        ],
    )
    write_jsonl(
        tptp.atp_dir / "eprover.jsonl",
        [
            _atp("a1", "valid", correct=True, seconds=0.5),
            _atp("a2", "none", correct=None, seconds=60.0),
            _atp("b1", "none", correct=None, seconds=60.0),
            _atp("b2", "none", correct=None, seconds=60.0),
        ],
    )


def _write_hybrid(tptp: Settings) -> None:
    write_jsonl(
        tptp.runs_dir / RUN_FILE,
        [
            _attempt("a1", 1, "type", "valid", proof="rejected_proof"),
            _attempt("a1", 2, "ok", "valid", proof="exact h1"),
            _attempt("a2", 1, "json", None),
            _attempt("b1", 1, "ok", "valid", proof="exact h1\nexact h2"),
        ],
    )


def _hybrid_runs() -> AttemptsById:
    return {
        "a1": [_attempt("a1", 1, "type", "valid"), _attempt("a1", 2, "ok", "valid")],
        "a2": [_attempt("a2", 1, "json", None)],
        "b1": [_attempt("b1", 1, "ok", "valid")],
    }


def test_prover_wrong_status_is_answered_but_not_solved() -> None:
    rows = [
        _atp("a1", "valid", correct=True, seconds=0.1),
        _atp("b1", "not_valid", correct=False, seconds=1.0),
        _atp("a2", "none", correct=None, seconds=60.0),
    ]
    system = prover_system("Vampire", rows)
    assert system.answered == {"a1", "b1"}
    assert set(system.solved) == {"a1"}


def test_hybrid_solved_needs_an_accepted_attempt_and_sums_wall_time() -> None:
    system = hybrid_system("Gemma", "Gemma hybrid", _hybrid_runs())
    assert set(system.solved) == {"a1", "b1"}
    assert system.solved["a1"] == pytest.approx(1 + 0.5 + 2 + 1.0)
    assert system.solved["b1"] == pytest.approx(1.5)


def test_cumulative_attempts_curve() -> None:
    system = hybrid_system("Gemma", "Gemma hybrid", _hybrid_runs())
    curve = [share_by_attempt(system, k) for k in range(1, 4)]
    assert curve == pytest.approx([100 / 3, 200 / 3, 200 / 3])


def test_overlap_partitions_a_band() -> None:
    vampire = prover_system(
        "Vampire",
        [
            _atp("a1", "valid", correct=True, seconds=0.1),
            _atp("b2", "valid", correct=True, seconds=0.2),
        ],
    )
    hybrid = hybrid_system("Gemma", "Gemma hybrid", _hybrid_runs())
    assert overlap([vampire], [hybrid], {"a1", "a2"}) == (1, 0, 0, 1)
    assert overlap([vampire], [hybrid], {"b1", "b2"}) == (0, 1, 1, 0)


def _timed(fid: str, seconds: float, claimed: str = "valid") -> AttemptRow:
    return {**_attempt(fid, 1, "ok", claimed), "llm_seconds": seconds, "check_seconds": 0.0}


def _long_inputs() -> Inputs:
    formulas = [
        _formula("v1", "0.1", "valid"),
        _formula("v2", "0.1", "valid"),
        _formula("v3", "0.5", "valid"),
        _formula("v4", "0.5", "valid"),
        _formula("n1", "0.5", "not_valid"),
    ]
    ids = [f["id"] for f in formulas]
    unsolved = [_atp(fid, "none", correct=None, seconds=60.0) for fid in ids[1:]]
    vampire = prover_system("Vampire", [_atp("v1", "valid", correct=True, seconds=1.0), *unsolved])
    vampire_long = prover_system(
        "Vampire",
        [
            _atp("v1", "valid", correct=True, seconds=1.0),
            _atp("v2", "valid", correct=True, seconds=LONG_LIMIT),
            _atp("v3", "valid", correct=True, seconds=LONG_LIMIT + 1),
            _atp("v4", "none", correct=None, seconds=1000.0),
            _atp("n1", "none", correct=None, seconds=1000.0),
        ],
    )
    eprover = prover_system("E", [_atp(fid, "none", correct=None, seconds=60.0) for fid in ids])
    gemma = hybrid_system(
        "Gemma",
        "Gemma hybrid",
        {
            "v2": [_timed("v2", 10.0)],
            "v3": [_timed("v3", LONG_LIMIT)],
            "v4": [_timed("v4", LONG_LIMIT + 0.5)],
        },
    )
    return Inputs(
        formulas=cast("list[FormulaRow]", formulas),
        stats=STATS,
        provers=[vampire, eprover],
        sweep={"Vampire": {60.0: vampire, 1000.0: vampire_long}, "E": {60.0: eprover}},
        hybrids={"gemma-4-31b": gemma},
        verdicts={},
    )


def test_valid_solved_counts_answers_up_to_the_long_limit() -> None:
    inputs = _long_inputs()
    provers = prover_numbers(inputs, LONG_LIMIT)
    assert provers["tptpVampireSolved"] == "1"
    assert provers["tptpVampireValidSolved"] == "2"
    assert provers["tptpEproverValidSolved"] == "0"
    assert model_numbers(inputs, LONG_LIMIT)["tptpGemmaHybridValidSolved"] == "2"


def test_overlap_takes_both_sides_at_the_long_limit(tmp_path: Path) -> None:
    inputs = _long_inputs()
    out = model_numbers(inputs, LONG_LIMIT)
    assert (out["tptpHybridsOnly"], out["tptpNeitherSolved"]) == ("1", "2")
    path = tmp_path / "tptp_overlap.tex"
    overlap_table(path, inputs, LONG_LIMIT)
    rows = path.read_text()
    assert "0.1 & 1 & 1 & 0 & 0" in rows
    assert "0.5 & 0 & 0 & 1 & 2" in rows


def test_soundness_counts_accepted_answers_per_run_and_wrong_claims() -> None:
    truths = {"a1": "valid", "a2": "not_valid", "b1": "valid"}
    right = hybrid_system("Gemma", "Gemma hybrid", _hybrid_runs())
    wrong = hybrid_system("Kimi", "Kimi hybrid", {"a2": [_timed("a2", 1.0, claimed="valid")]})
    assert soundness_numbers([right, wrong], truths) == {
        "tptpProofAccepted": "3",
        "tptpProofAcceptedWrong": "1",
    }


def test_report_writes_overlap_and_attempts(settings: Settings) -> None:
    tptp = _write_suite(settings)
    _write_provers(tptp)
    _write_hybrid(tptp)
    report(settings)
    overlap_rows = (settings.tables_dir / "tptp_overlap.tex").read_text()
    assert "0.1 & 1 & 0 & 0 & 1" in overlap_rows
    assert "0.5 & 0 & 1 & 1 & 0" in overlap_rows
    attempts = (settings.plots_dir / "tptp_attempts.dat").read_text().splitlines()
    assert attempts[0] == "attempt Gemma"
    assert attempts[1:3] == ["1 33.333", "2 66.667"]
    assert len(attempts) == settings.max_attempts + 1


def test_report_writes_tptp_dataset_numbers(settings: Settings) -> None:
    _write_suite(settings)
    report(settings)
    numbers = settings.numbers_path.read_text()
    assert "\\newcommand{\\tptpSelected}{4}" in numbers
    assert "\\newcommand{\\tptpHardSelected}{2}" in numbers


def test_missing_inputs_are_skipped(settings: Settings, capsys: pytest.CaptureFixture[str]) -> None:
    _write_suite(settings)
    report(settings)
    out = capsys.readouterr().out
    assert (settings.tables_dir / "tptp_dataset.tex").exists()
    assert not (settings.tables_dir / "tptp_proof.tex").exists()
    assert not (settings.plots_dir / "tptp_band_solve.dat").exists()
    assert "missing inputs for tptp_band_solve.dat" in out


def test_missing_suite_is_skipped_entirely(settings: Settings) -> None:
    report(settings)
    assert settings.numbers_path.exists()
    assert not list(settings.tables_dir.glob("tptp_*"))


def test_tptp_soundness_violation_aborts(settings: Settings) -> None:
    tptp = _write_suite(settings)
    write_jsonl(tptp.runs_dir / RUN_FILE, [_attempt("a2", 1, "ok", "valid")])
    with pytest.raises(SystemExit, match="SOUNDNESS VIOLATION"):
        report(settings)


def test_limit_sweep_uses_main_file_at_the_prover_limit(settings: Settings) -> None:
    tptp = _write_suite(settings)
    _write_provers(tptp)
    write_jsonl(
        tptp.atp_dir / "sweep" / "vampire_1.jsonl",
        [_atp(fid, "none", correct=None, seconds=1.0) for fid in ("a1", "a2", "b1", "b2")],
    )
    report(settings)
    lines = (settings.plots_dir / "tptp_limit_sweep.dat").read_text().splitlines()
    assert lines[0] == "limit Vampire E"
    assert "1 0.000 nan" in lines
    assert f"{tptp.prover_limit} 50.000 25.000" in lines


def test_limit_table_shows_missing_long_run_as_unavailable(settings: Settings) -> None:
    tptp = _write_suite(settings)
    _write_hybrid(tptp)
    report(settings)
    lines = (settings.tables_dir / "tptp_proof.tex").read_text().splitlines()
    position = next(i for i, x in enumerate(lines) if "Gemma" in x)
    assert lines[position].strip().startswith("\\hline Gemma & 16000 & 2 & 2")
    assert lines[position + 1].strip().startswith("& 32000 & n/a & n/a")
    assert not (settings.plots_dir / "tptp_limit.dat").exists()


def test_limit_table_reads_the_long_run_and_counts_cut_off_attempts(settings: Settings) -> None:
    tptp = _write_suite(settings)
    _write_hybrid(tptp)
    cut = _attempt("a1", 1, "unsolved", "valid")
    cut["finish_reason"] = "length"
    write_jsonl(
        tptp.runs_dir / "gemma-4-31b_hybrid_l32.jsonl",
        [
            cut,
            _attempt("a1", 2, "ok", "valid"),
            _attempt("a2", 1, "ok", "not_valid"),
            _attempt("b1", 1, "ok", "valid"),
            _attempt("b2", 1, "ok", "not_valid"),
        ],
    )
    report(settings)
    lines = (settings.plots_dir / "tptp_limit.dat").read_text().splitlines()
    assert lines == ["model short long shortcut longcut", "Gemma 66.667 100.000 0.000 20.000"]


def test_long_run_missing_a_suite_problem_is_not_used(settings: Settings) -> None:
    tptp = _write_suite(settings)
    _write_hybrid(tptp)
    write_jsonl(
        tptp.runs_dir / "gemma-4-31b_hybrid_l32.jsonl",
        [_attempt("a1", 1, "ok", "valid"), _attempt("old", 1, "ok", "valid")],
    )
    report(settings)
    assert not (settings.plots_dir / "tptp_limit.dat").exists()
