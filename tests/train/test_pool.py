from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from reas.dataset import tptp
from reas.jsonl import write_jsonl
from reas.train.pool import problem_base, tptp_pool

if TYPE_CHECKING:
    from reas.config import Settings
    from reas.dataset.tptp import Candidate
    from reas.records import FormulaRow, TptpExamineRecord

HEADER = """\
% File     : {name} : TPTP v10.0.0.
% Status   : Theorem
% Rating   : 0.00 v10.0.0
% Syntax   : Number of formulae    :    2 (   1 unt;   0 def)
%            Number of atoms       :    2 (   0 equ)
% SPC      : FOF_THM_RFO_SEQ

"""


def write_problem(settings: Settings, name: str) -> None:
    path = settings.tptp_dir / "Problems" / name[:3] / f"{name}.p"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(HEADER.format(name=name) + "fof(a, axiom, p(a)).\nfof(c, conjecture, q(a)).\n")


def tptp_row(cand: Candidate) -> FormulaRow:
    return {
        "id": cand.name,
        "tptp_name": cand.name,
        "premises_fol": ["p"],
        "conclusion_fol": "q",
        "label": "True",
        "kind": "entailed",
        "truth": "valid",
        "lean_statement": "",
        "tptp": "",
        "ref_model_size": None,
    }


@pytest.fixture
def fake_examine(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake(cand: Candidate, settings: Settings) -> TptpExamineRecord:  # noqa: ARG001
        return {"id": cand.name, "label": "True", "stage": "ok", "row": tptp_row(cand)}

    monkeypatch.setattr(tptp, "examine", fake)
    monkeypatch.setattr(
        tptp, "find_countermodel", lambda *_: tptp.Countermodel("Timeout", None, "vampire")
    )


@pytest.mark.parametrize(
    ("name", "base"),
    [("GEO248+3", "GEO248"), ("GEO248+3-nm", "GEO248"), ("SET001+1", "SET001")],
)
def test_problem_base_strips_formulation_and_twin_suffix(name: str, base: str) -> None:
    assert problem_base(name) == base


@pytest.mark.usefixtures("fake_examine")
def test_tptp_pool_has_no_variant_of_an_eval_problem(settings: Settings) -> None:
    for name in ("GEO248+1", "GEO248+2", "SET001+1", "SET001+3", "SET050+1", "GRP001+1"):
        write_problem(settings, name)
    eval_rows = [{"id": "GEO248+3"}, {"id": "SET001+2"}, {"id": "SET001+2-nm"}]
    write_jsonl(settings.for_suite("tptp").formulas_path, eval_rows)
    pool = tptp_pool(replace(settings, per_band=10, dataset_workers=1))
    assert sorted(r["id"] for r in pool.drawn.rows) == ["GRP001+1", "SET050+1"]
    assert (pool.candidates, pool.eval_variants) == (6, 4)
