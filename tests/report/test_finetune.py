import json
from typing import TYPE_CHECKING

from reas.jsonl import write_jsonl
from reas.report.finetune import (
    CANDIDATE,
    LIMIT_ALIAS,
    LIMIT_TAG,
    PLAN,
    TUNED,
    finetune_numbers,
)

if TYPE_CHECKING:
    from reas.config import Settings


def _attempt(fid: str, attempt: int, *, accepted: bool, reasoning: str | None) -> dict[str, object]:
    return {"id": fid, "attempt": attempt, "accepted": accepted, "reasoning": reasoning}


def test_missing_sources_give_no_macros(settings: Settings) -> None:
    assert finetune_numbers(settings) == {}


def test_run_and_plan_numbers(settings: Settings) -> None:
    train = settings.for_suite("train")
    train.runs_dir.mkdir(parents=True)
    write_jsonl(
        train.formulas_path,
        [{"id": fid, "band": "0.1", "truth": "valid"} for fid in ("a", "b", "c", "d")],
    )
    write_jsonl(
        train.runs_dir / f"{CANDIDATE}_hybrid.jsonl",
        [
            _attempt("a", 1, accepted=False, reasoning="r"),
            _attempt("a", 2, accepted=True, reasoning="r"),
            _attempt("b", 1, accepted=True, reasoning=None),
            _attempt("c", 1, accepted=False, reasoning="r"),
            _attempt("gone", 1, accepted=True, reasoning="r"),
        ],
    )
    write_jsonl(
        train.runs_dir / "deepseek-v4.1-flash-flex_hybrid.jsonl",
        [_attempt("d", 1, accepted=True, reasoning="r")],
    )
    plan = settings.root.joinpath(*PLAN)
    plan.parent.mkdir(parents=True)
    plan.write_text(
        json.dumps(
            {
                "epochs": 2,
                "batch_size": 8,
                "lora_rank": 32,
                "learning_rate": 1e-4,
            }
        )
    )
    out = finetune_numbers(settings)
    assert out["ftAnswered"] == "4"
    assert out["ftExamples"] == "2"
    assert out["ftExamplesPercent"] == "50.0"
    assert out["ftLearningRate"] == "0.0001"


def _proof(
    fid: str, attempt: int, *, accepted: bool, tokens: int, cut: bool = False
) -> dict[str, object]:
    return {
        "id": fid,
        "attempt": attempt,
        "accepted": accepted,
        "output_tokens": tokens,
        "finish_reason": "length" if cut else "stop",
        "check_category": "ok" if accepted else "truncated" if cut else "unsolved",
        "llm_seconds": 1.0,
        "check_seconds": 0.0,
        "cost_usd": None,
    }


def _verdict(fid: str, claimed: str) -> dict[str, object]:
    return {
        "id": fid,
        "attempt": 1,
        "claimed_verdict": claimed,
        "llm_seconds": 1.0,
        "check_seconds": 0.0,
        "cost_usd": None,
    }


def test_comparison_counts_gains_and_accepted_proof_tokens(settings: Settings) -> None:
    tptp = settings.for_suite("tptp")
    tptp.runs_dir.mkdir(parents=True)
    write_jsonl(
        tptp.formulas_path,
        [{"id": fid, "truth": "valid", "band": "0.5"} for fid in ("a", "b")],
    )
    proofs = {
        CANDIDATE: [
            _proof("a", 1, accepted=False, tokens=16000, cut=True),
            _proof("a", 2, accepted=True, tokens=900),
            _proof("b", 1, accepted=False, tokens=16000, cut=True),
            _proof("old", 1, accepted=True, tokens=10),
        ],
        TUNED: [
            _proof("a", 1, accepted=False, tokens=16000, cut=True),
            _proof("b", 1, accepted=True, tokens=300),
        ],
    }
    for alias, tag in ((CANDIDATE, ""), (TUNED, ""), (LIMIT_ALIAS, f"_{LIMIT_TAG}")):
        write_jsonl(
            tptp.runs_dir / f"{alias}_hybrid{tag}.jsonl", proofs.get(alias, proofs[CANDIDATE])
        )
        write_jsonl(
            tptp.runs_dir / f"{alias}_verdict{tag}.jsonl",
            [_verdict("a", "valid"), _verdict("b", "not_valid")],
        )
    out = finetune_numbers(settings)
    assert out["ftBaseProof"] == "1"
    assert out["ftBaseTokens"] == "900"
    assert out["ftBaseCut"] == "66.7"
    assert out["ftTunedTokens"] == "300"
    assert out["ftBaseVerdict"] == "50.0"
    assert (out["ftGained"], out["ftLost"]) == ("1", "1")
