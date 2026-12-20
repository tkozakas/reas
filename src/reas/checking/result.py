from dataclasses import dataclass


@dataclass
class CheckResult:
    ok: bool
    category: str
    message: str
    seconds: float
