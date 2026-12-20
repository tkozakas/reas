from typing import TYPE_CHECKING

import pytest

from reas.fol import (
    And,
    Const,
    Eq,
    Exists,
    Forall,
    Func,
    Iff,
    Implies,
    Not,
    Or,
    Pred,
    UnsupportedFormulaError,
    Var,
    Xor,
    parse,
    render_fol,
)
from reas.fol.tptp_reader import read_problem_text

if TYPE_CHECKING:
    from pathlib import Path

AXIOMS = """\
% comment line
fof(ax_one, axiom, ! [X] : (p(X) => q(X))).
fof(ax_two, axiom, r(a)).
/* block
   comment */
fof(ax_three, axiom, s(b)).
"""


@pytest.fixture
def tptp_dir(tmp_path: Path) -> Path:
    (tmp_path / "Axioms").mkdir()
    (tmp_path / "Axioms" / "T.ax").write_text(AXIOMS)
    return tmp_path


def read(text: str, tptp_dir: Path) -> tuple[list[object], object]:
    problem = read_problem_text(text, "P", tptp_dir)
    return list(problem.premises), problem.conjecture


def test_include_quantifiers_and_connectives(tptp_dir: Path) -> None:
    text = """\
include('Axioms/T.ax').
fof(more, axiom, ! [X,Y] : ((f(X,Y) = g(X)) <= (p(X) <~> ~ q(Y)))).
fof(goal, conjecture, ? [Z] : (r(Z) & Z != a)).
"""
    premises, conjecture = read(text, tptp_dir)
    assert premises[:3] == [
        Forall("x1", Implies(Pred("p", (Var("x1"),)), Pred("q", (Var("x1"),)))),
        Pred("r", (Const("a"),)),
        Pred("s", (Const("b"),)),
    ]
    px, qy = Pred("p", (Var("x1"),)), Pred("q", (Var("x2"),))
    equality = Eq(Func("f", (Var("x1"), Var("x2"))), Func("g", (Var("x1"),)))
    assert premises[3] == Forall("x1", Forall("x2", Implies(Xor(px, Not(qy)), equality)))
    assert conjecture == Exists("x1", And(Pred("r", (Var("x1"),)), Not(Eq(Var("x1"), Const("a")))))


def test_include_with_name_selection(tptp_dir: Path) -> None:
    text = "include('Axioms/T.ax', [ax_two, ax_three]).\nfof(c, conjecture, r(a))."
    premises, _ = read(text, tptp_dir)
    assert premises == [Pred("r", (Const("a"),)), Pred("s", (Const("b"),))]


def test_nand_nor_and_left_arrow(tptp_dir: Path) -> None:
    text = "fof(c, conjecture, ((a ~| b) <=> (c ~& d)) & (e <= f))."
    _, conjecture = read(text, tptp_dir)
    assert conjecture == And(
        Iff(
            Not(Or(Pred("a", ()), Pred("b", ()))),
            Not(And(Pred("c", ()), Pred("d", ()))),
        ),
        Implies(Pred("f", ()), Pred("e", ())),
    )


def test_shadowed_binder_gets_a_fresh_name(tptp_dir: Path) -> None:
    text = "fof(c, conjecture, ! [X] : (p(X) & ? [X] : q(X)))."
    _, conjecture = read(text, tptp_dir)
    assert conjecture == Forall(
        "x1",
        And(Pred("p", (Var("x1"),)), Exists("x2", Pred("q", (Var("x2"),)))),
    )


def test_quantifier_body_is_the_next_unitary_formula(tptp_dir: Path) -> None:
    _, conjecture = read("fof(c, conjecture, (! [X] : p(X)) & q).", tptp_dir)
    assert conjecture == And(Forall("x1", Pred("p", (Var("x1"),))), Pred("q", ()))


def test_symbols_that_collide_with_variables_are_renamed(tptp_dir: Path) -> None:
    text = "fof(a, axiom, p(x1, x_, 'Odd name')).\nfof(c, conjecture, forall(x1))."
    premises, conjecture = read(text, tptp_dir)
    assert premises == [Pred("p", (Const("x1_"), Const("x_"), Const("Odd_name")))]
    assert conjecture == Pred("forall_", (Const("x1_"),))


def test_renaming_avoids_existing_names(tptp_dir: Path) -> None:
    premises, _ = read("fof(a, axiom, p(x, x_)).\nfof(c, conjecture, q).", tptp_dir)
    assert premises == [Pred("p", (Const("x__"), Const("x_")))]


def test_quoted_names_that_are_plain_stay(tptp_dir: Path) -> None:
    premises, _ = read("fof('an axiom', axiom, 'p'(a)).\nfof(c, conjecture, q).", tptp_dir)
    assert premises == [Pred("p", (Const("a"),))]


def test_problem_renders_and_parses_back(tptp_dir: Path) -> None:
    text = "fof(a, axiom, ! [X] : ? [Y] : (f(X) = Y & p(Y))).\nfof(c, conjecture, p(f(c)))."
    problem = read_problem_text(text, "P", tptp_dir)
    for f in [*problem.premises, problem.conjecture]:
        assert parse(render_fol(f), extended=True) == f


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("fof(c, conjecture, $true).", "unsupported symbol"),
        ("fof(a, axiom, p($false)).\nfof(c, conjecture, q).", "unsupported symbol"),
        ("fof(c, conjecture, p($sum(a, b))).", "unsupported symbol"),
        ("cnf(a, axiom, p).", "unsupported language"),
        ("tff(a, axiom, p).", "unsupported language"),
        ("fof(n, negated_conjecture, p).\nfof(c, conjecture, q).", "negated_conjecture"),
        ("fof(a, axiom, p).", "0 conjectures"),
        ("fof(a, conjecture, p).\nfof(b, conjecture, q).", "2 conjectures"),
        ("fof(a, axiom, p(f)).\nfof(b, axiom, f(a)).\nfof(c, conjecture, q).", "function and"),
        ("fof(a, axiom, p(a)).\nfof(b, axiom, p(a, a)).\nfof(c, conjecture, q).", "two arities"),
        ("fof(a, axiom, f(a, b) = f(a)).\nfof(c, conjecture, q).", "two arities"),
        ("fof(c, conjecture, p(X)).", "unbound variable"),
        ("fof(c, conjecture, a & b | c).", "mixed connectives"),
        ("include('Axioms/Missing.ax').\nfof(c, conjecture, q).", "missing include"),
    ],
)
def test_outside_the_fragment_is_rejected(text: str, reason: str, tptp_dir: Path) -> None:
    with pytest.raises(UnsupportedFormulaError, match=reason):
        read_problem_text(text, "P", tptp_dir)


def test_unselected_formulas_are_not_parsed(tptp_dir: Path) -> None:
    (tptp_dir / "Axioms" / "U.ax").write_text("fof(bad, axiom, $true).\nfof(good, axiom, p(a)).\n")
    premises, _ = read("include('Axioms/U.ax', [good]).\nfof(c, conjecture, q).", tptp_dir)
    assert premises == [Pred("p", (Const("a"),))]
