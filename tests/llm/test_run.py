import json
from dataclasses import replace
from typing import TYPE_CHECKING, Any

import pytest

from reas.jsonl import read_jsonl, write_jsonl
from reas.llm import MODELS, Reply, require_key
from reas.llm.prompts import user_message
from reas.llm.run import continue_hybrid, run_file_name, run_llm

if TYPE_CHECKING:
    from collections.abc import Callable

    from reas.config import Settings
    from reas.records import FormulaRow

COUNTERMODEL: dict[str, Any] = {
    "domain": ["a", "b"],
    "constants": {"k_luminaAPV": "a", "k_astro": "b"},
    "predicates": {"Chevrolet": [["a"], ["b"]], "Van": [["b"]], "Car": [["a"]]},
}
REPLY = json.dumps({"verdict": "valid", "reason": "by h2"})


def _two_rows(
    settings: Settings, example_row: Callable[[str, str], FormulaRow]
) -> list[FormulaRow]:
    rows: list[FormulaRow] = [{**example_row("Van(astro)", "valid"), "id": f"f{i}"} for i in (1, 2)]
    write_jsonl(settings.formulas_path, rows)
    return rows


def test_resume_skips_done_ids(
    settings: Settings, example_row: Callable[[str, str], FormulaRow]
) -> None:
    _two_rows(settings, example_row)
    out = settings.runs_dir / "gemma-4-31b_verdict.jsonl"
    write_jsonl(out, [{"id": "f1", "attempt": 1}])
    users: list[str] = []

    def fake(_model: Any, _system: str, user: str) -> Reply:
        users.append(user)
        return Reply(REPLY, 1, 1, 0.1)

    run_llm(settings, "gemma-4-31b", "verdict", None, generate=fake)
    assert len(users) == 1
    assert [row["id"] for row in read_jsonl(out)] == ["f1", "f2"]


@pytest.mark.parametrize(
    ("feedback", "name"),
    [("error", "gemma-4-31b_verdict.jsonl"), ("none", "gemma-4-31b_verdict_none.jsonl")],
)
def test_run_file_name_follows_feedback(feedback: str, name: str) -> None:
    assert run_file_name("gemma-4-31b", "verdict", feedback) == name


def test_resume_uses_the_feedback_file(
    settings: Settings, example_row: Callable[[str, str], FormulaRow]
) -> None:
    cfg = replace(settings, feedback="hint")
    _two_rows(cfg, example_row)
    default = cfg.runs_dir / "gemma-4-31b_verdict.jsonl"
    out = cfg.runs_dir / "gemma-4-31b_verdict_hint.jsonl"
    write_jsonl(default, [{"id": "f1", "attempt": 1}, {"id": "f2", "attempt": 1}])
    write_jsonl(out, [{"id": "f1", "attempt": 1}])
    users: list[str] = []

    def fake(_model: Any, _system: str, user: str) -> Reply:
        users.append(user)
        return Reply(REPLY, 1, 1, 0.1, finish_reason="stop")

    run_llm(cfg, "gemma-4-31b", "verdict", None, generate=fake)
    assert len(users) == 1
    rows = read_jsonl(out)
    assert [row["id"] for row in rows] == ["f1", "f2"]
    assert rows[1]["feedback"] == "hint"
    assert rows[1]["finish_reason"] == "stop"


def test_non_transport_error_aborts(
    settings: Settings, example_row: Callable[[str, str], FormulaRow]
) -> None:
    _two_rows(settings, example_row)

    def fake(_model: Any, _system: str, _user: str) -> Reply:
        raise ValueError("boom")

    with pytest.raises(ValueError, match="boom"):
        run_llm(settings, "gemma-4-31b", "verdict", None, generate=fake)
    assert not (settings.runs_dir / "gemma-4-31b_verdict.jsonl").exists()


def test_model_names_are_resolved(settings: Settings) -> None:
    with pytest.raises(SystemExit, match="Unknown model"):
        run_llm(settings, "nope", "verdict", None)
    assert "gemma-4-31b" in MODELS


