import stat
from typing import TYPE_CHECKING

import pytest

from reas.fol import parse
from reas.fol.tptp import to_tptp
from reas.provers import race_vampire, run_e, with_tptp_file

if TYPE_CHECKING:
    from pathlib import Path

LIMIT = 20


def _tptp(premises: list[str], conclusion: str) -> str:
    return to_tptp([parse(p) for p in premises], parse(conclusion), "t")


def test_with_tptp_file_removes_the_file() -> None:
    with with_tptp_file("fof(c, conjecture, $true).\n") as path:
        assert path.read_text().startswith("fof")
    assert not path.exists()


def test_e_memory_limit_comes_from_the_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    script = tmp_path / "eprover"
    script.write_text('#!/bin/sh\necho "$@"\n')
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{tmp_path}:/bin:/usr/bin")

    with with_tptp_file("fof(c, conjecture, $true).\n") as path:
        monkeypatch.setenv("REAS_E_MEMORY_MB", "12000")
        assert "--memory-limit=12000" in run_e(path, 5.0).stdout.split()
        monkeypatch.delenv("REAS_E_MEMORY_MB")
        assert "--memory-limit" not in run_e(path, 5.0).stdout


@pytest.mark.needs_vampire
def test_vampire_proves_and_refutes(chevrolet_premises: list[str]) -> None:
    with with_tptp_file(_tptp(chevrolet_premises, "Van(astro)")) as path:
        assert race_vampire(path, LIMIT).status == "Theorem"
    with with_tptp_file(_tptp(chevrolet_premises, "Van(luminaAPV)")) as path:
        assert race_vampire(path, LIMIT).status == "CounterSatisfiable"


@pytest.mark.needs_eprover
def test_eprover_proves(chevrolet_premises: list[str]) -> None:
    with with_tptp_file(_tptp(chevrolet_premises, "Van(astro)")) as path:
        assert run_e(path, LIMIT).status == "Theorem"
