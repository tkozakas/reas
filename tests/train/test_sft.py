from typing import TYPE_CHECKING

from reas.jsonl import read_jsonl, write_jsonl
from reas.llm.prompts import SYSTEM_HYBRID, user_message
from reas.train.sft import export_own_sft

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from reas.config import Settings
    from reas.records import FormulaRow


def attempt(
    fid: str, reply: str, tokens: int, *, accepted: bool = True, reasoning: str | None = "think"
) -> dict[str, object]:
    return {
        "id": fid,
        "attempt": 1,
        "accepted": accepted,
        "reply": reply,
        "reasoning": reasoning,
        "output_tokens": tokens,
    }


def test_export_keeps_the_shortest_accepted_answer_with_reasoning(
    settings: Settings, example_row: Callable[[str, str], FormulaRow], tmp_path: Path
) -> None:
    train = settings.for_suite("train")
    rows: list[FormulaRow] = [
        {**example_row("Van(astro)", "valid"), "id": fid} for fid in ("p2", "p1", "p3", "p4")
    ]
    write_jsonl(train.formulas_path, rows)
    write_jsonl(
        train.runs_dir / "a_hybrid.jsonl",
        [
            attempt("p1", "long", 50),
            attempt("p2", "a p2", 10),
            attempt("p3", "rejected", 5, accepted=False),
            attempt("p4", "no reasoning", 5, reasoning=None),
            attempt("gone", "not in pool", 5),
        ],
    )
    write_jsonl(train.runs_dir / "b_hybrid.jsonl", [attempt("p1", "short", 20)])
    write_jsonl(train.runs_dir / "b_hybrid_2.jsonl", [attempt("p3", "tagged", 5)])
    out = tmp_path / "sft.jsonl"

    export_own_sft(settings, out, "a,b")

    lines = read_jsonl(out)
    assert [(line["id"], line["messages"][2]["content"]) for line in lines] == [
        ("p1", "short"),
        ("p2", "a p2"),
    ]
    assert lines[0]["messages"] == [
        {"role": "system", "content": SYSTEM_HYBRID},
        {"role": "user", "content": user_message(rows[1])},
        {"role": "assistant", "content": "short", "reasoning_content": "think"},
    ]
