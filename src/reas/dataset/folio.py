from typing import TYPE_CHECKING, Any

from reas.fol import Not, UnsupportedFormulaError, parse
from reas.fol.lean import to_lean
from reas.fol.tptp import to_tptp
from reas.provers.runner import (
    race_vampire,
    run_vampire,
    run_vampire_fmb,
    with_tptp_file,
)
from reas.provers.szs import fmb_domain_size

if TYPE_CHECKING:
    from collections.abc import Mapping

    from reas.config import Settings
    from reas.records import ExamineRecord

SOURCES = ("yale-nlp/FOLIO", "tasksource/folio")
SPLITS = ("train", "validation")
KIND = {"True": "entailed", "False": "refuted", "Uncertain": "open"}

DISAGREE_NOT_REFUTED = "premises -> not conclusion has status"


def load_folio(settings: Settings) -> tuple[str, Mapping[str, Any]]:
    from datasets import load_dataset

    errors = []
    for source in SOURCES:
        try:
            return source, load_dataset(source, cache_dir=str(settings.raw_dir))
        except (OSError, ValueError, RuntimeError) as exc:
            errors.append(f"{source}: {type(exc).__name__}: {str(exc).splitlines()[0]}")
            print("dataset load failed -", errors[-1])
    raise SystemExit("could not load FOLIO from any source:\n" + "\n".join(errors))


def split_lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def examine(row: Mapping[str, Any], settings: Settings) -> ExamineRecord:
    label = row["label"]
    rec: ExamineRecord = {"id": row["id"], "label": label, "stage": "ok"}
    try:
        premises = [parse(t) for t in split_lines(row["premises-FOL"])]
        conclusion = parse(row["conclusion-FOL"].strip())
        tptp = to_tptp(premises, conclusion, row["id"])
        lean = to_lean(premises, conclusion, row["id"])
    except UnsupportedFormulaError as exc:
        return {**rec, "stage": "unsupported", "reason": str(exc)}
    truth = "valid" if label == "True" else "not_valid"
    rec["tptp"], rec["lean_statement"] = tptp, lean
    limit = settings.prover_limit

    with with_tptp_file(tptp) as path:
        res = race_vampire(path, limit)
    expected = "Theorem" if truth == "valid" else "CounterSatisfiable"
    if res.status != expected:
        reason = f"vampire status {res.status}, expected {expected}"
        return {**rec, "stage": "disagree", "reason": reason}
    rec["status_seconds"] = round(res.seconds, 3)

    if label == "False":
        with with_tptp_file(to_tptp(premises, Not(conclusion), row["id"])) as path:
            refuted = run_vampire(path, "casc", limit)
        if refuted.status != "Theorem":
            reason = f"{DISAGREE_NOT_REFUTED} {refuted.status}"
            return {**rec, "stage": "disagree", "reason": reason}

    if truth == "not_valid":
        with with_tptp_file(tptp) as path:
            fmb = run_vampire_fmb(path, limit)
        size = fmb_domain_size(fmb.stdout) if fmb.status == "CounterSatisfiable" else None
        if size is None:
            return {**rec, "stage": "no_model", "reason": f"fmb status {fmb.status}"}
        rec["ref_model_size"] = size
    else:
        rec["ref_model_size"] = None
    return rec
