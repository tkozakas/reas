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
    Var,
    Xor,
    signature,
)

_TPTP_OPS: dict[type, str] = {And: "&", Or: "|", Implies: "=>", Iff: "<=>", Xor: "<~>"}


def _tptp_term(t: Term) -> str:
    if isinstance(t, Var):
        return "V_" + t.name
    if isinstance(t, Const):
        return "c_" + t.name
    return f"f_{t.name}({','.join(_tptp_term(a) for a in t.args)})"


def _tptp_atom(f: Pred | Eq) -> str:
    if isinstance(f, Eq):
        return f"({_tptp_term(f.left)} = {_tptp_term(f.right)})"
    if not f.args:
        return "p_" + f.name
    return f"p_{f.name}({','.join(_tptp_term(a) for a in f.args)})"


def _tptp_not(f: Not) -> str:
    inner = f.f
    if isinstance(inner, Eq):
        return f"({_tptp_term(inner.left)} != {_tptp_term(inner.right)})"
    return f"~ ({render_tptp(inner)})"


def render_tptp(f: Formula) -> str:
    if isinstance(f, Pred | Eq):
        return _tptp_atom(f)
    if isinstance(f, Not):
        return _tptp_not(f)
    if isinstance(f, Forall | Exists):
        q = "!" if isinstance(f, Forall) else "?"
        return f"({q} [V_{f.var}] : {render_tptp(f.f)})"
    return f"(({render_tptp(f.left)}) {_TPTP_OPS[type(f)]} ({render_tptp(f.right)}))"


def to_tptp(premises: list[Formula], conclusion: Formula, name: str) -> str:
    signature([*premises, conclusion])
    lines = [f"% {name}"]
    lines.extend(f"fof(h{i}, axiom, {render_tptp(p)})." for i, p in enumerate(premises, 1))
    lines.append(f"fof(c, conjecture, {render_tptp(conclusion)}).")
    return "\n".join(lines) + "\n"
