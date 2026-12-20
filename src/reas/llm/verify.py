import json
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

from reas.llm.loop import check_answer, parse_reply
from reas.records import AttemptRow, load_attempts, load_formulas

if TYPE_CHECKING:
    from reas.config import Settings
    from reas.records import FormulaRow


def _still_accepted(job: tuple[AttemptRow, FormulaRow, Settings]) -> bool:
    line, row, settings = job
    obj, _ = parse_reply(line["reply"])
    if obj is None:
        return True
    return check_answer(row, obj, line["attempt"], settings).ok


def verify_accepted(settings: Settings) -> dict[str, dict[str, object]]:
    """Check every accepted proof-mode answer of the suite again, without changing the runs."""
    rows = {r["id"]: r for r in load_formulas(settings.formulas_path)}
    summary: dict[str, dict[str, object]] = {}
    for path in sorted(settings.runs_dir.glob("*_hybrid*.jsonl")):
        lines = [x for x in load_attempts(path) if x["accepted"] and x["id"] in rows]
        if not lines:
            continue
        jobs = [(line, rows[line["id"]], settings) for line in lines]
        with ThreadPoolExecutor(settings.prover_workers) as pool:
            accepted = list(pool.map(_still_accepted, jobs))
        rejected = sorted({line["id"] for line, ok in zip(lines, accepted, strict=True) if not ok})
        summary[path.name] = {"checked": len(lines), "rejected": rejected}
        print(f"{path.name}: checked {len(lines)} accepted answers, rejected now {rejected}")
    (settings.suite_dir / "verify.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary
