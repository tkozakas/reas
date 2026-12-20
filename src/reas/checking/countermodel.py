import itertools
import time
from typing import TYPE_CHECKING, Any

from reas.checking.lean import ERROR_LINE, run_lean
from reas.checking.result import CheckResult
from reas.fol import Formula, functions, signature
from reas.fol.lean import (
    lean_const,
    lean_func,
    lean_pred,
    render_lean,
    statement_binders,
    symbol_names,
)

if TYPE_CHECKING:
    from reas.config import Settings


_ENTRY_SIZE = 2


def _check_shape(model: Any) -> str | None:
    if not isinstance(model, dict):
        return "The countermodel must be a JSON object with keys domain, constants, predicates."
    for key in ("domain", "constants", "predicates"):
        if key not in model:
            return f"The countermodel is missing the key {key!r}."
    domain = model["domain"]
    if not isinstance(domain, list) or not domain or not all(isinstance(d, str) for d in domain):
        return "domain must be a non-empty list of strings."
    if len(set(domain)) != len(domain):
        return "domain elements must be distinct."
    for key in ("constants", "predicates", "functions"):
        if not isinstance(model.get(key, {}), dict):
            return f"{key} must be a JSON object."
    return None


def _check_constants(consts: dict[str, Any], elements: set[str], expected: set[str]) -> str | None:
    for name in consts:
        if name not in expected:
            return f"Unknown constant {name!r}. Constants of the statement: {sorted(expected)}."
    for name in expected:
        if name not in consts:
            return f"Constant {name!r} is not interpreted."
        if not isinstance(consts[name], str) or consts[name] not in elements:
            return f"Constant {name!r} is mapped to {consts[name]!r}, which is not in the domain."
    return None


def _check_tuples(name: str, arity: int, rows: Any, elements: set[str]) -> str | None:
    if not isinstance(rows, list):
        return f"Predicate {name!r} must be a list of tuples."
    for row in rows:
        if not isinstance(row, list) or len(row) != arity:
            return f"Predicate {name!r} has arity {arity}, but the tuple {row!r} does not."
        for e in row:
            if not isinstance(e, str) or e not in elements:
                return f"Predicate {name!r} uses {e!r}, which is not in the domain."
    return None


def _check_predicates(
    preds: dict[str, Any], elements: set[str], expected: dict[str, int]
) -> str | None:
    for name in preds:
        if name not in expected:
            return f"Unknown predicate {name!r}. Predicates of the statement: {sorted(expected)}."
    for name, arity in expected.items():
        if name not in preds:
            return f"Predicate {name!r} is not interpreted."
        error = _check_tuples(name, arity, preds[name], elements)
        if error:
            return error
    return None


def _check_entry(name: str, arity: int, row: Any, elements: set[str]) -> str | None:
    if not isinstance(row, list) or len(row) != _ENTRY_SIZE or not isinstance(row[0], list):
        return f"Function {name!r} entry {row!r} must have the form [[arguments], value]."
    args, value = row
    if len(args) != arity:
        return f"Function {name!r} has arity {arity}, but the entry {row!r} does not."
    for e in [*args, value]:
        if not isinstance(e, str) or e not in elements:
            return f"Function {name!r} uses {e!r}, which is not in the domain."
    return None


def _check_table(name: str, arity: int, rows: Any, elements: set[str]) -> str | None:
    if not isinstance(rows, list):
        return f"Function {name!r} must be a list of [[arguments], value] entries."
    seen: set[tuple[str, ...]] = set()
    for row in rows:
        error = _check_entry(name, arity, row, elements)
        if error:
            return error
        if tuple(row[0]) in seen:
            return f"Function {name!r} gives two values for the arguments {row[0]!r}."
        seen.add(tuple(row[0]))
    missing = next(
        (t for t in itertools.product(sorted(elements), repeat=arity) if t not in seen), None
    )
    if missing is not None:
        return f"Function {name!r} is partial: no value for the arguments {list(missing)!r}."
    return None


def _check_functions(
    funcs: dict[str, Any], elements: set[str], expected: dict[str, int]
) -> str | None:
    for name in funcs:
        if name not in expected:
            return f"Unknown function {name!r}. Functions of the statement: {sorted(expected)}."
    for name, arity in expected.items():
        if name not in funcs:
            return f"Function {name!r} is not interpreted."
        error = _check_table(name, arity, funcs[name], elements)
        if error:
            return error
    return None


def validate(model: Any, premises: list[Formula], conclusion: Formula) -> str | None:
    error = _check_shape(model)
    if error:
        return error
    elements = set(model["domain"])
    formulas = [*premises, conclusion]
    sig_preds, sig_consts = signature(formulas)
    expected_consts = {lean_const(c) for c in sig_consts}
    expected_preds = {lean_pred(p): n for p, n in sig_preds.items()}
    expected_funcs = {lean_func(f): n for f, n in functions(formulas).items()}
    return (
        _check_constants(model["constants"], elements, expected_consts)
        or _check_predicates(model["predicates"], elements, expected_preds)
        or _check_functions(model.get("functions", {}), elements, expected_funcs)
    )


DECIDE = "by decide +kernel"
FALSE_PROPOSITION = "proved that the proposition"


