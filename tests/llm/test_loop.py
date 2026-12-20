import json
from dataclasses import replace
from typing import TYPE_CHECKING, Any

import pytest

from reas.llm import MODELS, Reply
from reas.llm.client import ContextLengthError
from reas.llm.loop import Generate, parse_reply, solve_hybrid, solve_verdict
from reas.records import UNKNOWN_TRUTH

if TYPE_CHECKING:
    from collections.abc import Callable

    from reas.config import Settings
    from reas.records import AttemptRow, FormulaRow

MODEL = MODELS["gemma-4-31b"]
COUNTERMODEL: dict[str, Any] = {
    "domain": ["a", "b"],
    "constants": {"k_luminaAPV": "a", "k_astro": "b"},
    "predicates": {"Chevrolet": [["a"], ["b"]], "Van": [["b"]], "Car": [["a"]]},
}


def scripted(replies: list[str]) -> tuple[Generate, list[str]]:
    seen: list[str] = []

    def fake(_model: Any, _system: str, user: str) -> Reply:
        seen.append(user)
        return Reply(replies[len(seen) - 1], 10, 20, 0.1)

    return fake, seen


@pytest.mark.needs_lean
def test_countermodel_accepted_on_first_attempt(
    settings: Settings, example_row: Callable[[str, str], FormulaRow]
) -> None:
    reply = json.dumps({"verdict": "not_valid", "countermodel": COUNTERMODEL})
    generate, _ = scripted([reply])
    lines = solve_hybrid(generate, MODEL, example_row("Van(luminaAPV)", "not_valid"), settings)
    assert len(lines) == 1
    assert lines[0]["accepted"]
    assert "soundness_violation" not in lines[0]


@pytest.mark.needs_lean
def test_accepted_answer_to_an_unsettled_problem_is_no_violation(
    settings: Settings, example_row: Callable[[str, str], FormulaRow]
) -> None:
    reply = json.dumps({"verdict": "not_valid", "countermodel": COUNTERMODEL})
    generate, _ = scripted([reply])
    row: FormulaRow = {**example_row("Van(luminaAPV)", "not_valid"), "truth": UNKNOWN_TRUTH}
    lines = solve_hybrid(generate, MODEL, row, settings)
    assert lines[0]["accepted"]
    assert "soundness_violation" not in lines[0]


def test_rejection_message_is_fed_back_and_attempts_are_capped(
    settings: Settings, example_row: Callable[[str, str], FormulaRow]
) -> None:
    generate, seen = scripted(
        [
            "not json",
            '{"verdict": "valid", "proof": "  simp"}',
            '{"verdict": "valid"}',
        ]
    )
    cfg = replace(settings, max_attempts=3)
    lines = solve_hybrid(generate, MODEL, example_row("Van(luminaAPV)", "not_valid"), cfg)
    assert [line["check_category"] for line in lines] == ["json", "whitelist", "json"]
    assert len(lines) == cfg.max_attempts
    assert not any(line["accepted"] for line in lines)
    assert "Reply was not a single JSON object" in seen[1]
    assert "not json" in seen[1]
    assert seen[2].endswith("Give a corrected answer.")


def test_context_limit_ends_the_attempts_and_keeps_earlier_ones(
    settings: Settings, example_row: Callable[[str, str], FormulaRow]
) -> None:
    calls: list[str] = []

    def fake(_model: Any, _system: str, user: str) -> Reply:
        calls.append(user)
        if len(calls) == 2:
            raise ContextLengthError("maximum context length")
        return Reply("not json", 1, 1, 0.1)

    lines = solve_hybrid(fake, MODEL, example_row("Van(luminaAPV)", "not_valid"), settings)
    assert [line["attempt"] for line in lines] == [1]
    assert len(calls) == 2


@pytest.mark.needs_lean
def test_lean_proof_accepted_after_retry(
    settings: Settings, example_row: Callable[[str, str], FormulaRow]
) -> None:
    generate, _ = scripted(
        [
            '{"verdict": "valid", "proof": "  exact h1"}',
            '{"verdict": "valid", "proof": "  exact h2.right"}',
        ]
    )
    lines = solve_hybrid(generate, MODEL, example_row("Van(astro)", "valid"), settings)
    assert [line["accepted"] for line in lines] == [False, True]
    assert lines[0]["check_category"] == "type"


