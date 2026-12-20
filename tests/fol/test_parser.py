import pytest

from reas.fol import (
    Const,
    Eq,
    Func,
    Not,
    UnsupportedFormulaError,
    Var,
    functions,
    parse,
    signature,
)


def test_equality_is_unsupported() -> None:
    with pytest.raises(UnsupportedFormulaError):
        parse("∃x ∃y (P(x) ∧ ¬(x=y))")


def test_ascii_aliases_and_precedence() -> None:
    assert parse("forall x (P(x) -> Q(x) xor R(x))") == parse("∀x (P(x) → (Q(x) ⊕ R(x)))")


def test_arity_clash_is_unsupported() -> None:
    with pytest.raises(UnsupportedFormulaError):
        signature([parse("P(a)"), parse("P(a, b)")])


def test_free_variable_is_unsupported() -> None:
    with pytest.raises(UnsupportedFormulaError):
        parse("P(x)")


@pytest.mark.parametrize(
    ("text", "reason"),
    [("a = b", "unsupported character '='"), ("P(f(a))", "function application")],
)
def test_default_mode_rejects_extensions_with_stable_reasons(text: str, reason: str) -> None:
    with pytest.raises(UnsupportedFormulaError, match=reason):
        parse(text)


def test_extended_parses_functions_and_equality() -> None:
    f = parse("∀x (f(x, a) = g(x) ∧ x ≠ a)", extended=True)
    assert "Eq(left=Func(name='f'" in repr(f)
    assert signature([f]) == ({}, ["a"])
    assert functions([f]) == {"f": 2, "g": 1}


def test_extended_inequality_is_negated_equality() -> None:
    assert parse("a ≠ b", extended=True) == Not(Eq(Const("a"), Const("b")))
    assert parse("¬(a = b)", extended=True) == Not(Eq(Const("a"), Const("b")))


def test_extended_keeps_predicates_and_nested_terms() -> None:
    f = parse("∃x P(f(g(x)), c)", extended=True)
    assert f.f.args == (Func("f", (Func("g", (Var("x"),)),)), Const("c"))  # type: ignore[union-attr]


@pytest.mark.parametrize(
    "text",
    ["P(f(y))", "f(a) = y", "P(f(a)", "x(a) = b", "∀x (x(a) = b)", "f(a) =", "= a"],
)
def test_extended_rejects_malformed_terms(text: str) -> None:
    with pytest.raises(UnsupportedFormulaError):
        parse(text, extended=True)


def test_function_arity_clash_is_unsupported() -> None:
    with pytest.raises(UnsupportedFormulaError, match="two arities"):
        signature([parse("f(a) = f(a, b)", extended=True)])
