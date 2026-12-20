import subprocess
from typing import TYPE_CHECKING

import pytest

from reas.checking import check_proof
from reas.checking.lean import build_file, find_lean
from reas.config import Settings
from reas.fol import parse
from reas.fol.lean import to_lean

if TYPE_CHECKING:
    from pathlib import Path

SMOKE = Settings.load().root / "lean" / "smoke_allowed.lean"


def statement(premises: list[str], conclusion: str, name: str = "t") -> str:
    return to_lean([parse(p) for p in premises], parse(conclusion), name)


def test_build_file_indents_the_block(chevrolet_premises: list[str]) -> None:
    text = build_file(statement(chevrolet_premises, "Van(astro)"), "```lean\nexact h2.right\n```")
    assert text.endswith(":= by\n  exact h2.right\n")


@pytest.mark.needs_lean
def test_lean_accepts_valid_proof(settings: Settings, chevrolet_premises: list[str]) -> None:
    stmt = statement(chevrolet_premises, "Van(astro)", "chev_ok")
    res = check_proof("test_chev_ok", stmt, "  exact h2.right", settings)
    assert res.ok, res.message


@pytest.mark.needs_lean
def test_lean_rejects_sorry_and_wrong_proofs(
    settings: Settings, chevrolet_premises: list[str]
) -> None:
    stmt = statement(chevrolet_premises, "Van(astro)", "chev_bad")
    assert not check_proof("test_chev_sorry", stmt, "  sorry", settings).ok
    wrong = check_proof("test_chev_wrong", stmt, "  exact h1", settings)
    assert not wrong.ok
    assert wrong.category == "type"
    assert not check_proof("test_chev_unsolved", stmt, "  intro h", settings).ok


@pytest.mark.needs_lean
def test_lean_checks_classical_proof_with_nonempty_domain(settings: Settings) -> None:
    stmt = to_lean([], parse("(∀x P(x)) → ∃x P(x)"), "nonempty")
    block = "  intro h\n  exact ⟨Classical.choice inferInstance, h _⟩"
    res = check_proof("test_nonempty", stmt, block, settings)
    assert res.ok, res.message


@pytest.mark.needs_lean
def test_allowed_tactics_compile() -> None:
    proc = subprocess.run(
        [find_lean(), str(SMOKE)], capture_output=True, text=True, timeout=120, check=False
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


@pytest.mark.needs_lean
def test_function_and_equality_statement_elaborates(tmp_path: Path) -> None:
    stmt = to_lean(
        [parse("∀x (f(f(x)) = x)", extended=True), parse("P(a) ∧ a ≠ g(a, b)", extended=True)],
        parse("∀x (f(f(f(x))) = f(x))", extended=True),
        "elab",
    )
    path = tmp_path / "elab.lean"
    path.write_text(build_file(stmt, "  sorry"))
    proc = subprocess.run(
        [find_lean(), str(path)], capture_output=True, text=True, timeout=120, check=False
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "declaration uses `sorry`" in proc.stdout
    assert "error" not in proc.stdout


@pytest.mark.needs_lean
@pytest.mark.parametrize(
    ("premises", "conclusion", "block"),
    [
        (["∀x (f(f(x)) = x)"], "∀x (f(f(f(x))) = f(x))", "  intro x\n  rw [h1 x]"),
        (["a = b", "P(a)"], "P(b)", "  subst h1\n  exact h2"),
        (["a = b", "f(a) = c"], "f(b) = c", "  exact (congrArg f_f h1.symm).trans h2"),
        (["a = b", "P(a)"], "P(b)", "  exact h1 ▸ h2"),
    ],
)
def test_lean_accepts_equality_proofs(
    settings: Settings, premises: list[str], conclusion: str, block: str
) -> None:
    stmt = to_lean(
        [parse(p, extended=True) for p in premises], parse(conclusion, extended=True), "eq_ok"
    )
    res = check_proof("test_eq_ok", stmt, block, settings)
    assert res.ok, res.message


@pytest.mark.needs_lean
def test_lean_rejects_wrong_equality_proof(settings: Settings) -> None:
    stmt = to_lean([parse("f(a) = b", extended=True)], parse("f(b) = a", extended=True), "eq_bad")
    assert not check_proof("test_eq_bad", stmt, "  rw [h1]", settings).ok