def test_verdict_mode_records_claim(example_row: Callable[[str, str], FormulaRow]) -> None:
    generate, _ = scripted(['{"verdict": "valid", "reason": "by h2"}'])
    (line,) = solve_verdict(generate, MODEL, example_row("Van(astro)", "valid"))
    assert line["claimed_verdict"] == "valid"
    assert line["accepted"] is None
    assert line["check_category"] == "none"


def test_parse_reply_strips_fences() -> None:
    obj, error = parse_reply('```json\n{"verdict": "valid"}\n```')
    assert obj == {"verdict": "valid"}
    assert error is None


def test_parse_reply_rejects_unknown_verdict() -> None:
    obj, error = parse_reply('{"verdict": "maybe"}')
    assert obj is None
    assert error is not None


def _rejected_prompts(
    settings: Settings, row: FormulaRow, feedback: str
) -> tuple[list[str], list[AttemptRow]]:
    generate, seen = scripted(["not json", '{"verdict": "maybe"}'])
    cfg = replace(settings, feedback=feedback, max_attempts=2)
    return seen, solve_hybrid(generate, MODEL, row, cfg)


def test_error_feedback_includes_checker_message(
    settings: Settings, example_row: Callable[[str, str], FormulaRow]
) -> None:
    seen, lines = _rejected_prompts(settings, example_row("Van(astro)", "valid"), "error")
    assert "The checker rejected it:\nReply was not a single JSON object" in seen[1]
    assert "prover" not in seen[1]
    assert lines[0]["feedback"] == "error"


def test_none_feedback_withholds_checker_message(
    settings: Settings, example_row: Callable[[str, str], FormulaRow]
) -> None:
    seen, lines = _rejected_prompts(settings, example_row("Van(astro)", "valid"), "none")
    assert "not a single JSON object" not in seen[1]
    assert "not json" in seen[1]
    assert "The checker rejected it.\n\nGive a corrected answer." in seen[1]
    assert lines[0]["feedback"] == "none"
    assert lines[0]["check_message"]


def test_hint_feedback_lists_hypotheses(
    settings: Settings, example_row: Callable[[str, str], FormulaRow]
) -> None:
    row: FormulaRow = {**example_row("Van(astro)", "valid"), "hint": ["h3", "h7"]}
    seen, _ = _rejected_prompts(settings, row, "hint")
    assert "Reply was not a single JSON object" in seen[1]
    assert "An automated prover's proof used these hypotheses: h3, h7." in seen[1]


def test_hint_feedback_without_proof(
    settings: Settings, example_row: Callable[[str, str], FormulaRow]
) -> None:
    row: FormulaRow = {**example_row("Van(astro)", "valid"), "hint": []}
    seen, _ = _rejected_prompts(settings, row, "hint")
    assert "No prover proof is available." in seen[1]
    assert "hypotheses" not in seen[1]


def test_finish_reason_is_recorded(
    settings: Settings, example_row: Callable[[str, str], FormulaRow]
) -> None:
    def fake(_model: Any, _system: str, _user: str) -> Reply:
        return Reply("not json", 1, 1, 0.1, finish_reason="length")

    cfg = replace(settings, max_attempts=1)
    (line,) = solve_hybrid(fake, MODEL, example_row("Van(astro)", "valid"), cfg)
    assert line["finish_reason"] == "length"


def test_truncated_reply_is_its_own_category_and_retry_omits_it(
    settings: Settings, example_row: Callable[[str, str], FormulaRow]
) -> None:
    calls: list[str] = []

    def fake(_model: Any, _system: str, user: str) -> Reply:
        calls.append(user)
        if len(calls) == 1:
            return Reply('{"verdict": "valid", "proof": "intro', 1, 1, 0.1, finish_reason="length")
        return Reply("not json", 1, 1, 0.1, finish_reason="stop")

    cfg = replace(settings, max_attempts=2, feedback="none")
    lines = solve_hybrid(fake, MODEL, example_row("Van(astro)", "valid"), cfg)
    assert [line["check_category"] for line in lines] == ["truncated", "json"]
    assert lines[0]["check_message"] == "Reply was cut off at the output token limit"
    assert calls[1].endswith(
        "Your previous reply was cut off at the output token limit. Answer more briefly."
    )
    assert "Your previous reply:" not in calls[1]
    assert "verdict" not in calls[1].split("\n\n", 1)[1]
