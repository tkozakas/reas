import re

VALID_STATUSES = {"Theorem", "ContradictoryAxioms"}
NOT_VALID_STATUSES = {"CounterSatisfiable"}
CONCLUSIVE = VALID_STATUSES | NOT_VALID_STATUSES
_SZS = re.compile(r"SZS status (\w+)")
_FMB_ELEMENT = re.compile(r"fmb_\$i_(\d+)")
_MACE4_EXIT = re.compile(r"exit \((\w+)\)")
_MACE4_SIZE = re.compile(r"interpretation\(\s*(\d+),")
MACE4_STATUSES = {"max_models": "CounterSatisfiable", "max_sec_no": "Timeout"}


def verdict_of(status: str) -> str:
    if status in VALID_STATUSES:
        return "valid"
    if status in NOT_VALID_STATUSES:
        return "not_valid"
    return "none"


def parse_status(out: str) -> str:
    m = _SZS.search(out)
    return m.group(1) if m else "Unknown"


def fmb_domain_size(stdout: str) -> int | None:
    sizes = [int(m) for m in _FMB_ELEMENT.findall(stdout)]
    return max(sizes) if sizes else None


def mace4_status(out: str) -> str:
    m = _MACE4_EXIT.search(out)
    return MACE4_STATUSES.get(m.group(1), "GaveUp") if m else "Unknown"


def mace4_domain_size(stdout: str) -> int | None:
    m = _MACE4_SIZE.search(stdout)
    return int(m.group(1)) if m else None
