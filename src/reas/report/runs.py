from collections import defaultdict
from typing import TYPE_CHECKING

from reas.records import AttemptRow, load_attempts

if TYPE_CHECKING:
    from collections.abc import Collection
    from pathlib import Path

type AttemptsById = dict[str, list[AttemptRow]]

CATEGORIES = (
    "json",
    "truncated",
    "whitelist",
    "syntax",
    "unsolved",
    "type",
    "timeout",
    "schema",
    "not_falsified",
)
PROVERS = (("vampire", "Vampire"), ("eprover", "E"))


def load_run(path: Path, ids: Collection[str] | None = None) -> AttemptsById:
    by_id: AttemptsById = defaultdict(list)
    for line in load_attempts(path):
        if ids is None or line["id"] in ids:
            by_id[line["id"]].append(line)
    for lines in by_id.values():
        lines.sort(key=lambda line: line["attempt"])
    return dict(by_id)


def check_soundness(runs: dict[str, AttemptsById], truth: dict[str, str]) -> None:
    bad = [
        (name, fid)
        for name, by_id in runs.items()
        for fid, lines in by_id.items()
        for line in lines
        if line["accepted"] and line["claimed_verdict"] != truth[fid]
    ]
    if bad:
        raise SystemExit(
            "SOUNDNESS VIOLATION: verified answers disagree with the formula truth: "
            f"{bad[:10]} ({len(bad)} total)"
        )
