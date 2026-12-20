import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, NamedTuple

from reas.fol.syntax import (
    And,
    Const,
    Eq,
    Exists,
    Forall,
    Formula,
    Func,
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

if TYPE_CHECKING:
    from pathlib import Path

_TOKEN = re.compile(
    r"""
    (?P<skip>\s+|%[^\n]*|/\*.*?\*/)
    |(?P<quoted>'(?:[^'\\]|\\.)*')
    |(?P<distinct>"(?:[^"\\]|\\.)*")
    |(?P<dollar>\$+[A-Za-z0-9_]*)
    |(?P<var>[A-Z][A-Za-z0-9_]*)
    |(?P<word>[a-z][A-Za-z0-9_]*)
    |(?P<number>[0-9]+)
    |(?P<op><=>|<~>|=>|<=|~\||~&|!=|[~&|!?:=()\[\],.])
    """,
    re.VERBOSE | re.DOTALL,
)
_PREMISE_ROLES = frozenset(
    {"axiom", "hypothesis", "definition", "assumption", "lemma", "theorem", "corollary"}
)
_OTHER_LANGUAGES = frozenset({"tff", "thf", "tcf", "cnf", "tpi"})
_BINARY = frozenset({"=>", "<=>", "<~>", "<=", "~|", "~&"})
_CONNECTIVES = _BINARY | {"&", "|"}
_SAFE_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
_VAR_LIKE = re.compile(r"[x-z][0-9]*")
_PARSER_WORDS = frozenset({"forall", "exists", "xor"})
_UNSAFE_CHAR = re.compile(r"[^A-Za-z0-9_]")


class _Token(NamedTuple):
    kind: str
    text: str


@dataclass(frozen=True)
class Problem:
    name: str
    premises: list[Formula]
    conjecture: Formula


class _Entry(NamedTuple):
    name: str
    role: str
    formula: Formula


def _tokenize(text: str) -> list[_Token]:
    pos = 0
    tokens: list[_Token] = []
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if m is None or m.end() == pos:
            raise UnsupportedFormulaError(f"unsupported character {text[pos]!r}")
        pos = m.end()
        kind = m.lastgroup
        if kind != "skip" and kind is not None:
            tokens.append(_Token(kind, m.group()))
    return tokens


def _unquote(text: str) -> str:
    return re.sub(r"\\(.)", r"\1", text[1:-1])


class _Cursor:
    def __init__(self, tokens: list[_Token]) -> None:
        self.tokens = tokens
        self.pos = 0

    def peek(self) -> _Token | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def peek_op(self) -> str | None:
        tok = self.peek()
        return tok.text if tok is not None and tok.kind == "op" else None

    def take(self) -> _Token:
        tok = self.peek()
        if tok is None:
            raise UnsupportedFormulaError("unexpected end of input")
        self.pos += 1
        return tok

    def expect(self, text: str) -> None:
        tok = self.take()
        if tok.text != text:
            raise UnsupportedFormulaError(f"expected {text!r}, got {tok.text!r}")

    def name(self) -> str:
        tok = self.take()
        if tok.kind == "quoted":
            return _unquote(tok.text)
        if tok.kind in ("word", "number"):
            return tok.text
        raise UnsupportedFormulaError(f"expected a name, got {tok.text!r}")

    def skip_to_statement_end(self) -> None:
        depth = 1
        while depth:
            tok = self.take()
            if tok.kind == "op" and tok.text == "(":
                depth += 1
            elif tok.kind == "op" and tok.text == ")":
                depth -= 1
        self.expect(".")


def _combine(op: str, left: Formula, right: Formula) -> Formula:
    match op:
        case "=>":
            return Implies(left, right)
        case "<=":
            return Implies(right, left)
        case "<=>":
            return Iff(left, right)
        case "<~>":
            return Xor(left, right)
        case "~|":
            return Not(Or(left, right))
        case _:
            return Not(And(left, right))


class _FormulaParser:
    def __init__(self, cursor: _Cursor) -> None:
        self.cur = cursor
        self.env: dict[str, str] = {}
        self.counter = 0

    def formula(self) -> Formula:
        left = self.unitary()
        op = self.cur.peek_op()
        if op in ("&", "|"):
            build = And if op == "&" else Or
            while self.cur.peek_op() == op:
                self.cur.take()
                left = build(left, self.unitary())
            if self.cur.peek_op() in _CONNECTIVES:
                raise UnsupportedFormulaError("mixed connectives without parentheses")
            return left
        if op in _BINARY:
            self.cur.take()
            return _combine(op, left, self.unitary())
        return left

    def unitary(self) -> Formula:
        op = self.cur.peek_op()
        if op == "(":
            self.cur.take()
            inner = self.formula()
            self.cur.expect(")")
            return inner
        if op == "~":
            self.cur.take()
            return Not(self.unitary())
        if op in ("!", "?"):
            return self.quantified(op)
        return self.atomic()

    def quantified(self, quantifier: str) -> Formula:
        self.cur.take()
        self.cur.expect("[")
        saved = dict(self.env)
        binders: list[str] = []
        while True:
            tok = self.cur.take()
            if tok.kind != "var":
                raise UnsupportedFormulaError(f"bad binder {tok.text!r}")
            self.counter += 1
            self.env[tok.text] = f"x{self.counter}"
            binders.append(self.env[tok.text])
            sep = self.cur.take()
            if sep.text == "]":
                break
            if sep.text != ",":
                raise UnsupportedFormulaError(f"expected ',' or ']', got {sep.text!r}")
        self.cur.expect(":")
        body = self.unitary()
        self.env = saved
        wrap = Forall if quantifier == "!" else Exists
        for binder in reversed(binders):
            body = wrap(binder, body)
        return body

    def atomic(self) -> Formula:
        left = self.term()
        op = self.cur.peek_op()
        if op in ("=", "!="):
            self.cur.take()
            eq = Eq(left, self.term())
            return eq if op == "=" else Not(eq)
        if isinstance(left, Var):
            raise UnsupportedFormulaError("variable used as a formula")
        args = left.args if isinstance(left, Func) else ()
        return Pred(left.name, args)

    def term(self) -> Term:
        tok = self.cur.take()
        if tok.kind == "var":
            if tok.text not in self.env:
                raise UnsupportedFormulaError(f"unbound variable {tok.text!r}")
            return Var(self.env[tok.text])
        if tok.kind not in ("word", "quoted"):
            raise UnsupportedFormulaError(f"unsupported symbol {tok.text!r}")
        name = _unquote(tok.text) if tok.kind == "quoted" else tok.text
        if self.cur.peek_op() != "(":
            return Const(name)
        self.cur.take()
        args = [self.term()]
        while self.cur.peek_op() == ",":
            self.cur.take()
            args.append(self.term())
        self.cur.expect(")")
        return Func(name, tuple(args))


def _read_include(
    cur: _Cursor, tptp_dir: Path, names: frozenset[str] | None, depth: int
) -> list[_Entry]:
    cur.expect("(")
    tok = cur.take()
    if tok.kind != "quoted":
        raise UnsupportedFormulaError("include needs a quoted file name")
    selection: set[str] | None = None
    if cur.peek_op() == ",":
        cur.take()
        cur.expect("[")
        selection = {cur.name()}
        while cur.peek_op() == ",":
            cur.take()
            selection.add(cur.name())
        cur.expect("]")
    cur.expect(")")
    cur.expect(".")
    path = tptp_dir / _unquote(tok.text)
    if not path.is_file():
        raise UnsupportedFormulaError(f"missing include {path.name!r}")
    entries = _read_entries(
        path.read_text(), tptp_dir, None if selection is None else frozenset(selection), depth + 1
    )
    return [e for e in entries if names is None or e.name in names]


def _read_formula(cur: _Cursor, names: frozenset[str] | None) -> _Entry | None:
    cur.expect("(")
    name = cur.name()
    cur.expect(",")
    role = cur.take().text
    cur.expect(",")
    if names is not None and name not in names:
        cur.skip_to_statement_end()
        return None
    if role == "negated_conjecture":
        raise UnsupportedFormulaError("negated_conjecture role")
    if role not in _PREMISE_ROLES and role != "conjecture":
        raise UnsupportedFormulaError(f"unsupported role {role!r}")
    formula = _FormulaParser(cur).formula()
    cur.expect(")")
    cur.expect(".")
    return _Entry(name, role, formula)


MAX_INCLUDE_DEPTH = 8


def _read_entries(
    text: str, tptp_dir: Path, names: frozenset[str] | None, depth: int
) -> list[_Entry]:
    if depth > MAX_INCLUDE_DEPTH:
        raise UnsupportedFormulaError("includes nested too deeply")
    cur = _Cursor(_tokenize(text))
    entries: list[_Entry] = []
    while cur.peek() is not None:
        head = cur.take()
        if head.text in _OTHER_LANGUAGES:
            raise UnsupportedFormulaError(f"unsupported language {head.text!r}")
        if head.text == "include":
            entries += _read_include(cur, tptp_dir, names, depth)
        elif head.text == "fof":
            entry = _read_formula(cur, names)
            if entry is not None:
                entries.append(entry)
        else:
            raise UnsupportedFormulaError(f"unexpected {head.text!r}")
    return entries


def _map_term(t: Term, rename: dict[str, str]) -> Term:
    if isinstance(t, Var):
        return t
    if isinstance(t, Const):
        return Const(rename.get(t.name, t.name))
    return Func(rename.get(t.name, t.name), tuple(_map_term(a, rename) for a in t.args))


def _map_formula(f: Formula, rename: dict[str, str]) -> Formula:
    if isinstance(f, Pred):
        return Pred(rename.get(f.name, f.name), tuple(_map_term(a, rename) for a in f.args))
    if isinstance(f, Eq):
        return Eq(_map_term(f.left, rename), _map_term(f.right, rename))
    if isinstance(f, Not):
        return Not(_map_formula(f.f, rename))
    if isinstance(f, Forall | Exists):
        return type(f)(f.var, _map_formula(f.f, rename))
    return type(f)(_map_formula(f.left, rename), _map_formula(f.right, rename))


def _term_symbols(t: Term, out: dict[str, set[tuple[str, int]]]) -> None:
    if isinstance(t, Const):
        out.setdefault(t.name, set()).add(("function", 0))
    elif isinstance(t, Func):
        out.setdefault(t.name, set()).add(("function", len(t.args)))
        for a in t.args:
            _term_symbols(a, out)


def _symbols(f: Formula, out: dict[str, set[tuple[str, int]]]) -> None:
    if isinstance(f, Pred):
        out.setdefault(f.name, set()).add(("predicate", len(f.args)))
        for a in f.args:
            _term_symbols(a, out)
    elif isinstance(f, Eq):
        _term_symbols(f.left, out)
        _term_symbols(f.right, out)
    elif isinstance(f, Not | Forall | Exists):
        _symbols(f.f, out)
    else:
        _symbols(f.left, out)
        _symbols(f.right, out)


def _needs_rename(name: str) -> bool:
    return (
        _SAFE_NAME.fullmatch(name) is None
        or _VAR_LIKE.fullmatch(name) is not None
        or name in _PARSER_WORDS
    )


def _rename_table(symbols: dict[str, set[tuple[str, int]]]) -> dict[str, str]:
    taken = {n for n in symbols if not _needs_rename(n)}
    table: dict[str, str] = {}
    for name in sorted(n for n in symbols if _needs_rename(n)):
        base = _UNSAFE_CHAR.sub("_", name)
        if not base or not base[0].isalpha():
            base = "q_" + base
        candidate = base + "_" if _VAR_LIKE.fullmatch(base) or base in _PARSER_WORDS else base
        while candidate in taken or _needs_rename(candidate):
            candidate += "_"
        taken.add(candidate)
        table[name] = candidate
    return table


def _check_symbols(symbols: dict[str, set[tuple[str, int]]]) -> None:
    for name, uses in symbols.items():
        if len({kind for kind, _ in uses}) > 1:
            raise UnsupportedFormulaError(f"{name!r} is used as a function and a predicate")
        if len(uses) > 1:
            raise UnsupportedFormulaError(f"{name!r} is used with two arities")


def read_problem_text(text: str, name: str, tptp_dir: Path) -> Problem:
    entries = _read_entries(text, tptp_dir, None, 0)
    conjectures = [e for e in entries if e.role == "conjecture"]
    if len(conjectures) != 1:
        raise UnsupportedFormulaError(f"{len(conjectures)} conjectures, expected one")
    premises = [e.formula for e in entries if e.role != "conjecture"]
    formulas = [*premises, conjectures[0].formula]
    symbols: dict[str, set[tuple[str, int]]] = {}
    for f in formulas:
        _symbols(f, symbols)
    _check_symbols(symbols)
    table = _rename_table(symbols)
    return Problem(
        name,
        [_map_formula(p, table) for p in premises],
        _map_formula(conjectures[0].formula, table),
    )


def read_problem(path: Path, tptp_dir: Path) -> Problem:
    return read_problem_text(path.read_text(), path.stem, tptp_dir)
