import json
import random
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from typing import TYPE_CHECKING, Any, NamedTuple

from reas.dataset.folio import KIND, SPLITS, examine, load_folio, split_lines
from reas.jsonl import append_jsonl, write_jsonl
from reas.records import (
    ExamineRecord,
    ExcludedRow,
    FormulaRow,
    load_examined,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from reas.config import Settings

PROGRESS_EVERY = 50
STAGES = ("unsupported", "disagree", "no_model", "ok")


def load_rows(dataset: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [
        {**r, "split": split, "id": f"folio_{split}_{r['example_id']}"}
        for split in SPLITS
        for r in dataset[split]
    ]


def examine_all(rows: list[dict[str, Any]], settings: Settings) -> dict[str, ExamineRecord]:
    cache: dict[str, ExamineRecord] = {}
    if settings.cache_path.exists():
        cache = {rec["id"]: rec for rec in load_examined(settings.cache_path)}
    todo = [r for r in rows if r["id"] not in cache]
    print(f"{len(rows)} examples, {len(cache)} cached, {len(todo)} to examine")
    with ThreadPoolExecutor(settings.dataset_workers) as pool:
        for i, rec in enumerate(pool.map(partial(examine, settings=settings), todo), 1):
            cache[rec["id"]] = rec
            append_jsonl(settings.cache_path, rec)
            if i % PROGRESS_EVERY == 0:
                print(f"  examined {i}/{len(todo)}")
    return cache


class Sample(NamedTuple):
    rows: list[ExamineRecord]
    available_per_kind: dict[str, int]


def _sample(ok: list[ExamineRecord], settings: Settings) -> Sample:
    rng = random.Random(settings.seed)
    sample: list[ExamineRecord] = []
    available: dict[str, int] = {}
    for kind in ("entailed", "refuted", "open"):
        pool = sorted((r for r in ok if KIND[r["label"]] == kind), key=lambda r: r["id"])
        available[kind] = len(pool)
        sample += rng.sample(pool, min(settings.per_kind, len(pool)))
    sample.sort(key=lambda r: r["id"])
    return Sample(sample, available)


def formula_row(rec: ExamineRecord, source: Mapping[str, Any]) -> FormulaRow:
    return {
        "id": rec["id"],
        "story_id": source["story_id"],
        "premises_fol": split_lines(source["premises-FOL"]),
        "conclusion_fol": source["conclusion-FOL"].strip(),
        "label": rec["label"],
        "kind": KIND[rec["label"]],
        "truth": "valid" if rec["label"] == "True" else "not_valid",
        "lean_statement": rec["lean_statement"],
        "tptp": rec["tptp"],
        "ref_model_size": rec["ref_model_size"],
    }


def _stats(
    settings: Settings,
    source: str,
    rows: list[dict[str, Any]],
    records: list[ExamineRecord],
    drawn: Sample,
) -> dict[str, Any]:
    sample, available = drawn.rows, drawn.available_per_kind
    stage_counts = Counter(r["stage"] for r in records)
    reasons = Counter(f"{r['stage']}: {r['reason']}" for r in records if r["stage"] != "ok")
    story = {r["id"]: r["story_id"] for r in rows}
    sampled_stories = {story[r["id"]] for r in sample}
    outside_stories = sum(
        1 for r in records if r["stage"] == "ok" and story[r["id"]] not in sampled_stories
    )
    return {
        "source": source,
        "loaded": len(rows),
        "parsed": len(rows) - stage_counts["unsupported"],
        "consistent": stage_counts["ok"] + stage_counts["no_model"],
        "with_finite_model_or_valid": stage_counts["ok"],
        "unsupported": stage_counts["unsupported"],
        "disagree": stage_counts["disagree"],
        "no_model": stage_counts["no_model"],
        "available_per_kind": available,
        "sampled": len(sample),
        "ok_outside_sampled_stories": outside_stories,
        "sampled_per_kind": dict(Counter(KIND[r["label"]] for r in sample)),
        "sampled_per_label": dict(Counter(r["label"] for r in sample)),
        "loaded_per_label": dict(Counter(r["label"] for r in rows)),
        "stage_by_label": {
            stage: dict(Counter(r["label"] for r in records if r["stage"] == stage))
            for stage in STAGES
        },
        "exclusion_reasons": dict(reasons.most_common()),
        "seed": settings.seed,
        "vampire_limit_seconds": settings.prover_limit,
    }


def _write_outputs(
    settings: Settings,
    by_id: dict[str, dict[str, Any]],
    records: list[ExamineRecord],
    sample: list[ExamineRecord],
    stats: dict[str, Any],
) -> None:
    excluded: list[ExcludedRow] = [
        {"id": r["id"], "label": r["label"], "stage": r["stage"], "reason": r.get("reason", "")}
        for r in records
        if r["stage"] != "ok"
    ]
    write_jsonl(settings.excluded_path, excluded)
    write_jsonl(settings.formulas_path, [formula_row(r, by_id[r["id"]]) for r in sample])
    settings.stats_path.write_text(json.dumps(stats, indent=2, ensure_ascii=False) + "\n")


def build_dataset(settings: Settings) -> None:
    settings.data_dir.mkdir(exist_ok=True)
    settings.raw_dir.mkdir(parents=True, exist_ok=True)
    source, dataset = load_folio(settings)
    rows = load_rows(dataset)
    cache = examine_all(rows, settings)
    records = [cache[r["id"]] for r in rows]
    drawn = _sample([r for r in records if r["stage"] == "ok"], settings)
    stats = _stats(settings, source, rows, records, drawn)
    _write_outputs(settings, {r["id"]: r for r in rows}, records, drawn.rows, stats)
    print(json.dumps(stats, indent=2, ensure_ascii=False))
