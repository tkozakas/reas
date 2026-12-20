from typing import TYPE_CHECKING, Any

import pytest

from reas.checking import check_countermodel
from reas.fol import Formula, parse

if TYPE_CHECKING:
    from reas.config import Settings

MODEL: dict[str, Any] = {
    "domain": ["a", "b"],
    "constants": {"k_luminaAPV": "a", "k_astro": "b"},
    "predicates": {"Chevrolet": [["a"], ["b"]], "Van": [["b"]], "Car": [["a"]]},
}


def check(model: Any, premises: list[Formula], conclusion: Formula, settings: Settings) -> Any:
    return check_countermodel(model, premises, conclusion, "t", settings)


@pytest.mark.needs_lean
def test_lean_accepts_countermodel_and_names_the_failed_part(
    settings: Settings, chevrolet_premises: list[str]
) -> None:
    ps = [parse(p) for p in chevrolet_premises]
    assert check(MODEL, ps, parse("Van(luminaAPV)"), settings).ok
    true_conclusion = check(MODEL, ps, parse("Car(luminaAPV)"), settings)
    assert true_conclusion.category == "not_falsified"
    assert "conclusion is true" in true_conclusion.message
    no_chevrolet = {**MODEL, "predicates": {**MODEL["predicates"], "Chevrolet": [["b"]]}}
    broken = check(no_chevrolet, ps, parse("Van(luminaAPV)"), settings)
    assert broken.category == "not_falsified"
    assert "hypothesis h1" in broken.message


def test_schema_errors_are_reported_before_lean(
    settings: Settings, chevrolet_premises: list[str]
) -> None:
    ps = [parse(p) for p in chevrolet_premises]
    conclusion = parse("Van(luminaAPV)")
    bad = {**MODEL, "predicates": {"Chevrolet": [["a"]], "Van": [["c"]], "Car": []}}
    assert check(bad, ps, conclusion, settings).category == "schema"
    assert check("nope", ps, conclusion, settings).category == "schema"


@pytest.mark.needs_lean
@pytest.mark.parametrize(
    ("premise", "conclusion", "predicates", "ok"),
    [
        ("∃x P(x)", "∀x P(x)", {"P": [["a"]]}, True),
        ("∀x Q(x)", "∃x P(x)", {"P": [], "Q": [["a"], ["b"]]}, True),
        ("∀x Q(x)", "∃x P(x)", {"P": [], "Q": [["a"]]}, False),
        ("P ⊕ Q", "P", {"P": [], "Q": [[]]}, True),
        ("P ⊕ Q", "Q", {"P": [], "Q": [[]]}, False),
    ],
)
def test_quantifiers_and_xor_follow_the_finite_domain(
    settings: Settings, premise: str, conclusion: str, predicates: dict[str, Any], *, ok: bool
) -> None:
    model = {"domain": ["a", "b"], "constants": {}, "predicates": predicates}
    assert check(model, [parse(premise)], parse(conclusion), settings).ok is ok


FUNC_MODEL: dict[str, Any] = {
    "domain": ["a", "b"],
    "constants": {"k_c": "a"},
    "predicates": {"P": [["a"]]},
    "functions": {"f_next": [[["a"], "b"], [["b"], "a"]]},
}
FUNC_PREMISES = ["P(c)", "∀x (next(next(x)) = x)"]


def func_premises() -> list[Formula]:
    return [parse(p, extended=True) for p in FUNC_PREMISES]


@pytest.mark.needs_lean
def test_function_tables_and_equality_are_checked_by_lean(settings: Settings) -> None:
    conclusion = parse("P(next(c))", extended=True)
    assert check(FUNC_MODEL, func_premises(), conclusion, settings).ok
    constant = {**FUNC_MODEL, "functions": {"f_next": [[["a"], "a"], [["b"], "a"]]}}
    res = check(constant, func_premises(), conclusion, settings)
    assert res.category == "not_falsified"
    assert "hypothesis h2" in res.message


def test_partial_function_table_is_rejected(settings: Settings) -> None:
    model = {**FUNC_MODEL, "functions": {"f_next": [[["a"], "b"]]}}
    res = check(model, func_premises(), parse("P(next(c))", extended=True), settings)
    assert res.category == "schema"
    assert "partial" in res.message


@pytest.mark.parametrize(
    ("functions", "fragment"),
    [
        ({"f_next": [[["a"], "z"], [["b"], "a"]]}, "not in the domain"),
        ({"f_next": [[["q"], "a"], [["b"], "a"]]}, "not in the domain"),
        ({"f_next": [[["a"], "b"], [["a"], "a"], [["b"], "a"]]}, "two values"),
        ({"f_next": [[["a", "b"], "a"], [["b"], "a"]]}, "arity 1"),
        ({"f_next": [["a", "b"], [["b"], "a"]]}, "[[arguments], value]"),
        ({"f_next": "a"}, "list"),
        ({}, "not interpreted"),
        ({"f_next": [[["a"], "b"], [["b"], "a"]], "f_other": []}, "Unknown function"),
    ],
)
def test_ill_typed_function_tables_are_rejected(
    settings: Settings, functions: dict[str, Any], fragment: str
) -> None:
    model = {**FUNC_MODEL, "functions": functions}
    res = check(model, func_premises(), parse("P(next(c))", extended=True), settings)
    assert res.category == "schema"
    assert fragment in res.message


def test_missing_functions_key_is_rejected_only_when_the_statement_has_functions(
    settings: Settings,
) -> None:
    model = {k: v for k, v in FUNC_MODEL.items() if k != "functions"}
    res = check(model, func_premises(), parse("P(c)", extended=True), settings)
    assert res.category == "schema"
    assert "f_next" in res.message


@pytest.mark.needs_lean
def test_binary_function_table_must_cover_every_pair(settings: Settings) -> None:
    premises = [parse("∀x ∀y (op(x, y) = op(y, x))", extended=True)]
    conclusion = parse("op(a, a) = b", extended=True)
    table = [[["p", "p"], "p"], [["p", "q"], "q"], [["q", "p"], "q"]]
    model: dict[str, Any] = {
        "domain": ["p", "q"],
        "constants": {"k_a": "p", "k_b": "q"},
        "predicates": {},
        "functions": {"f_op": table},
    }
    assert "partial" in check(model, premises, conclusion, settings).message
    model["functions"]["f_op"] = [*table, [["q", "q"], "q"]]
    assert check(model, premises, conclusion, settings).ok
