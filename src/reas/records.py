from typing import TYPE_CHECKING, NotRequired, TypedDict, cast

from reas.jsonl import read_jsonl

if TYPE_CHECKING:
    from pathlib import Path

# The truth of a problem that nobody has settled, so no answer to it can be scored as wrong.
UNKNOWN_TRUTH = "unknown"


class FormulaRow(TypedDict):
    id: str
    story_id: NotRequired[int]
    suite: NotRequired[str]
    tptp_name: NotRequired[str]
    domain: NotRequired[str]
    rating: NotRequired[float]
    band: NotRequired[str]
    n_premises: NotRequired[int]
    n_atoms: NotRequired[int]
    hint: NotRequired[list[str]]
    dropped: NotRequired[str]
    premises_fol: list[str]
    conclusion_fol: str
    label: str
    kind: str
    truth: str
    lean_statement: str
    tptp: str
    ref_model_size: int | None
    model_finder: NotRequired[str]


class AttemptRow(TypedDict):
    id: str
    attempt: int
    claimed_verdict: str | None
    check_category: str
    check_message: str
    llm_seconds: float
    check_seconds: float
    input_tokens: int
    output_tokens: int
    cost_usd: float | None
    served_by: str | None
    finish_reason: str | None
    feedback: str
    reused: NotRequired[bool]
    accepted: bool | None
    reply: str
    reasoning: str | None
    soundness_violation: NotRequired[bool]


class AtpRow(TypedDict):
    id: str
    status: str
    verdict: str
    seconds: float
    correct: bool | None
    limit: float


class ExcludedRow(TypedDict):
    id: str
    label: str
    stage: str
    reason: str


class ExamineRecord(TypedDict):
    id: str
    label: str
    stage: str
    reason: NotRequired[str]
    tptp: NotRequired[str]
    lean_statement: NotRequired[str]
    status_seconds: NotRequired[float]
    ref_model_size: NotRequired[int | None]


class TptpExamineRecord(TypedDict):
    id: str
    label: str
    stage: str
    reason: NotRequired[str]
    row: NotRequired[FormulaRow]


class NearMissRecord(TypedDict):
    id: str
    status: str
    ref_model_size: int | None
    model_finder: NotRequired[str]
    limit: NotRequired[float]


def load_formulas(path: Path) -> list[FormulaRow]:
    return cast("list[FormulaRow]", read_jsonl(path))


def load_attempts(path: Path) -> list[AttemptRow]:
    return cast("list[AttemptRow]", read_jsonl(path))


def load_atp(path: Path) -> list[AtpRow]:
    return cast("list[AtpRow]", read_jsonl(path))


def load_examined(path: Path) -> list[ExamineRecord]:
    return cast("list[ExamineRecord]", read_jsonl(path))


def load_tptp_examined(path: Path) -> list[TptpExamineRecord]:
    return cast("list[TptpExamineRecord]", read_jsonl(path))


def load_near_miss(path: Path) -> list[NearMissRecord]:
    return cast("list[NearMissRecord]", read_jsonl(path))
