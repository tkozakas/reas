from typing import TYPE_CHECKING

from reas.config import TRAIN_SUITE
from reas.jsonl import write_jsonl
from reas.llm.prompts import SYSTEM_HYBRID, user_message
from reas.records import load_attempts, load_formulas

if TYPE_CHECKING:
    from pathlib import Path

    from reas.config import Settings
    from reas.records import AttemptRow, FormulaRow


def _accepted(path: Path, rows: dict[str, FormulaRow]) -> list[AttemptRow]:
    if not path.exists():
        return []
    return [
        line
        for line in load_attempts(path)
        if line["accepted"] and line.get("reasoning") and line["id"] in rows
    ]


def _reasoned_example(row: FormulaRow, line: AttemptRow) -> dict[str, object]:
    answer = {"role": "assistant", "content": line["reply"], "reasoning_content": line["reasoning"]}
    messages = [
        {"role": "system", "content": SYSTEM_HYBRID},
        {"role": "user", "content": user_message(row)},
        answer,
    ]
    return {"id": row["id"], "messages": messages}


def export_own_sft(base: Settings, out: Path, alias: str) -> None:
    """One example per solved pool problem: the accepted answer with the fewest output tokens.

    `alias` may list several comma-separated aliases of the same model, served by different
    routes. Only the untagged run of each counts, so tagged second samples stay out.
    """
    settings = base.for_suite(TRAIN_SUITE)
    rows = {r["id"]: r for r in load_formulas(settings.formulas_path)}
    best: dict[str, AttemptRow] = {}
    for name in alias.split(","):
        for line in _accepted(settings.runs_dir / f"{name}_hybrid.jsonl", rows):
            kept = best.get(line["id"])
            if kept is None or line["output_tokens"] < kept["output_tokens"]:
                best[line["id"]] = line
    examples = [_reasoned_example(rows[fid], best[fid]) for fid in sorted(best)]
    write_jsonl(out, examples)
    print(f"{len(examples)} examples with reasoning from {alias} -> {out}")
