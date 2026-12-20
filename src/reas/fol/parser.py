import re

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

_TOKEN = re.compile(r"\s+|(<->|->|[∀∃¬∧∨→↔⊕(),.~&|]|[A-Za-z0-9_]+)")
_EXTENDED_TOKEN = re.compile(r"\s+|(<->|->|[∀∃¬∧∨→↔⊕(),.~&|=≠]|[A-Za-z0-9_]+)")
_EQUALITY = ("=", "≠")
_ALIASES = {
    "forall": "∀",
    "exists": "∃",
    "xor": "⊕",
    "~": "¬",
    "&": "∧",
    "|": "∨",
    "->": "→",
    "<->": "↔",
}
_VAR_LIKE = re.compile(r"^[x-z][0-9]*$")
_IDENT = re.compile(r"[A-Za-z0-9_]+")


def _is_ident(tok: str) -> bool:
    return _IDENT.fullmatch(tok) is not None


def is_variable_name(name: str) -> bool:
    return _VAR_LIKE.match(name) is not None


def is_symbol_name(name: str) -> bool:
    return _is_ident(name) and name not in _ALIASES


def _tokenize(text: str, *, extended: bool) -> list[str]:
    pos = 0
    tokens: list[str] = []
    pattern = _EXTENDED_TOKEN if extended else _TOKEN
    while pos < len(text):
        m = pattern.match(text, pos)
        if not m:
            raise UnsupportedFormulaError(f"unsupported character {text[pos]!r}")
        pos = m.end()
        if m.group(1) is not None:
            tokens.append(_ALIASES.get(m.group(1), m.group(1)))
    return tokens


class _Parser:
    def __init__(self, tokens: list[str], *, extended: bool) -> None:
        self.tokens = tokens
        self.extended = extended
        self.pos = 0
        self.bound: list[str] = []

    def peek(self) -> str | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def take(self) -> str:
        tok = self.peek()
        if tok is None:
            raise UnsupportedFormulaError("unexpected end of formula")
        self.pos += 1
        return tok

    def expect(self, tok: str) -> None:
        got = self.take()
        if got != tok:
            raise UnsupportedFormulaError(f"expected {tok!r}, got {got!r}")

    def parse_iff(self) -> Formula:
        left = self.parse_implies()
        while self.peek() == "↔":
            self.take()
            left = Iff(left, self.parse_implies())
        return left

    def parse_implies(self) -> Formula:
        left = self.parse_xor()
        if self.peek() == "→":
            self.take()
            return Implies(left, self.parse_implies())
        return left

    def parse_xor(self) -> Formula:
        left = self.parse_or()
        while self.peek() == "⊕":
            self.take()
            left = Xor(left, self.parse_or())
        return left

    def parse_or(self) -> Formula:
        left = self.parse_and()
        while self.peek() == "∨":
            self.take()
            left = Or(left, self.parse_and())
        return left

    def parse_and(self) -> Formula:
        left = self.parse_unary()
        while self.peek() == "∧":
            self.take()
            left = And(left, self.parse_unary())
        return left

    def parse_unary(self) -> Formula:
        tok = self.peek()
        if tok == "¬":
            self.take()
            return Not(self.parse_unary())
        if tok in ("∀", "∃"):
            return self.parse_quantifier(tok)
        return self.parse_atom()

    def parse_quantifier(self, quantifier: str) -> Formula:
        self.take()
        name = self.take()
        if not _is_ident(name):
            raise UnsupportedFormulaError(f"bad binder {name!r}")
        if self.peek() == ".":
            self.take()
        self.bound.append(name)
        try:
            body = self.parse_unary() if self.peek() == "(" else self.parse_iff()
        finally:
            self.bound.pop()
        return Forall(name, body) if quantifier == "∀" else Exists(name, body)

    def parse_atom(self) -> Formula:
        if self.extended and self.peek() != "(":
            equality = self.try_equality()
            if equality is not None:
                return equality
        tok = self.take()
        if tok == "(":
            f = self.parse_iff()
            self.expect(")")
            return f
        if not _is_ident(tok):
            raise UnsupportedFormulaError(f"unexpected token {tok!r}")
        if tok[0].isdigit():
            raise UnsupportedFormulaError(f"predicate name starts with a digit: {tok!r}")
        args: list[Term] = []
        if self.peek() == "(":
            self.take()
            while True:
                args.append(self.parse_term())
                sep = self.take()
                if sep == ")":
                    break
                if sep != ",":
                    raise UnsupportedFormulaError(f"expected ',' or ')', got {sep!r}")
        return Pred(tok, tuple(args))

    def try_equality(self) -> Formula | None:
        start = self.pos
        try:
            left = self.parse_term()
        except UnsupportedFormulaError:
            self.pos = start
            return None
        if self.peek() not in _EQUALITY:
            self.pos = start
            return None
        negated = self.take() == "≠"
        atom = Eq(left, self.parse_term())
        return Not(atom) if negated else atom

    def parse_term(self) -> Term:
        tok = self.take()
        if not _is_ident(tok):
            raise UnsupportedFormulaError(f"unexpected term token {tok!r}")
        if self.peek() == "(":
            if not self.extended:
                raise UnsupportedFormulaError("function application")
            return self.parse_function(tok)
        if tok in self.bound:
            return Var(tok)
        if _VAR_LIKE.match(tok):
            raise UnsupportedFormulaError(f"unbound variable {tok!r}")
        return Const(tok)

    def parse_function(self, name: str) -> Func:
        if name[0].isdigit() or name in self.bound or is_variable_name(name):
            raise UnsupportedFormulaError(f"bad function name {name!r}")
        self.take()
        args: list[Term] = []
        while True:
            args.append(self.parse_term())
            sep = self.take()
            if sep == ")":
                break
            if sep != ",":
                raise UnsupportedFormulaError(f"expected ',' or ')', got {sep!r}")
        return Func(name, tuple(args))


def parse(text: str, *, extended: bool = False) -> Formula:
    tokens = _tokenize(text, extended=extended)
    if not tokens:
        raise UnsupportedFormulaError("empty formula")
    parser = _Parser(tokens, extended=extended)
    f = parser.parse_iff()
    if parser.peek() is not None:
        raise UnsupportedFormulaError(f"trailing token {parser.peek()!r}")
    return f
