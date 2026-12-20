import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

from reas.config import UNSETTLED_SUITE
from reas.records import load_formulas
from reas.report.finetune import LIMIT_TAG, LIMIT_TOKENS, TUNED
from reas.report.latex import escape, table
from reas.report.runs import load_run
from reas.report.stats import num
from reas.report.tptp_data import hybrid_system
from reas.report.tptp_plots import rejection_max, rejections_plot

if TYPE_CHECKING:
    from reas.config import Settings
    from reas.report.tptp_data import System

CARBON = "gemini-4-carbon"
MODEL_RUNS = (
    ("Carbon", "Carbon", CARBON),
    ("Base", "DeepSeek Flash", "deepseek-v4.1-flash-flex"),
    ("Tuned", "Tuned model", TUNED),
)
FOLIO_PROVED_KEYS = ("Carbon", "Base")
UNKNOWN_KIND = "open"
LONG = "Long"
GEOMETRY = "GEO"


@dataclass(frozen=True)
class _ModelRun:
    key: str
    prefix: str
    label: str
    tokens: int
    system: System


def _model_runs(settings: Settings, ids: set[str]) -> list[_ModelRun]:
    runs_dir = settings.for_suite(UNSETTLED_SUITE).runs_dir
    out = []
    for key, label, alias in MODEL_RUNS:
        for prefix, suffix, tokens in (
            ("", "", settings.max_output_tokens),
            (LONG, f"_{LIMIT_TAG}", LIMIT_TOKENS),
        ):
            path = runs_dir / f"{alias}_hybrid{suffix}.jsonl"
            if path.exists():
                system = hybrid_system(key, label, load_run(path, ids))
                out.append(_ModelRun(key, prefix, label, tokens, system))
    return out


def _rejections(settings: Settings, runs: list[_ModelRun]) -> dict[str, str]:
    complete: list[dict[str, System]] = []
    for prefix, name in (("", "unsettled_rejections"), (LONG, "unsettled_rejections_long")):
        systems = {run.key: run.system for run in runs if run.prefix == prefix}
        if len(systems) == len(MODEL_RUNS):
            rejections_plot(settings.plots_dir / f"{name}.dat", systems)
            complete.append(systems)
    return {"unsettledRejectionsMax": rejection_max(*complete)} if complete else {}


def _model_rows(runs: list[_ModelRun]) -> list[list[str]]:
    rows = []
    previous = ""
    for run in runs:
        name = "" if run.label == previous else run.label
        if name and previous:
            name = f"\\hline {name}"
        previous = run.label
        rows.append([name, str(run.tokens), str(len(run.system.solved))])
    return rows


def _solved_row(run: _ModelRun, fid: str) -> list[str]:
    lines = run.system.attempts[fid]
    line = next(x for x in lines if x["accepted"])
    upto = [x["cost_usd"] for x in lines if x["attempt"] <= line["attempt"]]
    costs = [cost for cost in upto if cost is not None]
    return [
        escape(fid),
        escape(run.label),
        str(run.tokens),
        str(line["attempt"]),
        str(round(run.system.solved[fid])),
        str(line["output_tokens"]),
        num(sum(costs), 2) if costs else "",
    ]


def _solved_table(settings: Settings, runs: list[_ModelRun]) -> None:
    rows = [_solved_row(run, fid) for run in runs for fid in sorted(run.system.solved)]
    if not rows:
        return
    header = ["Problem", "Model", "Limit", "Attempt", "Seconds", "Output tokens", "Cost"]
    table(settings.tables_dir / "unsettled_solved.tex", "l l r r r r r", header, rows)


def _tptp(settings: Settings) -> dict[str, str]:
    suite = settings.for_suite(UNSETTLED_SUITE)
    if not (suite.formulas_path.exists() and suite.stats_path.exists()):
        return {}
    ids = {f["id"] for f in load_formulas(suite.formulas_path)}
    stats = json.loads(suite.stats_path.read_text())
    out = {
        "unsettledLibrary": str(sum(stats["library_per_status"].values())),
        "unsettledSelected": str(len(ids)),
        "unsettledGeometry": str(stats["domains"].get(GEOMETRY, 0)),
    }
    runs = _model_runs(settings, ids)
    for run in runs:
        if run.key == "Carbon" and run.prefix == LONG:
            attempts = [x for lines in run.system.attempts.values() for x in lines]
            out["unsettledCarbonLongSolved"] = str(len(run.system.solved))
            out["unsettledCarbonLongAttempts"] = str(len(attempts))
            out["unsettledCarbonLongCutAttempts"] = str(
                sum(1 for x in attempts if x.get("finish_reason") == "length")
            )
    out |= _rejections(settings, runs)
    rows = _model_rows(runs)
    _solved_table(settings, runs)
    if rows:
        table(settings.tables_dir / "unsettled.tex", "l r r", ["Model", "Limit", "Solved"], rows)
    return out


def _folio(settings: Settings) -> dict[str, str]:
    suite = settings.for_suite("folio")
    if not suite.formulas_path.exists():
        return {}
    truth = {
        f["id"]: f["truth"] for f in load_formulas(suite.formulas_path) if f["kind"] == UNKNOWN_KIND
    }
    out = {"folioUnknown": str(len(truth))}
    for key, label, alias in MODEL_RUNS:
        proof_path = suite.runs_dir / f"{alias}_hybrid.jsonl"
        if key in FOLIO_PROVED_KEYS and proof_path.exists():
            proofs = hybrid_system(key, label, load_run(proof_path, truth))
            out[f"folioUnknown{key}Proved"] = str(len(proofs.solved))
    return out


def unsettled_numbers(settings: Settings) -> dict[str, str]:
    return {**_tptp(settings), **_folio(settings)}
