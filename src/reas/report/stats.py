import statistics
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from reas.records import AtpRow

KINDS = ("entailed", "refuted", "open")
WHOLE_FROM = 10


@dataclass(frozen=True)
class AtpStats:
    solved: int
    correct: int
    median: float | None


def pct(n: float, d: float) -> str:
    return f"{100 * n / d:.1f}\\%" if d else "n/a"


def num(x: float | None, digits: int = 1) -> str:
    return "n/a" if x is None else f"{x:.{digits}f}"


def rounded(x: float) -> str:
    return f"{x:.0f}" if abs(x) >= WHOLE_FROM else f"{x:.2f}"


def median(xs: list[float]) -> float | None:
    return statistics.median(xs) if xs else None


def atp_stats(rows: list[AtpRow]) -> AtpStats:
    solved = [r for r in rows if r["verdict"] != "none"]
    return AtpStats(
        solved=len(solved),
        correct=sum(1 for r in solved if r["correct"]),
        median=median([r["seconds"] for r in solved]),
    )