def _domain_lines(ctors: list[str]) -> list[str]:
    first = ctors[0]
    return [
        "set_option maxHeartbeats 0",
        "set_option maxRecDepth 100000",
        "set_option synthInstance.maxHeartbeats 0",
        "set_option synthInstance.maxSize 1000000000",
        "set_option linter.unusedVariables false",
        "",
        "inductive CounterDom where",
        "  | " + " | ".join(c.removeprefix("CounterDom.") for c in ctors),
        "  deriving DecidableEq",
        "",
        "abbrev U := CounterDom",
        "",
        f"instance : Nonempty U := ⟨{first}⟩",
        "",
        f"def CounterDom.all : List U := [{', '.join(ctors)}]",
        "",
        "theorem CounterDom.mem_all (x : U) : x ∈ CounterDom.all := by",
        "  cases x <;> simp [CounterDom.all]",
        "",
        "instance (p : U → Prop) [DecidablePred p] : Decidable (∀ x : U, p x) :=",
        "  decidable_of_iff (∀ x, x ∈ CounterDom.all → p x)",
        "    ⟨fun h x => h x (CounterDom.mem_all x), fun h x _ => h x⟩",
        "",
        "instance (p : U → Prop) [DecidablePred p] : Decidable (∃ x : U, p x) :=",
        "  decidable_of_iff (∃ x, x ∈ CounterDom.all ∧ p x)",
        "    ⟨fun ⟨x, _, h⟩ => ⟨x, h⟩, fun ⟨x, h⟩ => ⟨x, CounterDom.mem_all x, h⟩⟩",
        "",
    ]


def _args(arity: int) -> list[str]:
    return [f"x{i}" for i in range(arity)]


def _params(arity: int) -> str:
    return "".join(f" ({a} : U)" for a in _args(arity))


def _predicate(name: str, arity: int, rows: list[list[str]], ctor: dict[str, str]) -> str:
    cases = [
        " ∧ ".join(f"{a} = {ctor[e]}" for a, e in zip(_args(arity), row, strict=True)) or "True"
        for row in rows
    ]
    body = " ∨ ".join(f"({c})" for c in cases) or "False"
    return f"abbrev {name}{_params(arity)} : Prop := {body}"


def _function(name: str, arity: int, rows: list[Any], ctor: dict[str, str]) -> list[str]:
    lines = [f"def {name}{_params(arity)} : U :=", f"  match {', '.join(_args(arity))} with"]
    lines += [f"  | {', '.join(ctor[a] for a in args)} => {ctor[value]}" for args, value in rows]
    return lines


def countermodel_source(
    model: dict[str, Any], premises: list[Formula], conclusion: Formula
) -> tuple[str, dict[int, str]]:
    formulas = [*premises, conclusion]
    ctor = {e: f"CounterDom.e{i}" for i, e in enumerate(model["domain"])}
    lines = _domain_lines(list(ctor.values()))
    preds, consts = signature(formulas)
    for pred, arity in sorted(preds.items()):
        name = lean_pred(pred)
        lines.append(_predicate(name, arity, model["predicates"][name], ctor))
    for func, arity in sorted(functions(formulas).items()):
        name = lean_func(func)
        lines += _function(name, arity, model["functions"][name], ctor)
    lines += [
        f"def {lean_const(c)} : U := {ctor[model['constants'][lean_const(c)]]}" for c in consts
    ]
    lines.append("")
    labels: dict[int, str] = {}
    for i, p in enumerate(premises, 1):
        labels[len(lines) + 1] = f"h{i}"
        lines += [f"theorem cm_h{i} : {render_lean(p)} := {DECIDE}", ""]
    labels[len(lines) + 1] = "conclusion"
    lines += [f"theorem cm_conclusion : ¬ ({render_lean(conclusion)}) := {DECIDE}", ""]
    claim = " ".join(statement_binders(premises, conclusion))
    args = " ".join(
        [*symbol_names(premises, conclusion), *(f"cm_h{i}" for i in range(1, len(premises) + 1))]
    )
    labels[len(lines) + 1] = "refutation"
    lines += [
        f"theorem cm_refutation : ¬ (∀ {claim}, {render_lean(conclusion)}) :=",
        f"  fun h => cm_conclusion (h U {args})",
    ]
    return "\n".join(lines) + "\n", labels


def _false_part(output: str, labels: dict[int, str]) -> str | None:
    errors = list(ERROR_LINE.finditer(output))
    if not errors:
        return None
    first = errors[0]
    end = errors[1].start() if len(errors) > 1 else len(output)
    if FALSE_PROPOSITION not in output[first.end() : end]:
        return None
    line = int(first.group(1))
    owners = [labels[s] for s in sorted(labels) if s <= line]
    return owners[-1] if owners else None


def check_countermodel(
    model: Any, premises: list[Formula], conclusion: Formula, name: str, settings: Settings
) -> CheckResult:
    start = time.monotonic()
    error = validate(model, premises, conclusion)
    if error:
        return CheckResult(
            ok=False, category="schema", message=error, seconds=time.monotonic() - start
        )
    source, labels = countermodel_source(model, premises, conclusion)
    run = run_lean(source, f"{name}_countermodel", settings)
    seconds = time.monotonic() - start
    if run.timed_out:
        return CheckResult(ok=False, category="timeout", message=run.output, seconds=seconds)
    if run.ok:
        return CheckResult(ok=True, category="ok", message="", seconds=seconds)
    part = _false_part(run.output, labels)
    if part is not None and part.startswith("h"):
        msg = (
            f"The countermodel does not satisfy hypothesis {part}. "
            "A countermodel must make every hypothesis true."
        )
        return CheckResult(ok=False, category="not_falsified", message=msg, seconds=seconds)
    if part == "conclusion":
        msg = "The conclusion is true in your model. A countermodel must make the conclusion false."
        return CheckResult(ok=False, category="not_falsified", message=msg, seconds=seconds)
    return CheckResult(ok=False, category="checker", message=run.output.strip(), seconds=seconds)
