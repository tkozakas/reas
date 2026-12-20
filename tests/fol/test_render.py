import pytest

from reas.fol import (
    Const,
    Exists,
    Forall,
    Formula,
    Func,
    Pred,
    UnsupportedFormulaError,
    Var,
    parse,
    render_fol,
)
from reas.fol.lean import to_lean
from reas.fol.tptp import to_tptp
from reas.provers import race_vampire, verdict_of, with_tptp_file

GOLDEN_LEAN = """open Classical

theorem thm_astro_van (U : Type) [Nonempty U]
    (Car Chevrolet Van : U → Prop)
    (k_astro k_luminaAPV : U)
    (h1 : Chevrolet k_luminaAPV)
    (h2 : ((Chevrolet k_astro) ∧ (Van k_astro)))
    (h3 : (∀ x : U, ((Chevrolet x) → ((((Car x) ∧ ¬ (Van x)) ∨ (¬ (Car x) ∧ (Van x))))))) :
    Van k_astro := by
<PROOF>
"""
FUNC_PREMISES = ["∀x (f(f(x)) = x)", "P(a) ∧ a ≠ g(a, b)"]
FUNC_CONCLUSION = "∀x (f(f(f(x))) = f(x))"
GOLDEN_FUNC_LEAN = """open Classical

theorem thm_t (U : Type) [Nonempty U]
    (P : U → Prop)
    (f_f : U → U)
    (f_g : U → U → U)
    (k_a k_b : U)
    (h1 : (∀ x : U, (f_f (f_f x)) = x))
    (h2 : ((P k_a) ∧ (¬ (k_a = (f_g k_a k_b))))) :
    (∀ x : U, (f_f (f_f (f_f x))) = (f_f x)) := by
<PROOF>
"""
GOLDEN_FUNC_TPTP = """% t
fof(h1, axiom, (! [V_x] : (f_f(f_f(V_x)) = V_x))).
fof(h2, axiom, ((p_P(c_a)) & ((c_a != f_g(c_a,c_b))))).
fof(c, conjecture, (! [V_x] : (f_f(f_f(f_f(V_x))) = f_f(V_x)))).
"""
ROUND_TRIP = [
    "P",
    "¬P(a)",
    "a = b",
    "a ≠ b",
    "¬¬(a = b)",
    "∃x1 (f(g(a), x1) = h(a))",
    "∀x ∃y (f(x, y) ≠ g(f(x, x)))",
    "∀x (P(f(x)) → ∃y (Q(x, f(f(y))) ⊕ y = x))",
    "(P(a) ∧ Q(a)) ∨ (R(a) ↔ S(a))",
    "((P ↔ Q) ↔ R) → (P → (Q → R))",
    "¬∀x (P(x) ∧ ¬∃y (R(x, y)))",
    "∀x (∀y (x = y)) ∧ Q(a)",
    "P(a) ⊕ Q(a) ⊕ R(a)",
]
GOLDEN_TPTP = """% astro_van
fof(h1, axiom, p_Chevrolet(c_luminaAPV)).
fof(h2, axiom, ((p_Chevrolet(c_astro)) & (p_Van(c_astro)))).
fof(h3, axiom, (! [V_x] : ((p_Chevrolet(V_x)) => (((p_Car(V_x)) <~> (p_Van(V_x))))))).
fof(c, conjecture, p_Van(c_astro)).
"""


@pytest.mark.parametrize(
    "conclusion",
    ["Van(astro)", "Car(astro)", "Van(luminaAPV)", "¬Van(astro)"],
)
def test_renderers_accept_folio_examples(chevrolet_premises: list[str], conclusion: str) -> None:
    ps = [parse(p) for p in chevrolet_premises]
    c = parse(conclusion)
    assert "<PROOF>" in to_lean(ps, c, "t")
    assert "fof(c, conjecture" in to_tptp(ps, c, "t")


def test_renderers_accept_zelda(zelda_premises: list[str]) -> None:
    ps = [parse(p) for p in zelda_premises]
    for conclusion in ("Top10(zelda)", "¬Top10(zelda)", "JapaneseMade(fifa22)"):
        c = parse(conclusion)
        assert "<PROOF>" in to_lean(ps, c, "t")
        assert "fof(c, conjecture" in to_tptp(ps, c, "t")


def test_lean_rendering_matches_golden(
    chevrolet_premises: list[str], chevrolet_conclusion: str
) -> None:
    ps = [parse(p) for p in chevrolet_premises]
    assert to_lean(ps, parse(chevrolet_conclusion), "astro_van") == GOLDEN_LEAN


def test_tptp_rendering_matches_golden(
    chevrolet_premises: list[str], chevrolet_conclusion: str
) -> None:
    ps = [parse(p) for p in chevrolet_premises]
    assert to_tptp(ps, parse(chevrolet_conclusion), "astro_van") == GOLDEN_TPTP


def test_lean_rendering_of_functions_and_equality_matches_golden() -> None:
    ps = [parse(p, extended=True) for p in FUNC_PREMISES]
    assert to_lean(ps, parse(FUNC_CONCLUSION, extended=True), "t") == GOLDEN_FUNC_LEAN


def test_tptp_rendering_of_functions_and_equality_matches_golden() -> None:
    ps = [parse(p, extended=True) for p in FUNC_PREMISES]
    assert to_tptp(ps, parse(FUNC_CONCLUSION, extended=True), "t") == GOLDEN_FUNC_TPTP


@pytest.mark.parametrize("text", ROUND_TRIP)
def test_render_fol_round_trips(text: str) -> None:
    f = parse(text, extended=True)
    assert parse(render_fol(f), extended=True) == f


def test_render_fol_round_trips_ascii_input() -> None:
    f = parse("forall x (P(x) -> exists y (f(x) = y & ~Q(y)))", extended=True)
    assert render_fol(f) == "∀x ((P(x) → ∃y ((f(x) = y ∧ ¬Q(y)))))"
    assert parse(render_fol(f), extended=True) == f


@pytest.mark.parametrize(
    "formula",
    [
        Forall("X1", Pred("P", (Var("X1"),))),
        Forall("a", Pred("P", (Var("a"),))),
        Pred("P", (Var("x"),)),
        Pred("P", (Const("x1"),)),
        Pred("P", (Const("forall"),)),
        Pred("1P", ()),
        Exists("x", Pred("P", (Const("y"),))),
    ],
)
def test_render_fol_rejects_names_that_would_not_round_trip(formula: Formula) -> None:
    with pytest.raises(UnsupportedFormulaError):
        render_fol(formula)


def test_render_fol_rejects_function_named_like_a_variable() -> None:
    f = parse("P(f(a))", extended=True)
    assert render_fol(f) == "P(f(a))"
    bad = Pred("P", (Func("x1", (Const("a"),)),))
    with pytest.raises(UnsupportedFormulaError):
        render_fol(bad)


@pytest.mark.needs_vampire
def test_vampire_decides_rendered_equality_problems() -> None:
    ps = [parse(p, extended=True) for p in FUNC_PREMISES]
    valid = to_tptp(ps[:1], parse(FUNC_CONCLUSION, extended=True), "eq_valid")
    not_valid = to_tptp(ps, parse("a = b", extended=True), "eq_not_valid")
    with with_tptp_file(valid) as path:
        assert verdict_of(race_vampire(path, 10).status) == "valid"
    with with_tptp_file(not_valid) as path:
        assert verdict_of(race_vampire(path, 10).status) == "not_valid"
