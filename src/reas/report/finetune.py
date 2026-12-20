import json
import statistics
from collections import Counter
from typing import TYPE_CHECKING, Any

from reas.config import TRAIN_SUITE
from reas.dataset.tptp import NEAR_MISS_KIND
from reas.records import load_formulas
from reas.report.latex import stack, table
from reas.report.runs import load_run
from reas.report.tptp_data import (
    bands,
    hybrid_system,
    share,
    truncated_share,
    verdict_system,
)
from reas.report.tptp_plots import DARK_CELL, REJECTION_CATEGORIES, write_dat

if TYPE_CHECKING:
    from reas.config import Settings
    from reas.records import AttemptRow, FormulaRow
    from reas.report.runs import AttemptsById

CANDIDATE = "deepseek-v4.1-flash"
# The same base model on each route that answered pool problems.
CANDIDATE_ROUTES = (CANDIDATE, "deepseek-v4.1-flash-flex", "deepseek-v4.1-flash-unpinned")
TUNED = "deepseek-v4.1-flash-pool-tuned"
RUN_DIR = ("fireworks", "runs", "flash41-pool")
PLAN = (*RUN_DIR, "plan.json")
# The checkpoint that was promoted and evaluated, which can stop short of the planned epochs.
MODEL = (*RUN_DIR, "model.json")
# The base model at the higher output limit runs on Fireworks Flex, under its own alias.
LIMIT_ALIAS = "deepseek-v4.1-flash-flex"
LIMIT_TAG = "l32"
LIMIT_TOKENS = 32000


# A plain decimal (0.0001), because write_numbers escapes braces so 10^{-4} cannot pass through.
def _learning_rate(value: float) -> str:
    return f"{value:.12f}".rstrip("0")


def _pool_numbers(settings: Settings) -> dict[str, str]:
    if not settings.stats_path.exists():
        return {}
    stats = json.loads(settings.stats_path.read_text())
    out = {"ftPool": str(stats["selected"])}
    if "per_band" in stats:
        out["ftPoolPerBand"] = str(stats["per_band"])
    return out


def _pool_row(label: str, members: list[FormulaRow], examples: set[str]) -> list[str]:
    valid = sum(1 for f in members if f["truth"] == "valid")
    near = sum(1 for f in members if f.get("kind") == NEAR_MISS_KIND)
    solved = sum(1 for f in members if f["id"] in examples)
    return [
        label,
        str(len(members)),
        str(valid),
        str(len(members) - valid - near),
        str(near),
        str(solved),
    ]


def _pool_table(settings: Settings, formulas: list[FormulaRow], examples: set[str]) -> None:
    rows = [
        _pool_row(band, [f for f in formulas if f.get("band") == band], examples)
        for band in bands(formulas)
    ]
    rows.append(_pool_row("\\hline Total", formulas, examples))
    header = ["Band", "Problems", "Valid", "Not valid", "Near-miss", "Examples"]
    settings.tables_dir.mkdir(parents=True, exist_ok=True)
    table(settings.tables_dir / "ft_pool.tex", "l r r r r r", header, rows)


def _run_numbers(settings: Settings) -> dict[str, str]:
    if not settings.formulas_path.exists():
        return {}
    formulas = load_formulas(settings.formulas_path)
    pool = {r["id"] for r in formulas}
    by_id: dict[str, list[AttemptRow]] = {}
    for alias in CANDIDATE_ROUTES:
        path = settings.runs_dir / f"{alias}_hybrid.jsonl"
        if path.exists():
            for fid, lines in load_run(path, frozenset(pool)).items():
                by_id.setdefault(fid, []).extend(lines)
    if not by_id:
        return {}
    examples = {
        fid
        for fid, lines in by_id.items()
        if any(line["accepted"] and line["reasoning"] for line in lines)
    }
    _pool_table(settings, formulas, examples)
    return {
        "ftAnswered": str(len(by_id)),
        "ftExamples": str(len(examples)),
        "ftExamplesPercent": f"{100 * len(examples) / len(by_id):.1f}",
    }


def _plan_numbers(settings: Settings) -> dict[str, str]:
    path = settings.root.joinpath(*PLAN)
    if not path.exists():
        return {}
    plan: dict[str, Any] = json.loads(path.read_text())
    model_path = settings.root.joinpath(*MODEL)
    used = json.loads(model_path.read_text()) if model_path.exists() else plan
    return {
        "ftEpochs": str(used["epochs"]),
        "ftBatchSize": str(plan["batch_size"]),
        "ftLoraRank": str(plan["lora_rank"]),
        "ftLearningRate": _learning_rate(plan["learning_rate"]),
    }


def _proof_tokens(runs: AttemptsById) -> float:
    tokens = [
        next(x["output_tokens"] for x in lines if x["accepted"])
        for lines in runs.values()
        if any(x["accepted"] for x in lines)
    ]
    return statistics.median(tokens) if tokens else float("nan")


