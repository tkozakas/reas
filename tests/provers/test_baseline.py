import stat
import time
from typing import TYPE_CHECKING

from reas.config import Settings
from reas.jsonl import read_jsonl, write_jsonl
from reas.provers import run_e
from reas.provers.baseline import run_atp, run_solver, sweep_limits
from reas.provers.runner import race_vampire, with_tptp_file
from reas.records import UNKNOWN_TRUTH

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    import pytest

    from reas.records import FormulaRow

SLOW_SCRIPT = '#!/bin/sh\n[ "$1" = "--version" ] && echo "fake 1.0" && exit 0\nexec sleep 30\n'
MARGIN = 1.0


def _install_slow_provers(directory: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("vampire", "eprover"):
        script = directory / name
        script.write_text(SLOW_SCRIPT)
        script.chmod(script.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{directory}:/bin:/usr/bin")


def test_sub_second_limit_stops_both_provers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_slow_provers(tmp_path, monkeypatch)
    with with_tptp_file("fof(c, conjecture, $true).\n") as path:
        for call in (race_vampire, run_e):
            start = time.monotonic()
            result = call(path, 0.3)
            elapsed = time.monotonic() - start
            assert result.status == "Timeout"
            assert 0.3 <= elapsed < 0.3 + MARGIN


def test_sweep_files_record_their_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, example_row: Callable[[str, str], FormulaRow]
) -> None:
    root = tmp_path / "root"
    _install_slow_provers(tmp_path, monkeypatch)
    settings = Settings.load(root=root, prover_limit=1, limit_sweep=(0.2, 0.5, 1.0, 1.5))
    write_jsonl(settings.formulas_path, [example_row("Van(astro)", "valid")])

    run_atp(settings, sweep=True)

    for solver in ("vampire", "eprover"):
        main = read_jsonl(settings.atp_dir / f"{solver}.jsonl")
        assert [r["limit"] for r in main] == [1]
        assert main[0]["status"] == "Timeout"
        for limit in (0.2, 0.5, 1.5):
            rows = read_jsonl(settings.atp_dir / "sweep" / f"{solver}_{limit:g}.jsonl")
            assert [r["limit"] for r in rows] == [limit]
            assert rows[0]["seconds"] < limit + MARGIN
    assert not (settings.atp_dir / "sweep" / "vampire_1.jsonl").exists()


def test_sweep_limits_run_every_listed_limit_once() -> None:
    settings = Settings.load(prover_limit=10, limit_sweep=(1.0, 10.0, 30.0))
    assert sweep_limits(settings, sweep=True) == [1.0, 10.0, 30.0]
    assert sweep_limits(settings, sweep=False) == [10.0]


def test_answer_to_an_unsettled_problem_is_not_scored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, example_row: Callable[[str, str], FormulaRow]
) -> None:
    script = tmp_path / "eprover"
    script.write_text('#!/bin/sh\necho "# SZS status Theorem"\n')
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{tmp_path}:/bin:/usr/bin")
    settings = Settings.load(root=tmp_path / "root", prover_limit=5)
    row: FormulaRow = {**example_row("Van(astro)", "valid"), "truth": UNKNOWN_TRUTH}

    result = run_solver(settings, "eprover", [row], 5.0)[0]

    assert (result["verdict"], result["correct"]) == ("valid", None)
