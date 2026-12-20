import json
import math
from functools import partial
from typing import TYPE_CHECKING

from reas.dataset.tptp import NEAR_MISS_KIND, library_funnel
from reas.llm.client import MODELS
from reas.records import load_atp, load_formulas
from reas.report import tptp_limit, tptp_plots, tptp_portfolio, tptp_tables
from reas.report.runs import PROVERS, AttemptsById, check_soundness, load_run
from reas.report.stats import rounded
from reas.report.tptp_data import (
    Inputs,
    System,
    bands,
    hybrid_system,
    hybrids_at,
    ids_in_band,
    median_seconds,
    overlap,
    prover_system,
    provers_at,
    share,
    share_by_attempt,
    verdict_system,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable
    from pathlib import Path

    from reas.config import Settings

HARD_BAND = 0.5
HYBRID_SHARE_KEYS = ("Kimi", "Flash")
HYBRID_MEDIAN_KEYS = ("Gemma", "Flash")
WITHIN_KEYS = {"Short": ("Carbon", "Kimi", "Flash"), "Long": ("Carbon",)}


def _load_provers(settings: Settings) -> tuple[list[System], dict[str, dict[float, System]]]:
    provers: list[System] = []
    sweep: dict[str, dict[float, System]] = {}
    for key, name in PROVERS:
        main_path = settings.atp_dir / f"{key}.jsonl"
        if not main_path.exists():
            continue
        main = prover_system(name, load_atp(main_path))
        provers.append(main)
        sweep[name] = {}
        for limit in settings.limit_sweep:
            path = settings.atp_dir / "sweep" / f"{key}_{limit:g}.jsonl"
            if limit == settings.prover_limit:
                sweep[name][limit] = main
            elif path.exists():
                sweep[name][limit] = prover_system(name, load_atp(path))
    return provers, sweep


def _load_models(
    settings: Settings, truth: dict[str, str]
) -> tuple[dict[str, System], dict[str, System], dict[str, AttemptsById]]:
    hybrids: dict[str, System] = {}
    verdicts: dict[str, System] = {}
    runs: dict[str, AttemptsById] = {}
    for alias, model in MODELS.items():
        path = settings.runs_dir / f"{alias}_hybrid.jsonl"
        if path.exists():
            by_id = load_run(path, truth)
            runs[path.name] = by_id
            hybrids[alias] = hybrid_system(model.plot_key, f"{model.display} proof", by_id)
        verdict_path = settings.runs_dir / f"{alias}_verdict.jsonl"
        if verdict_path.exists():
            by_id = load_run(verdict_path, truth)
            runs[verdict_path.name] = by_id
            verdicts[alias] = verdict_system(
                f"{model.plot_key}Verdict", f"{model.display} verdict", by_id, truth
            )
    return hybrids, verdicts, runs


def load_inputs(settings: Settings) -> Inputs | None:
    if not (settings.formulas_path.exists() and settings.stats_path.exists()):
        return None
    formulas = load_formulas(settings.formulas_path)
    truth = {f["id"]: f["truth"] for f in formulas}
    provers, sweep = _load_provers(settings)
    hybrids, verdicts, runs = _load_models(settings, truth)
    check_soundness(runs, truth)
    return Inputs(
        formulas=formulas,
        stats=json.loads(settings.stats_path.read_text()),
        provers=provers,
        sweep=sweep,
        hybrids=hybrids,
        verdicts=verdicts,
    )


def _plain(value: float, digits: int = 1) -> str:
    return "" if math.isnan(value) else f"{value:.{digits}f}"


def _rounded(value: float) -> str:
    return "" if math.isnan(value) else rounded(value)


def dataset_numbers(inputs: Inputs) -> dict[str, str]:
    formulas = inputs.formulas
    valid = sum(1 for f in formulas if f["truth"] == "valid")
    near = sum(1 for f in formulas if f.get("kind") == NEAR_MISS_KIND)
    hard = sum(1 for f in formulas if float(f.get("band", "")) >= HARD_BAND)
    return {
        "tptpSelected": str(len(formulas)),
        "tptpSelectedValid": str(valid),
        "tptpSelectedNotValid": str(len(formulas) - valid - near),
        "tptpNearMiss": str(near),
        "tptpCandidates": str(inputs.stats.get("candidates", "")),
        "tptpBands": str(len(bands(formulas))),
        "tptpBandZeroZeroSelected": str(len(ids_in_band(formulas, "0.0"))),
        "tptpHardBand": f"{HARD_BAND:.1f}",
        "tptpHardSelected": str(hard),
        "tptpEasySelected": str(len(formulas) - hard),
    }


def _valid_solved(system: System, truths: dict[str, str]) -> str:
    return str(sum(1 for fid in system.solved if truths[fid] == "valid"))


def prover_numbers(inputs: Inputs, limit: float) -> dict[str, str]:
    out = {}
    truths = {f["id"]: f["truth"] for f in inputs.formulas}
    for (key, _), system, at_limit in zip(
        PROVERS, inputs.provers, provers_at(inputs, limit), strict=False
    ):
        prefix = f"tptp{key.capitalize()}"
        if key == "vampire":
            out[f"{prefix}Solved"] = str(len(system.solved))
            out[f"{prefix}Median"] = _rounded(median_seconds(system))
        out[f"{prefix}ValidSolved"] = _valid_solved(at_limit, truths)
    return out


def long_time_numbers(inputs: Inputs, limits: tptp_limit.Limits, seconds: float) -> dict[str, str]:
    out: dict[str, str] = {}
    for suffix, hybrids in (("Short", inputs.hybrids), ("Long", limits.long_hybrids)):
        for alias, system in hybrids.items():
            key = MODELS[alias].plot_key
            if key in WITHIN_KEYS[suffix]:
                within = sum(1 for t in system.solved.values() if t <= seconds)
                out[f"tptpLimit{key}{suffix}Within"] = str(within)
    return out


def model_numbers(inputs: Inputs, limit: float) -> dict[str, str]:
    out: dict[str, str] = {}
    truths = {f["id"]: f["truth"] for f in inputs.formulas}
    at_limit = hybrids_at(inputs, limit)
    for alias, system in inputs.hybrids.items():
        key = MODELS[alias].plot_key
        prefix = f"tptp{key}Hybrid"
        if key in HYBRID_SHARE_KEYS:
            out[f"{prefix}Solved"] = _plain(share(system))
            out[f"{prefix}One"] = _plain(share_by_attempt(system, 1))
        if key in HYBRID_MEDIAN_KEYS:
            out[f"{prefix}Median"] = _rounded(median_seconds(system))
        out[f"{prefix}ValidSolved"] = _valid_solved(at_limit[alias], truths)
    for alias, system in inputs.verdicts.items():
        out[f"tptp{MODELS[alias].plot_key}VerdictFalseValid"] = str(
            sum(
                truths[fid] == "not_valid" and lines[0]["claimed_verdict"] == "valid"
                for fid, lines in system.attempts.items()
            )
        )
    _, _, hybrids_only, neither = overlap(
        provers_at(inputs, limit), list(at_limit.values()), {f["id"] for f in inputs.formulas}
    )
    out["tptpHybridsOnly"] = str(hybrids_only)
    out["tptpNeitherSolved"] = str(neither)
    return out


def soundness_numbers(proofs: Iterable[System], truths: dict[str, str]) -> dict[str, str]:
    solved = [(s, fid) for s in proofs for fid in s.solved]
    wrong = sum(
        any(x["accepted"] and x["claimed_verdict"] != truths[fid] for x in s.attempts[fid])
        for s, fid in solved
    )
    return {"tptpProofAccepted": str(len(solved)), "tptpProofAcceptedWrong": str(wrong)}


def _time_limits(settings: Settings) -> tuple[float, float]:
    return float(settings.prover_limit), settings.long_time_limit


def _outputs(
    settings: Settings, inputs: Inputs, limits: tptp_limit.Limits
) -> list[tuple[Path, Callable[[], None], bool]]:
    tables, plots = settings.tables_dir, settings.plots_dir
    has_hybrid = bool(inputs.hybrids)
    has_prover = bool(inputs.provers)
    has_systems = bool(inputs.systems)
    has_portfolio = tptp_portfolio.available(inputs)
    times = _time_limits(settings)
    return [
        (
            tables / "tptp_dataset.tex",
            partial(tptp_tables.dataset_table, tables / "tptp_dataset.tex", inputs),
            True,
        ),
        (
            tables / "tptp_proof.tex",
            partial(
                tptp_tables.proof_table,
                tables / "tptp_proof.tex",
                inputs,
                limits,
                times,
            ),
            has_systems,
        ),
        (
            tables / "tptp_verdict.tex",
            partial(tptp_tables.verdict_table, tables / "tptp_verdict.tex", inputs, limits),
            bool(inputs.verdicts),
        ),
        (
            tables / "tptp_overlap.tex",
            partial(tptp_tables.overlap_table, tables / "tptp_overlap.tex", inputs, times[1]),
            has_hybrid and has_prover,
        ),
        (
            plots / "tptp_band_solve.dat",
            partial(tptp_plots.band_solve, plots / "tptp_band_solve.dat", inputs, times[1]),
            has_systems,
        ),
        (
            plots / "tptp_band_time.dat",
            partial(tptp_plots.band_time, plots / "tptp_band_time.dat", inputs, times[1]),
            has_hybrid and has_prover,
        ),
        (
            plots / "tptp_band_matrix.dat",
            partial(tptp_plots.band_matrix, plots / "tptp_band_matrix.dat", inputs, times[1]),
            has_systems,
        ),
        (
            plots / "tptp_limit_sweep.dat",
            partial(
                tptp_plots.limit_sweep, plots / "tptp_limit_sweep.dat", inputs, settings.limit_sweep
            ),
            any(inputs.sweep.values()),
        ),
        (
            plots / "tptp_attempts.dat",
            partial(
                tptp_plots.attempts_plot, plots / "tptp_attempts.dat", inputs, settings.max_attempts
            ),
            has_hybrid,
        ),
        (
            plots / "tptp_rejections.dat",
            partial(tptp_plots.rejections_plot, plots / "tptp_rejections.dat", inputs.hybrids),
            has_hybrid,
        ),
        (
            plots / "tptp_rejections_long.dat",
            partial(
                tptp_plots.rejections_plot,
                plots / "tptp_rejections_long.dat",
                limits.long_hybrids,
            ),
            bool(limits.long_hybrids),
        ),
        (
            plots / "tptp_limit.dat",
            partial(tptp_plots.limit_plot, plots / "tptp_limit.dat", limits),
            bool(limits.long_hybrids),
        ),
        (
            tables / "tptp_portfolio.tex",
            partial(tptp_portfolio.portfolio_table, tables / "tptp_portfolio.tex", inputs, times),
            has_portfolio,
        ),
        (
            tables / "tptp_first_bands.tex",
            partial(
                tptp_portfolio.first_bands_table, tables / "tptp_first_bands.tex", inputs, times
            ),
            has_portfolio,
        ),
        (
            plots / "tptp_portfolio_band.dat",
            partial(
                tptp_portfolio.portfolio_plot, plots / "tptp_portfolio_band.dat", inputs, times[1]
            ),
            has_portfolio,
        ),
    ]


def library_numbers(settings: Settings) -> dict[str, str]:
    if not settings.tptp_dir.exists():
        return {}
    funnel = library_funnel(settings)
    return {"tptpLibrary": str(funnel["problems"]), "tptpKnown": str(funnel["known"])}


def report_tptp(settings: Settings) -> dict[str, str]:
    full = load_inputs(settings)
    if full is None:
        print("note: no tptp formulas or stats, skipping tptp outputs")
        return {}
    inputs = full.comparison()
    limits = tptp_limit.load_limits(settings, inputs)
    for path, write, available in _outputs(settings, inputs, limits):
        if available:
            write()
        else:
            print(f"note: missing inputs for {path.name}, skipped")
    return {
        **dataset_numbers(inputs),
        **library_numbers(settings),
        **prover_numbers(inputs, settings.long_time_limit),
        **model_numbers(inputs, settings.long_time_limit),
        **soundness_numbers(
            [*full.hybrids.values(), *limits.long_hybrids.values()],
            {f["id"]: f["truth"] for f in inputs.formulas},
        ),
        **tptp_limit.limit_numbers(limits),
        **long_time_numbers(inputs, limits, settings.long_time_limit),
        "tptpRejectionsMax": tptp_plots.rejection_max(inputs.hybrids, limits.long_hybrids),
        **tptp_plots.band_matrix_numbers(inputs),
        **(
            tptp_portfolio.portfolio_numbers(inputs, _time_limits(settings))
            | tptp_portfolio.first_bands_numbers(inputs, settings.long_time_limit)
            if tptp_portfolio.available(inputs)
            else {}
        ),
    }
