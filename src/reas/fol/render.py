from reas.fol.parser import is_symbol_name, is_variable_name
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
)

_OPS: dict[type, str] = {And: "∧", Or: "∨", Implies: "→", Iff: "↔", Xor: "⊕"}


def _symbol(name: str, kind: str) -> str:
    bad_start = name[:1].isdigit() or (kind == "function" and is_variable_name(name))
    if not is_symbol_name(name) or bad_start:
        raise UnsupportedFormulaError(f"{kind} name {name!r} does not survive a round trip")
    return name


def _term(t: Term, bound: frozenset[str]) -> str:
    if isinstance(t, Var):
        if t.name not in bound or not is_variable_name(t.name):
            raise UnsupportedFormulaError(f"variable {t.name!r} does not survive a round trip")
        return t.name
    if isinstance(t, Const):
        if not is_symbol_name(t.name) or is_variable_name(t.name):
            raise UnsupportedFormulaError(f"constant name {t.name!r} does not survive a round trip")
        return t.name
    args = ", ".join(_term(a, bound) for a in t.args)
    return f"{_symbol(t.name, 'function')}({args})"


def _atom(f: Pred | Eq, bound: frozenset[str]) -> str:
    if isinstance(f, Eq):
        return f"{_term(f.left, bound)} = {_term(f.right, bound)}"
    name = _symbol(f.name, "predicate")
    if not f.args:
        return name
    return f"{name}({', '.join(_term(a, bound) for a in f.args)})"


def _not(f: Not, bound: frozenset[str]) -> str:
    inner = f.f
    if isinstance(inner, Eq):
        return f"{_term(inner.left, bound)} ≠ {_term(inner.right, bound)}"
    return f"¬{_render(inner, bound)}"


def _render(f: Formula, bound: frozenset[str]) -> str:
    if isinstance(f, Pred | Eq):
        return _atom(f, bound)
    if isinstance(f, Not):
        return _not(f, bound)
    if isinstance(f, Forall | Exists):
        if not is_variable_name(f.var):
            raise UnsupportedFormulaError(f"binder {f.var!r} does not survive a round trip")
        quantifier = "∀" if isinstance(f, Forall) else "∃"
        return f"{quantifier}{f.var} ({_render(f.f, bound | {f.var})})"
    return f"({_render(f.left, bound)} {_OPS[type(f)]} {_render(f.right, bound)})"


def render_fol(f: Formula) -> str:
    return _render(f, frozenset())
