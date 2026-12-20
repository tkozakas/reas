import re

# `by_contra` is not in core Lean, use Classical.byContradiction instead.
ALLOWED_TACTICS = [
    "intro",
    "intros",
    "rintro",
    "apply",
    "exact",
    "refine",
    "have",
    "show",
    "constructor",
    "cases",
    "rcases",
    "obtain",
    "left",
    "right",
    "exists",
    "exfalso",
    "contradiction",
    "assumption",
    "specialize",
    "by_cases",
    "calc",
    "rw",
    "subst",
    "rfl",
    "and_intros",
]
STRUCTURAL = ["next", "case", "all_goals", "any_goals", "first", "try", "repeat", "focus"]
FORBIDDEN_AUTOMATION = [
    "decide",
    "native_decide",
    "simp",
    "simp_all",
    "simp?",
    "omega",
    "grind",
    "aesop",
    "tauto",
    "trivial",
    "exact?",
    "apply?",
    "rw?",
    "bv_decide",
    "norm_num",
    "linarith",
    "nlinarith",
    "positivity",
    "polyrith",
    "decide!",
]
FORBIDDEN_ESCAPES = [
    "sorry",
    "sorryAx",
    "admit",
    "axiom",
    "import",
    "#eval",
    "#check",
    "theorem",
    "lemma",
    "def",
    "instance",
    "open",
    "set_option",
    "macro",
    "elab",
    "syntax",
    "run_tac",
    "run_cmd",
    "unsafe",
    "implemented_by",
]
FORBIDDEN = [*FORBIDDEN_AUTOMATION, *FORBIDDEN_ESCAPES]
_FORBIDDEN_RE = re.compile(
    "|".join(rf"(?<![\w'#]){re.escape(w)}(?![\w'])" for w in FORBIDDEN) + r"|#\w+"
)
_CONTINUATION_END = (
    ",",
    ":=",
    "=>",
    "(",
    "[",
    "⟨",
    "{",
    "∨",
    "∧",
    "→",
    "↔",
    "¬",
    "by",
    "with",
    "fun",
    "at",
    "←",
)
_FENCE = re.compile(r"^\s*```[A-Za-z0-9]*\s*$")
_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_']*[?!]?")


def strip_fences(block: str) -> str:
    return "\n".join(line for line in block.splitlines() if not _FENCE.match(line))


def _strip_comment(line: str) -> str:
    return line.split("--", 1)[0].rstrip()


def _tactic_head(line: str) -> str | None:
    s = line.strip()
    while s:
        if s.startswith("<;>"):
            s = s[3:].lstrip()
            continue
        if s[0] in "·(":
            s = s[1:].lstrip()
            continue
        if s.startswith("|"):
            if "=>" not in s:
                return None
            s = s.split("=>", 1)[1].strip()
            continue
        m = _WORD.match(s)
        if not m:
            return None
        word = m.group(0)
        if word == "_":
            return None
        if word in ("next", "case") and "=>" in s:
            s = s.split("=>", 1)[1].strip()
            continue
        if word in STRUCTURAL:
            s = s[len(word) :].strip()
            continue
        return word
    return None


def check_whitelist(block: str) -> str | None:
    text = strip_fences(block)
    lines = [_strip_comment(line) for line in text.splitlines()]
    lines = [line for line in lines if line.strip()]
    if not lines:
        return "The proof block is empty."
    bad = _FORBIDDEN_RE.search("\n".join(lines))
    if bad:
        return (
            f"Forbidden word in proof: {bad.group(0)!r}. "
            "Only the allowed tactics may be used and no automation."
        )
    prev = ""
    for line in lines:
        s = line.strip()
        continuation = prev.endswith(_CONTINUATION_END)
        prev = s
        if continuation:
            continue
        head = _tactic_head(s)
        if head is not None and head not in ALLOWED_TACTICS:
            return f"Tactic {head!r} is not allowed. Allowed tactics: {', '.join(ALLOWED_TACTICS)}."
    return None
