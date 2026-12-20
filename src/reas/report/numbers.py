import json
import re
from typing import TYPE_CHECKING, Any

from reas.llm.client import MODELS
from reas.records import AttemptRow, FormulaRow
from reas.report.stats import AtpStats, rounded

if TYPE_CHECKING:
    from reas.config import Settings

type Runs = dict[str, dict[str, list[AttemptRow]]]

NUMBER_WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven"}
VERSION = re.compile(r"\d+(?:\.\d+)+")
VERDICT_ACCURACY_KEYS = ("Gemma", "Flash")


def _plain_pct(n: float, d: float) -> str:
    return f"{100 * n / d:.1f}" if d else ""


def dataset_numbers(stats: dict[str, Any], formulas: list[FormulaRow]) -> dict[str, str]:
    return {
        "nLoaded": str(stats["loaded"]),
        "nParsed": str(stats["parsed"]),
        "nDisagree": str(stats["disagree"]),
        "nConsistent": str(stats["consistent"]),
        "nSampled": str(stats["sampled"]),
        "nSampledValid": str(sum(1 for f in formulas if f["truth"] == "valid")),
    }


def prover_numbers(atp: dict[str, AtpStats]) -> dict[str, str]:
    return {
        f"{key}Median": rounded(s.median) if s.median is not None else "" for key, s in atp.items()
    }


def tool_numbers(settings: Settings) -> dict[str, str]:
    tools: dict[str, str] = {}
    if settings.tools_path.exists():
        tools = json.loads(settings.tools_path.read_text())
    out = {}
    for key in ("lean", "vampire", "eprover"):
        if key not in tools:
            print(f"warning: {key} missing from {settings.tools_path.name}")
        found = VERSION.search(tools.get(key, ""))
        out[f"{key}Version"] = found.group() if found else ""
    return out


def setting_numbers(settings: Settings) -> dict[str, str]:
    return {
        "proverLimit": str(settings.prover_limit),
        "checkTimeout": str(settings.check_timeout),
        "maxAttempts": NUMBER_WORDS.get(settings.max_attempts, str(settings.max_attempts)),
        "maxOutputTokens": str(settings.max_output_tokens),
        "tptpVersion": settings.tptp_version,
        "perBand": str(settings.per_band),
        "limitSweep": _join_words([f"{limit:g}" for limit in settings.limit_sweep]),
        "tptpLongTime": f"{settings.long_time_limit / 60:g}",
    }


def _join_words(items: list[str]) -> str:
    return f"{', '.join(items[:-1])} and {items[-1]}" if len(items) > 1 else "".join(items)


def verdict_numbers(verdict: Runs, truth: dict[str, str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for alias, runs in verdict.items():
        key = MODELS[alias].plot_key
        if key not in VERDICT_ACCURACY_KEYS:
            continue
        firsts = [(fid, lines[0]) for fid, lines in runs.items()]
        hits = sum(1 for fid, line in firsts if line["claimed_verdict"] == truth[fid])
        out[f"{key.lower()}VerdictAccuracy"] = _plain_pct(hits, len(firsts))
    return out
