from typing import TYPE_CHECKING

from reas.checking.whitelist import ALLOWED_TACTICS, FORBIDDEN
from reas.fol.lean import PROOF_PLACEHOLDER

if TYPE_CHECKING:
    from reas.records import FormulaRow

_TASK = (
    "You decide whether a first-order statement is valid. "
    "The statement is a Lean 4 theorem. "
    "It is valid if the conclusion holds in every structure with a non-empty domain U "
    "that satisfies all hypotheses."
)
_PROOF_RULES = (
    'If the statement is valid, reply {"verdict": "valid", "proof": "<Lean 4 tactic block>"}. '
    "The block completes the theorem shown and is checked by the Lean 4 kernel. "
    f"Use only these tactics: {', '.join(ALLOWED_TACTICS)}. "
    f"Use no automation and none of these words: {', '.join(FORBIDDEN)}. "
    "Term lemmas such as Classical.em, Classical.byContradiction, And.left, And.right, "
    "Or.inl, Or.inr, Or.elim, absurd, Exists.intro, Eq.symm, Eq.trans, congrArg and the "
    "rewrite ▸ are allowed inside exact and refine. "
    "Use rw and subst to work with equalities. "
    "Write each tactic on its own line and indent nested blocks consistently."
)
_COUNTERMODEL_RULES = (
    "If the statement is not valid, reply "
    '{"verdict": "not_valid", "countermodel": '
    '{"domain": [...], "constants": {...}, "predicates": {...}, "functions": {...}}}. '
    "The countermodel is a finite structure that makes every hypothesis true "
    "and the conclusion false. "
    "The domain is a non-empty list of distinct strings. "
    "Constants maps every constant of the statement, with its k_ prefix, to a domain element. "
    "Predicates maps every predicate of the statement to the list of tuples of domain "
    "elements for which it holds. "
    "A predicate that holds for nothing maps to []. "
    "Functions maps every function of the statement, with its f_ prefix, to a complete table "
    "of [[arguments], value] entries: every tuple of domain elements appears exactly once as "
    "the arguments and the value is a domain element. "
    "Leave functions out or empty when the statement has none. "
    "Equality is identity of domain elements. "
    "Example: "
    '{"domain": ["a", "b"], "constants": {"k_astro": "a"}, '
    '"predicates": {"Van": [["a"]], "Likes": [["a", "b"]]}, '
    '"functions": {"f_next": [[["a"], "b"], [["b"], "a"]]}}.'
)

_JSON_ONLY = "Reply with one JSON object and nothing else"
_VERDICT_FORMAT = (
    '{"verdict": "valid" or "not_valid", "reason": "<one sentence>"}. Do not give a proof.'
)

SYSTEM_HYBRID = f"{_TASK}\n\n{_JSON_ONLY}.\n\n{_PROOF_RULES}\n\n{_COUNTERMODEL_RULES}"
SYSTEM_VERDICT = f"{_TASK}\n\n{_JSON_ONLY}: {_VERDICT_FORMAT}"


def user_message(row: FormulaRow) -> str:
    return row["lean_statement"].replace(PROOF_PLACEHOLDER, "  -- your tactic block here")
