import json
import shutil
from typing import TYPE_CHECKING, Any

from reas.llm.client import MODELS
from reas.records import AtpRow, FormulaRow, load_atp, load_formulas
from reas.report.finetune import finetune_numbers
from reas.report.latex import table, write_numbers
from reas.report.listings import write_listings
from reas.report.numbers import (
    Runs,
    dataset_numbers,
    prover_numbers,
    setting_numbers,
    tool_numbers,
    verdict_numbers,
)
from reas.report.runs import PROVERS, check_soundness, load_run
from reas.report.stats import KINDS, AtpStats, atp_stats, pct
from reas.report.tptp import report_tptp
from reas.report.tptp_data import TUNED_ALIAS_SUFFIX
from reas.report.unsettled import unsettled_numbers

if TYPE_CHECKING:
    from pathlib import Path

    from reas.config import Settings

KIND_LABEL = {"entailed": "True", "refuted": "False", "open": "Uncertain"}
# FOLIO labels as the text names them, in the order of KINDS.
LABEL_HEADERS = ("True", "False", "Unknown")
PROVER_NAMES = dict(PROVERS)


def load_runs(settings: Settings, mode: str) -> Runs:
    out: Runs = {}
    for alias in MODELS:
        path = settings.runs_dir / f"{alias}_{mode}.jsonl"
        if path.exists():
            out[alias] = load_run(path)
    return out


def dataset_table(path: Path, stats: dict[str, Any], formulas: list[FormulaRow]) -> None:
    by = stats.get("stage_by_label", {})

    def per_kind(counts: dict[str, int]) -> list[int]:
        return [counts.get(KIND_LABEL[k], 0) for k in KINDS]

    loaded = per_kind(stats["loaded_per_label"])
    unsupported = per_kind(by.get("unsupported", {}))
    parsed = [a - b for a, b in zip(loaded, unsupported, strict=True)]
    disagree = per_kind(by.get("disagree", {}))
    no_model = per_kind(by.get("no_model", {}))
    agree = [a - b for a, b in zip(parsed, disagree, strict=True)]
    kept = [a - b for a, b in zip(agree, no_model, strict=True)]
    sampled = [sum(1 for f in formulas if f["kind"] == k) for k in KINDS]
    stages = [
        ("FOLIO examples loaded", loaded),
        ("Readable by the parser", parsed),
        ("Vampire agrees with the label", agree),
    ]
    if kept != agree:
        stages.append(("Countermodel found or valid", kept))
    stages.append(("Sampled", sampled))
    rows = [[name, str(sum(vals)), *map(str, vals)] for name, vals in stages]
    table(path, "l r r r r", ["Stage", "All", *LABEL_HEADERS], rows)


def _outcome_row(name: str, right: int, wrong: int, total: int) -> list[str]:
    return [name, str(right), str(wrong), str(total - right - wrong), pct(right, total)]


def verdict_table(
    path: Path, verdict: Runs, truth: dict[str, str], provers: dict[str, list[AtpRow]]
) -> None:
    rows = []
    for key, results in provers.items():
        right = sum(1 for r in results if r["correct"])
        answered = sum(1 for r in results if r["verdict"] != "none")
        row = _outcome_row(PROVER_NAMES[key], right, answered - right, len(results))
        rows.append([*row[:4], "100.0\\%"])
    model_rows = []
    for alias, runs in verdict.items():
        claims = [(truth[fid], lines[0]["claimed_verdict"]) for fid, lines in runs.items()]
        right = sum(1 for t, p in claims if t == p)
        wrong = sum(1 for t, p in claims if p is not None and t != p)
        model_rows.append(_outcome_row(MODELS[alias].label, right, wrong, len(claims)))
    model_rows.sort(key=lambda r: -int(r[1]))
    if model_rows and rows:
        model_rows[0][0] = "\\hline " + model_rows[0][0]
    rows += model_rows
    if rows:
        table(path, "l r r r r", ["System", "Right", "Wrong", "No answer", "Accuracy"], rows)


def load_atp_stats(provers: dict[str, list[AtpRow]]) -> dict[str, AtpStats]:
    atp = {key: atp_stats(rows) for key, rows in provers.items()}
    wrong = {k: v.solved - v.correct for k, v in atp.items() if v.solved != v.correct}
    if wrong:
        raise SystemExit(f"ATP answers disagree with formula truth: {wrong}")
    return atp


def sweep(settings: Settings) -> None:
    for directory in (settings.tables_dir, settings.plots_dir, settings.listings_dir):
        shutil.rmtree(directory, ignore_errors=True)
        directory.mkdir(parents=True)
    settings.numbers_path.unlink(missing_ok=True)


def report_folio(settings: Settings) -> dict[str, str]:
    if not (settings.formulas_path.exists() and settings.stats_path.exists()):
        print(f"note: no {settings.suite} formulas or stats, skipping {settings.suite} outputs")
        return {}
    formulas = load_formulas(settings.formulas_path)
    truth = {f["id"]: f["truth"] for f in formulas}
    stats = json.loads(settings.stats_path.read_text())
    verdict = load_runs(settings, "verdict")
    check_soundness(load_runs(settings, "hybrid"), truth)

    tables = settings.tables_dir
    dataset_table(tables / "dataset.tex", stats, formulas)
    # Chapter 3 compares the models as they are, so a tuned model stays out of its table.
    untuned = {a: r for a, r in verdict.items() if not a.endswith(TUNED_ALIAS_SUFFIX)}
    provers = {
        key: load_atp(settings.atp_dir / f"{key}.jsonl")
        for key, _ in PROVERS
        if (settings.atp_dir / f"{key}.jsonl").exists()
    }
    verdict_table(tables / "verdict.tex", untuned, truth, provers)
    atp = load_atp_stats(provers)
    return {
        **dataset_numbers(stats, formulas),
        **prover_numbers(atp),
        **verdict_numbers(verdict, truth),
    }


def report(settings: Settings) -> None:
    sweep(settings)
    numbers = {
        **report_folio(settings.for_suite("folio")),
        **report_tptp(settings.for_suite("tptp")),
        **finetune_numbers(settings),
        **unsettled_numbers(settings),
        **tool_numbers(settings),
        **setting_numbers(settings),
    }
    write_listings(settings)
    write_numbers(settings.numbers_path, numbers)
    written = sorted(
        p.relative_to(settings.generated_dir).as_posix()
        for p in settings.generated_dir.rglob("*")
        if p.is_file()
    )
    print("written:", ", ".join(written))
