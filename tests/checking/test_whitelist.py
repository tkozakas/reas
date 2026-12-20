import pytest

from reas.checking import check_whitelist


@pytest.mark.parametrize(
    "block",
    ["  simp", "  exact sorry", "  omega", "  aesop", "  decide!", "  rw? [h]", "  rw?", ""],
)
def test_forbidden_word_rejected(block: str) -> None:
    assert check_whitelist(block) is not None


@pytest.mark.parametrize(
    "block",
    [
        "  intro h\n  exact h",
        "```lean\n  intro h\n  exact h\n```",
        "  intro x\n  rw [h1]\n  subst h2\n  exact Eq.symm h3",
        "  cases h with\n  | inl a => exact Or.inr a\n  | inr b => exact Or.inl b",
    ],
)
def test_allowed_block_accepted(block: str) -> None:
    assert check_whitelist(block) is None


def test_continuation_lines_are_not_tactic_heads() -> None:
    cases = "  cases h with\n  | inl a =>\n    exact Or.inr a\n  | inr b =>\n    exact Or.inl b"
    calc = "  calc a = b := by exact h1\n    _ = c := by exact h2"
    assert check_whitelist(cases) is None
    assert check_whitelist(calc) is None


def test_unknown_tactic_head_rejected() -> None:
    message = check_whitelist("  intro h\n  frobnicate h")
    assert message is not None
    assert "frobnicate" in message


def test_rw_is_allowed_but_rw_question_mark_is_not() -> None:
    assert check_whitelist("  rw [h1] at h2") is None
    assert check_whitelist("  rw [h1]\n  rw? ") is not None
    assert check_whitelist("  rw? [h1]") is not None