def test_missing_key_names_the_variable(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr("reas.llm.client.load_dotenv", lambda *_a, **_k: None)
    with pytest.raises(SystemExit) as exc:
        require_key(settings)
    assert "OPENROUTER_API_KEY" in str(exc.value)


def _error_attempt(fid: str, *, accepted: bool) -> dict[str, Any]:
    return {
        "id": fid,
        "attempt": 1,
        "claimed_verdict": "not_valid" if accepted else None,
        "check_category": "none" if accepted else "whitelist",
        "check_message": "" if accepted else "forbidden tactic simp",
        "llm_seconds": 1.0,
        "check_seconds": 0.0,
        "input_tokens": 1,
        "output_tokens": 1,
        "cost_usd": 0.5,
        "served_by": None,
        "finish_reason": "stop",
        "feedback": "error",
        "accepted": accepted,
        "reply": "first reply",
        "reasoning": None,
    }


def _ablation_setup(
    settings: Settings, example_row: Callable[[str, str], FormulaRow]
) -> list[FormulaRow]:
    rows: list[FormulaRow] = [
        {**example_row("Van(luminaAPV)", "not_valid"), "id": f"f{i}"} for i in (1, 2)
    ]
    write_jsonl(settings.formulas_path, rows)
    return rows


def test_continue_resumes_only_runs_that_stopped_early_without_an_accepted_answer(
    settings: Settings,
    example_row: Callable[[str, str], FormulaRow],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("reas.llm.run.lean_version", lambda: "lean test")
    rows: list[FormulaRow] = [
        {**example_row("Van(luminaAPV)", "not_valid"), "id": f"f{i}"} for i in (1, 2, 3)
    ]
    write_jsonl(settings.formulas_path, rows)
    full = [
        _error_attempt("f3", accepted=False),
        {**_error_attempt("f3", accepted=False), "attempt": 2},
    ]
    stored = [_error_attempt("f1", accepted=True), _error_attempt("f2", accepted=False), *full]
    path = settings.runs_dir / "gemma-4-31b_hybrid.jsonl"
    write_jsonl(path, stored)
    seen: list[str] = []

    def fake(_model: Any, _system: str, user: str) -> Reply:
        seen.append(user)
        return Reply("not json", 1, 1, 0.1)

    continue_hybrid(replace(settings, max_attempts=2), "gemma-4-31b", generate=fake)
    assert len(seen) == 1
    assert "forbidden tactic simp" in seen[0]
    out = read_jsonl(path)
    assert out[: len(stored)] == stored
    assert [(r["id"], r["attempt"]) for r in out[len(stored) :]] == [("f2", 2)]


@pytest.mark.needs_lean
def test_ablation_reuses_attempt_one_from_the_error_run(
    settings: Settings,
    example_row: Callable[[str, str], FormulaRow],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("reas.llm.run.lean_version", lambda: "lean test")
    rows = _ablation_setup(settings, example_row)
    write_jsonl(
        settings.runs_dir / "gemma-4-31b_hybrid.jsonl",
        [_error_attempt("f1", accepted=True), _error_attempt("f2", accepted=False)],
    )
    seen: list[str] = []

    def fake(_model: Any, _system: str, user: str) -> Reply:
        seen.append(user)
        return Reply(json.dumps({"verdict": "not_valid", "countermodel": COUNTERMODEL}), 1, 1, 0.1)

    cfg = replace(settings, feedback="none")
    run_llm(cfg, "gemma-4-31b", "hybrid", None, generate=fake)
    expected = (
        f"{user_message(rows[1])}\n\nYour previous reply:\nfirst reply\n\n"
        "The checker rejected it.\n\nGive a corrected answer."
    )
    assert seen == [expected]
    out = read_jsonl(settings.runs_dir / "gemma-4-31b_hybrid_none.jsonl")
    assert [(r["id"], r["attempt"], r["feedback"], r.get("reused")) for r in out] == [
        ("f1", 1, "none", True),
        ("f2", 1, "none", True),
        ("f2", 2, "none", None),
    ]
    assert [r["accepted"] for r in out] == [True, False, True]


def test_ablation_without_error_run_makes_no_calls(
    settings: Settings,
    example_row: Callable[[str, str], FormulaRow],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("reas.llm.run.lean_version", lambda: "lean test")
    _ablation_setup(settings, example_row)
    seen: list[str] = []

    def fake(_model: Any, _system: str, user: str) -> Reply:
        seen.append(user)
        return Reply(REPLY, 1, 1, 0.1)

    cfg = replace(settings, feedback="hint")
    run_llm(cfg, "gemma-4-31b", "hybrid", None, generate=fake)
    assert seen == []
    assert "skipped 2 formulas without attempt 1 in the error run" in capsys.readouterr().out
    assert not (settings.runs_dir / "gemma-4-31b_hybrid_hint.jsonl").exists()
