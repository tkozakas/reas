import json
from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING, Any

from reas.checking.countermodel import check_countermodel
from reas.checking.lean import check_proof
from reas.checking.result import CheckResult
from reas.checking.whitelist import strip_fences
from reas.fol import parse
from reas.llm.client import ContextLengthError, Model, Reply
from reas.llm.prompts import SYSTEM_HYBRID, SYSTEM_VERDICT, user_message
from reas.records import UNKNOWN_TRUTH

if TYPE_CHECKING:
    from reas.config import Settings
    from reas.records import AttemptRow, FormulaRow

type Generate = Callable[[Model, str, str], Reply]


def parse_reply(text: str) -> tuple[dict[str, Any] | None, str | None]:
    try:
        obj = json.loads(strip_fences(text).strip())
    except json.JSONDecodeError:
        return None, "Reply was not a single JSON object"
    if not isinstance(obj, dict) or obj.get("verdict") not in ("valid", "not_valid"):
        return None, 'Reply must be a JSON object with "verdict" set to "valid" or "not_valid"'
    return obj, None


def check_answer(
    row: FormulaRow, obj: dict[str, Any], attempt: int, settings: Settings
) -> CheckResult:
    if obj["verdict"] == "valid":
        proof = obj.get("proof")
        if not isinstance(proof, str):
            return CheckResult(
                ok=False,
                category="json",
                message='A "valid" verdict needs a "proof" string',
                seconds=0.0,
            )
        return check_proof(row["id"], row["lean_statement"], proof, settings, attempt)
    premises = [parse(p, extended=True) for p in row["premises_fol"]]
    conclusion = parse(row["conclusion_fol"], extended=True)
    return check_countermodel(
        obj.get("countermodel"), premises, conclusion, f"{row['id']}_{attempt}", settings
    )


TRUNCATED_MESSAGE = "Reply was cut off at the output token limit"
TRUNCATED_RETRY = "Your previous reply was cut off at the output token limit. Answer more briefly."


def retry_message(base: str, previous: AttemptRow, row: FormulaRow, feedback: str) -> str:
    if previous["check_category"] == "truncated":
        return f"{base}\n\n{TRUNCATED_RETRY}"
    head = f"{base}\n\nYour previous reply:\n{previous['reply']}\n\n"
    tail = "Give a corrected answer."
    if feedback == "none":
        return f"{head}The checker rejected it.\n\n{tail}"
    text = f"{head}The checker rejected it:\n{previous['check_message']}\n\n"
    if feedback == "hint":
        hint = row.get("hint", [])
        text += (
            f"An automated prover's proof used these hypotheses: {', '.join(hint)}.\n\n"
            if hint
            else "No prover proof is available.\n\n"
        )
    return text + tail


def _attempt_row(
    row: FormulaRow,
    attempt: int,
    reply: Reply,
    outcome: tuple[str | None, CheckResult | None],
    feedback: str,
) -> AttemptRow:
    claimed, result = outcome
    return {
        "id": row["id"],
        "attempt": attempt,
        "claimed_verdict": claimed,
        "check_category": result.category if result else "json",
        "check_message": result.message if result else "",
        "llm_seconds": round(reply.seconds, 3),
        "check_seconds": round(result.seconds, 3) if result else 0.0,
        "input_tokens": reply.input_tokens,
        "output_tokens": reply.output_tokens,
        "cost_usd": reply.cost_usd,
        "served_by": reply.served_by,
        "finish_reason": reply.finish_reason,
        "feedback": feedback,
        "accepted": result.ok if result else False,
        "reply": reply.text,
        "reasoning": reply.reasoning,
    }


def _attempt(
    ask: Callable[[str], Reply], row: FormulaRow, settings: Settings, attempt: int, user: str
) -> AttemptRow:
    reply = ask(user)
    obj, error = parse_reply(reply.text)
    if obj is None:
        claimed = None
        truncated = reply.finish_reason == "length"
        result = CheckResult(
            ok=False,
            category="truncated" if truncated else "json",
            message=TRUNCATED_MESSAGE if truncated else error or "",
            seconds=0.0,
        )
    else:
        claimed = obj["verdict"]
        result = check_answer(row, obj, attempt, settings)
    line = _attempt_row(row, attempt, reply, (claimed, result), settings.feedback)
    if result.ok and row["truth"] not in (UNKNOWN_TRUTH, claimed):
        line["soundness_violation"] = True
        print(f"SOUNDNESS VIOLATION {row['id']}: accepted {claimed}, truth {row['truth']}")
    line["check_message"] = line["check_message"][: settings.message_limit]
    return line


def solve_hybrid(
    generate: Generate,
    model: Model,
    row: FormulaRow,
    settings: Settings,
    prior: list[AttemptRow] | None = None,
) -> list[AttemptRow]:
    base = user_message(row)
    ask = partial(generate, model, SYSTEM_HYBRID)
    lines: list[AttemptRow] = list(prior or [])
    if lines and lines[-1]["accepted"]:
        return lines
    for attempt in range(len(lines) + 1, settings.max_attempts + 1):
        user = retry_message(base, lines[-1], row, settings.feedback) if lines else base
        try:
            line = _attempt(ask, row, settings, attempt, user)
        except ContextLengthError:
            break
        lines.append(line)
        if line["accepted"]:
            break
    return lines


def solve_verdict(
    generate: Generate, model: Model, row: FormulaRow, feedback: str = "error"
) -> list[AttemptRow]:
    reply = generate(model, SYSTEM_VERDICT, user_message(row))
    obj, error = parse_reply(reply.text)
    line = _attempt_row(row, 1, reply, (obj["verdict"] if obj else None, None), feedback)
    line["check_category"] = "none" if obj else "json"
    line["check_message"] = "" if obj else (error or "")
    line["accepted"] = None
    return [line]