# The base model at the higher limit is a reference for both.
COMPARED = (
    ("Base", "DeepSeek Flash", CANDIDATE, ""),
    ("Tuned", "Tuned model", TUNED, ""),
    ("Long", "DeepSeek Flash", LIMIT_ALIAS, f"_{LIMIT_TAG}"),
)


# Counted without a time limit, like the comparison table.
def _band_matrix(
    settings: Settings, formulas: list[FormulaRow], solved_sets: dict[str, set[str]]
) -> dict[str, str]:
    band_list = bands(formulas)
    rows: list[list[float | str]] = []
    for y, (key, *_) in enumerate(COMPARED):
        for x, band in enumerate(band_list):
            ids = [f["id"] for f in formulas if f.get("band") == band]
            solved = sum(1 for fid in ids if fid in solved_sets[key])
            value = 100 * solved / len(ids)
            rows.append([str(x), str(y), value, str(solved), "1" if value >= DARK_CELL else "0"])
    settings.plots_dir.mkdir(parents=True, exist_ok=True)
    write_dat(settings.plots_dir / "ft_band_matrix.dat", ["x", "y", "value", "label", "dark"], rows)
    names = [
        f"DeepSeek Flash {settings.max_output_tokens}",
        f"Tuned model {settings.max_output_tokens}",
        f"DeepSeek Flash {LIMIT_TOKENS}",
    ]
    return {"ftBandMatrixRows": ",".join(names), "ftBandMatrixLastY": str(len(names) - 1)}


def _comparison(settings: Settings) -> dict[str, str]:
    tptp = settings.for_suite("tptp")
    if not tptp.formulas_path.exists():
        return {}
    formulas = load_formulas(tptp.formulas_path)
    truth = {r["id"]: r["truth"] for r in formulas}
    paths = {
        key: (
            tptp.runs_dir / f"{alias}_hybrid{tag}.jsonl",
            tptp.runs_dir / f"{alias}_verdict{tag}.jsonl",
        )
        for key, _, alias, tag in COMPARED
    }
    if not all(p.exists() for pair in paths.values() for p in pair):
        return {}
    out: dict[str, str] = {}
    rows: list[list[str]] = []
    solved: dict[str, set[str]] = {}
    rejected: dict[str, Counter[str]] = {}
    # The two platforms differ in speed, so the comparison counts tokens and attempts, not seconds.
    for key, label, _, tag in COMPARED:
        proof_path, verdict_path = paths[key]
        proofs = load_run(proof_path, truth)
        verdicts = load_run(verdict_path, truth)
        solved[key] = set(hybrid_system(key, label, proofs).solved)
        attempts = [x for lines in proofs.values() for x in lines]
        spent = sum(x["output_tokens"] for x in attempts)
        rejected[key] = Counter(x["check_category"] for x in attempts if not x["accepted"])
        values = {
            "Proof": str(len(solved[key])),
            "Attempts": str(len(attempts)),
            "PerSolved": f"{spent / len(solved[key]) / 1000:.1f}" if solved[key] else "",
            "Tokens": f"{_proof_tokens(proofs):.0f}",
            "Cut": f"{truncated_share(proofs):.1f}",
            "Verdict": f"{share(verdict_system(key, label, verdicts, truth)):.1f}",
        }
        # The text quotes only the solved count of the higher-limit reference.
        quoted = {"Proof": values["Proof"]} if tag else values
        out |= {f"ft{key}{name}": value for name, value in quoted.items()}
        limit = LIMIT_TOKENS if tag else settings.max_output_tokens
        rows.append([label, str(limit), *values.values()])
    gained, lost = len(solved["Tuned"] - solved["Base"]), len(solved["Base"] - solved["Tuned"])
    out |= {
        "ftGained": str(gained),
        "ftLost": str(lost),
    }
    out |= _band_matrix(settings, formulas, solved)
    settings.plots_dir.mkdir(parents=True, exist_ok=True)
    write_dat(
        settings.plots_dir / "ft_rejections.dat",
        ["category", *rejected],
        [[c, *(float(r[c]) for r in rejected.values())] for c in REJECTION_CATEGORIES],
    )
    out["ftRejectionsMax"] = str(max(n for r in rejected.values() for n in r.values()))
    settings.tables_dir.mkdir(parents=True, exist_ok=True)
    table(
        settings.tables_dir / "ft_comparison.tex",
        "l r | c c c c c | c",
        [
            "Model",
            "Limit",
            stack("Proof", "solved"),
            stack("Proof", "attempts"),
            stack("Thousand tokens", "per solved"),
            stack("Median tokens", "per proof"),
            stack("Attempts", "cut off \\%"),
            stack("Verdict", "accuracy \\%"),
        ],
        rows,
    )
    return out


def finetune_numbers(settings: Settings) -> dict[str, str]:
    train = settings.for_suite(TRAIN_SUITE)
    return {
        **_pool_numbers(train),
        **_run_numbers(train),
        **_plan_numbers(settings),
        **_comparison(settings),
    }
