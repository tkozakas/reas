import json
import random
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from typing import TYPE_CHECKING, NamedTuple

from reas.config import TRAIN_SUITE
from reas.dataset.tptp import (
    BANDS,
    NEAR_MISS_KIND,
    NEAR_MISS_SUFFIX,
    OUTCOMES,
    Drawn,
    Examiner,
    draw,
    near_misses,
    scan_candidates,
    spare_parents,
)
from reas.jsonl import write_jsonl
from reas.records import ExcludedRow, FormulaRow, load_formulas

if TYPE_CHECKING:
    from reas.config import Settings

NO_DOMAIN_CAP = 10**9


def problem_base(name: str) -> str:
    return name.removesuffix(NEAR_MISS_SUFFIX).split("+")[0]


def _eval_rows(settings: Settings, suite: str) -> list[FormulaRow]:
    path = settings.for_suite(suite).formulas_path
    if not path.exists():
        raise SystemExit(f"Missing {path}: build the {suite} evaluation set first.")
    return load_formulas(path)


class TptpPool(NamedTuple):
    drawn: Drawn
    candidates: int
    eval_variants: int


def _kept_rows(settings: Settings, eval_bases: set[str]) -> list[FormulaRow]:
    path = settings.for_suite(TRAIN_SUITE).formulas_path
    if not path.exists():
        return []
    return [
        r
        for r in load_formulas(path)
        if r.get("tptp_name") and problem_base(r["id"]) not in eval_bases
    ]


def _status(row: FormulaRow) -> str:
    return "Theorem" if row["truth"] == "valid" else "CounterSatisfiable"


def tptp_pool(settings: Settings) -> TptpPool:
    eval_bases = {problem_base(r["id"]) for r in _eval_rows(settings, "tptp")}
    # Rows of an earlier pool stay, so their sampled answers remain usable.
    kept = _kept_rows(settings, eval_bases)
    kept_ids = {r["id"] for r in kept}
    taken = Counter((r["band"], _status(r)) for r in kept)
    candidates = scan_candidates(settings)
    allowed = [c for c in candidates if problem_base(c.name) not in eval_bases]
    fresh = [c for c in allowed if c.name not in kept_ids]
    config = replace(settings, per_band_not_valid=settings.per_band, max_per_domain=NO_DOMAIN_CAP)
    with ThreadPoolExecutor(settings.dataset_workers) as pool:
        examiner = Examiner(config, pool)
        drawn = draw(fresh, examiner, taken)
        originals = [*kept, *drawn.rows]
        spare = spare_parents(allowed, examiner, {r["id"] for r in originals})
        # The pool trains on what the quick searches find, so its build stays short.
        twins = near_misses(originals, pool, config, spare, long_search=False)
    rows = Drawn([*originals, *twins.rows], drawn.visited)
    return TptpPool(rows, len(candidates), len(candidates) - len(allowed))


def _stats(settings: Settings, tptp: TptpPool, rows: list[FormulaRow]) -> dict[str, object]:
    drawn = tptp.drawn
    reasons = Counter(
        f"{r['stage']}: {r.get('reason', '')}" for r in drawn.visited if r["stage"] != "ok"
    )
    return {
        "suite": TRAIN_SUITE,
        "tptp_candidates": tptp.candidates,
        "tptp_eval_variants_removed": tptp.eval_variants,
        "tptp_selected": len(rows),
        "tptp_selected_per_band": {
            b: {
                kind: sum(1 for r in rows if r.get("band") == b and r["kind"] == kind)
                for kind in (*(o.kind for o in OUTCOMES.values()), NEAR_MISS_KIND)
            }
            for b in BANDS
        },
        "tptp_exclusion_reasons": dict(reasons.most_common()),
        "selected": len(rows),
        "selected_per_truth": dict(Counter(r["truth"] for r in rows)),
        "seed": settings.seed,
        "per_band": settings.per_band,
        "vampire_limit_seconds": settings.prover_limit,
        "reference_limit_seconds": settings.reference_limit,
    }


def _tptp_excluded(drawn: Drawn) -> list[ExcludedRow]:
    return [
        {"id": r["id"], "label": r["label"], "stage": r["stage"], "reason": r.get("reason", "")}
        for r in drawn.visited
        if r["stage"] != "ok"
    ]


def _train_rows(rows: list[FormulaRow]) -> list[FormulaRow]:
    return [{**r, "suite": TRAIN_SUITE} for r in rows]


def build_train(base: Settings) -> None:
    settings = base.for_suite(TRAIN_SUITE)
    settings.suite_dir.mkdir(parents=True, exist_ok=True)
    settings.raw_dir.mkdir(parents=True, exist_ok=True)
    tptp = tptp_pool(base)
    print(f"{tptp.candidates} tptp candidates, {tptp.eval_variants} removed as eval variants")
    rows = _train_rows(tptp.drawn.rows)
    # A shuffled pool lets `run-llm --limit` take a sample across bands and labels.
    random.Random(settings.seed).shuffle(rows)
    write_jsonl(settings.formulas_path, rows)
    write_jsonl(settings.excluded_path, _tptp_excluded(tptp.drawn))
    stats = _stats(settings, tptp, rows)
    settings.stats_path.write_text(json.dumps(stats, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(stats, indent=2, ensure_ascii=False))
