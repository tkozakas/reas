from dataclasses import dataclass
from typing import TYPE_CHECKING

from reas.llm.client import MODELS
from reas.report.finetune import LIMIT_ALIAS, LIMIT_TAG, LIMIT_TOKENS
from reas.report.runs import check_soundness, load_run
from reas.report.tptp_data import (
    NAN,
    System,
    hybrid_system,
    share,
    truncated_share,
    verdict_system,
)

if TYPE_CHECKING:
    from reas.config import Settings
    from reas.report.runs import AttemptsById
    from reas.report.tptp_data import Inputs

# The untuned Flash is rerun on Fireworks Flex, so its longer-limit runs sit under another alias.
LONG_ALIAS = {"deepseek-v4.1-flash": LIMIT_ALIAS}


@dataclass(frozen=True)
class Cell:
    solved: float = NAN
    cut: float = NAN


@dataclass(frozen=True)
class Limits:
    short_tokens: int
    long_tokens: int
    rows: dict[str, tuple[Cell, Cell]]
    long_hybrids: dict[str, System]
    long_verdicts: dict[str, System]


def _cell(system: System | None) -> Cell:
    if system is None:
        return Cell()
    return Cell(solved=share(system), cut=truncated_share(system.attempts))


def _long_run(
    settings: Settings, alias: str, mode: str, truth: dict[str, str]
) -> AttemptsById | None:
    path = settings.runs_dir / f"{LONG_ALIAS.get(alias, alias)}_{mode}_{LIMIT_TAG}.jsonl"
    if not path.exists():
        return None
    by_id = load_run(path, truth)
    # The longer limit only counts once the rerun covers the whole problem set.
    if len(by_id) < len(truth):
        return None
    check_soundness({path.name: by_id}, truth)
    return by_id


def load_limits(settings: Settings, inputs: Inputs) -> Limits:
    truth = {f["id"]: f["truth"] for f in inputs.formulas}
    rows: dict[str, tuple[Cell, Cell]] = {}
    long_hybrids: dict[str, System] = {}
    long_verdicts: dict[str, System] = {}
    for alias in inputs.models:
        model = MODELS[alias]
        proof = _long_run(settings, alias, "hybrid", truth)
        verdict = _long_run(settings, alias, "verdict", truth)
        if proof is not None:
            long_hybrids[alias] = hybrid_system(model.plot_key, model.display, proof)
        if verdict is not None:
            long_verdicts[alias] = verdict_system(model.plot_key, model.display, verdict, truth)
        rows[alias] = (_cell(inputs.hybrids.get(alias)), _cell(long_hybrids.get(alias)))
    return Limits(settings.max_output_tokens, LIMIT_TOKENS, rows, long_hybrids, long_verdicts)


def limit_numbers(limits: Limits) -> dict[str, str]:
    return {
        "tptpLimitShortTokens": str(limits.short_tokens),
        "tptpLimitLongTokens": str(limits.long_tokens),
    }
