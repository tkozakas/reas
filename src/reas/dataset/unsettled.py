import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

from reas.config import UNSETTLED_SUITE
from reas.dataset.tptp import (
    PROBLEM_GLOB,
    UNSETTLED_OUTCOMES,
    read_candidate,
    status_counts,
    translate,
)
from reas.jsonl import write_jsonl

if TYPE_CHECKING:
    from reas.config import Settings
    from reas.records import ExcludedRow, FormulaRow


def build_unsettled(base: Settings) -> None:
    settings = base.for_suite(UNSETTLED_SUITE)
    settings.suite_dir.mkdir(parents=True, exist_ok=True)
    paths = sorted(settings.tptp_dir.glob(PROBLEM_GLOB))
    library = status_counts(paths, UNSETTLED_OUTCOMES)
    found = (read_candidate(p, settings, UNSETTLED_OUTCOMES) for p in paths)
    cands = [c for c in found if c is not None]
    with ThreadPoolExecutor(settings.dataset_workers) as pool:
        records = list(pool.map(lambda c: translate(c, settings), cands))
    rows: list[FormulaRow] = [{**r["row"], "suite": UNSETTLED_SUITE} for r in records if "row" in r]
    excluded: list[ExcludedRow] = [
        {"id": r["id"], "label": r["label"], "stage": r["stage"], "reason": r.get("reason", "")}
        for r in records
        if "row" not in r
    ]
    status_of = {c.name: c.status for c in cands}
    stats = {
        "suite": UNSETTLED_SUITE,
        "tptp_version": settings.tptp_version,
        "library_per_status": library,
        "candidates": len(cands),
        "selected": len(rows),
        "selected_per_status": dict(Counter(status_of[r["id"]] for r in rows)),
        "domains": dict(sorted(Counter(r.get("domain", "") for r in rows).items())),
        "exclusion_reasons": dict(Counter(r["stage"] for r in excluded).most_common()),
        "max_formulas": settings.max_formulas,
        "max_atoms": settings.max_atoms,
    }
    write_jsonl(settings.formulas_path, rows)
    write_jsonl(settings.excluded_path, excluded)
    settings.stats_path.write_text(json.dumps(stats, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(stats, indent=2, ensure_ascii=False))
