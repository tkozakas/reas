from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator


class UnsupportedFormulaError(Exception):
    pass


@dataclass(frozen=True)
class Var:
    name: str


@dataclass(frozen=True)
class Const:
    name: str


@dataclass(frozen=True)
class Func:
    name: str
    args: tuple[Term, ...]


type Term = Var | Const | Func


@dataclass(frozen=True)
class Pred:
    name: str
    args: tuple[Term, ...]


@dataclass(frozen=True)
class Eq:
    left: Term
    right: Term


@dataclass(frozen=True)
class Not:
    f: Formula


@dataclass(frozen=True)
class And:
    left: Formula
    right: Formula


@dataclass(frozen=True)
class Or:
    left: Formula
    right: Formula


@dataclass(frozen=True)
class Implies:
    left: Formula
    right: Formula


@dataclass(frozen=True)
class Iff:
    left: Formula
    right: Formula


@dataclass(frozen=True)
class Xor:
    left: Formula
    right: Formula


@dataclass(frozen=True)
class Forall:
    var: str
    f: Formula


@dataclass(frozen=True)
class Exists:
    var: str
    f: Formula


type Formula = Pred | Eq | Not | And | Or | Implies | Iff | Xor | Forall | Exists


def _walk(f: Formula) -> Iterator[Formula]:
    yield f
    if isinstance(f, Not):
        yield from _walk(f.f)
    elif isinstance(f, And | Or | Implies | Iff | Xor):
        yield from _walk(f.left)
        yield from _walk(f.right)
    elif isinstance(f, Forall | Exists):
        yield from _walk(f.f)


def atom_count(f: Formula) -> int:
    return sum(1 for g in _walk(f) if isinstance(g, Pred | Eq))


def _atom_terms(f: Formula) -> tuple[Term, ...]:
    if isinstance(f, Pred):
        return f.args
    if isinstance(f, Eq):
        return (f.left, f.right)
    return ()


def _subterms(t: Term) -> Iterator[Term]:
    yield t
    if isinstance(t, Func):
        for a in t.args:
            yield from _subterms(a)


def _all_terms(f: Formula) -> Iterator[Term]:
    for n in _walk(f):
        for t in _atom_terms(n):
            yield from _subterms(t)


def free_constants(f: Formula) -> set[str]:
    return {t.name for t in _all_terms(f) if isinstance(t, Const)}


def predicates(f: Formula) -> dict[str, int]:
    out: dict[str, int] = {}
    for n in _walk(f):
        if isinstance(n, Pred) and out.setdefault(n.name, len(n.args)) != len(n.args):
            raise UnsupportedFormulaError(f"predicate {n.name} used with two arities")
    return out


def _function_arities(f: Formula) -> dict[str, int]:
    out: dict[str, int] = {}
    for t in _all_terms(f):
        if isinstance(t, Func) and out.setdefault(t.name, len(t.args)) != len(t.args):
            raise UnsupportedFormulaError(f"function {t.name} used with two arities")
    return out


def functions(formulas: list[Formula]) -> dict[str, int]:
    out: dict[str, int] = {}
    for f in formulas:
        for name, arity in _function_arities(f).items():
            if out.setdefault(name, arity) != arity:
                raise UnsupportedFormulaError(f"function {name} used with two arities")
    return out


def variables_bound_check(f: Formula, bound: frozenset[str] = frozenset()) -> None:
    if isinstance(f, Pred | Eq):
        for t in _atom_terms(f):
            for sub in _subterms(t):
                if isinstance(sub, Var) and sub.name not in bound:
                    raise UnsupportedFormulaError(f"free variable {sub.name}")
    elif isinstance(f, Not):
        variables_bound_check(f.f, bound)
    elif isinstance(f, And | Or | Implies | Iff | Xor):
        variables_bound_check(f.left, bound)
        variables_bound_check(f.right, bound)
    else:
        variables_bound_check(f.f, bound | {f.var})


def signature(formulas: list[Formula]) -> tuple[dict[str, int], list[str]]:
    preds: dict[str, int] = {}
    consts: set[str] = set()
    for f in formulas:
        variables_bound_check(f)
        for name, arity in predicates(f).items():
            if preds.setdefault(name, arity) != arity:
                raise UnsupportedFormulaError(f"predicate {name} used with two arities")
        consts |= free_constants(f)
    functions(formulas)
    return preds, sorted(consts)
