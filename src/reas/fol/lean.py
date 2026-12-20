import re
from typing import TYPE_CHECKING

from reas.fol.syntax import (
    And,
    Const,
    Eq,
    Exists,
    Forall,
    Formula,
    Iff,
    Implies,
    Not,
    Or,
    Pred,
    Term,
    UnsupportedFormulaError,
    Var,
    Xor,
    functions,
    signature,
)

if TYPE_CHECKING:
    from collections.abc import Callable

_LEAN_RESERVED = {
    "Type",
    "Prop",
    "Sort",
    "fun",
    "at",
    "from",
    "have",
    "show",
    "in",
    "do",
    "let",
    "match",
    "with",
    "then",
    "else",
    "if",
    "by",
    "end",
    "open",
    "section",
    "namespace",
    "variable",
    "universe",
    "theorem",
    "def",
    "instance",
    "example",
    "where",
    "forall",
    "exists",
    "deriving",
    "structure",
    "class",
    "inductive",
    "mutual",
    "local",
    "macro",
    "syntax",
    "notation",
    "import",
    "using",
    "only",
    "calc",
    "this",
    "sorry",
    "axiom",
    "lemma",
    "abbrev",
    "set_option",
    "attribute",
    "export",
    "protected",
    "private",
    "partial",
    "unsafe",
    "noncomputable",
    "opaque",
    "extends",
    "True",
    "False",
    "Not",
    "And",
    "Or",
    "Iff",
    "Exists",
    "Eq",
    "U",
    "id",
}

PROOF_PLACEHOLDER = "<PROOF>"


def lean_pred(name: str) -> str:
    return name + "_p" if name in _LEAN_RESERVED else name


def lean_const(name: str) -> str:
    return "k_" + name


def lean_func(name: str) -> str:
    return "f_" + name


def _lean_var(name: str) -> str:
    if name in _LEAN_RESERVED:
        raise UnsupportedFormulaError(f"variable name {name!r} is a Lean keyword")
    return name


def _lean_term(t: Term) -> str:
    if isinstance(t, Var):
        return _lean_var(t.name)
    if isinstance(t, Const):
        return lean_const(t.name)
    return "(" + " ".join([lean_func(t.name), *(_lean_term(a) for a in t.args)]) + ")"


_LEAN_CONNECTIVES: dict[type, str] = {And: "∧", Or: "∨", Implies: "→", Iff: "↔"}


def render_lean(f: Formula) -> str:
    if isinstance(f, Pred):
        return " ".join([lean_pred(f.name), *(_lean_term(a) for a in f.args)])
    if isinstance(f, Eq):
        return f"{_lean_term(f.left)} = {_lean_term(f.right)}"
    if isinstance(f, Not):
        return f"¬ ({render_lean(f.f)})"
    if isinstance(f, Forall | Exists):
        quantifier = "∀" if isinstance(f, Forall) else "∃"
        return f"({quantifier} {_lean_var(f.var)} : U, {render_lean(f.f)})"
    left, right = render_lean(f.left), render_lean(f.right)
    if isinstance(f, Xor):
        return f"((({left}) ∧ ¬ ({right})) ∨ (¬ ({left}) ∧ ({right})))"
    return f"(({left}) {_LEAN_CONNECTIVES[type(f)]} ({right}))"


def theorem_name(name: str) -> str:
    return "thm_" + re.sub(r"[^A-Za-z0-9_]", "_", name)


def _grouped(
    names_by_name: dict[str, int], rename: Callable[[str], str]
) -> list[tuple[int, list[str]]]:
    by_arity: dict[int, list[str]] = {}
    for name, arity in sorted(names_by_name.items()):
        by_arity.setdefault(arity, []).append(rename(name))
    return sorted(by_arity.items())


def _binders(names_by_name: dict[str, int], rename: Callable[[str], str], result: str) -> list[str]:
    return [
        f"({' '.join(names)} : {' → '.join(['U'] * arity + [result])})"
        for arity, names in _grouped(names_by_name, rename)
    ]


def statement_binders(premises: list[Formula], conclusion: Formula) -> list[str]:
    formulas = [*premises, conclusion]
    preds, consts = signature(formulas)
    binders = _binders(preds, lean_pred, "Prop")
    binders.extend(_binders(functions(formulas), lean_func, "U"))
    if consts:
        binders.append(f"({' '.join(lean_const(c) for c in consts)} : U)")
    binders.extend(f"(h{i} : {render_lean(p)})" for i, p in enumerate(premises, 1))
    return ["(U : Type) [Nonempty U]", *binders]


def symbol_names(premises: list[Formula], conclusion: Formula) -> list[str]:
    formulas = [*premises, conclusion]
    preds, consts = signature(formulas)
    groups = [*_grouped(preds, lean_pred), *_grouped(functions(formulas), lean_func)]
    return [name for _, names in groups for name in names] + [lean_const(c) for c in consts]


def to_lean(premises: list[Formula], conclusion: Formula, name: str) -> str:
    head = "\n    ".join(statement_binders(premises, conclusion))
    return (
        f"open Classical\n\ntheorem {theorem_name(name)} {head} :\n"
        f"    {render_lean(conclusion)} := by\n{PROOF_PLACEHOLDER}\n"
    )
