import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from reas.dataset import tptp
from reas.dataset.tptp import Candidate, band_of, build_tptp, examine, read_candidate
from reas.fol import parse
from reas.jsonl import read_jsonl
from reas.provers.runner import run_vampire, with_tptp_file

if TYPE_CHECKING:
    from reas.config import Settings
    from reas.records import FormulaRow, TptpExamineRecord

BODY = "fof(a, axiom, p(a)).\nfof(c, conjecture, q(a))."
HEADER = """\
% File     : {name} : TPTP v10.0.0.
% Status   : {status}
% Rating   : {rating}
% Syntax   : Number of formulae    :    {formulae} (   1 unt;   0 def)
%            Number of atoms       :    {atoms} (   0 equ)
% SPC      : FOF_THM_RFO_SEQ

"""


DEFAULTS: dict[str, Any] = {
    "status": "Theorem",
    "rating": "0.00 v10.0.0",
    "formulae": 2,
    "atoms": 2,
    "body": BODY,
}


def write_problem(settings: Settings, name: str, **fields: Any) -> Path:
    values = {**DEFAULTS, **fields}
    path = settings.tptp_dir / "Problems" / name[:3] / f"{name}.p"
    path.parent.mkdir(parents=True, exist_ok=True)
    header = HEADER.format(
        name=name, **{k: values[k] for k in ("status", "rating", "formulae", "atoms")}
    )
    path.write_text(header + values["body"] + "\n")
    return path


@pytest.mark.parametrize(
    ("rating", "band"),
    [
        (0.0, "0.0"),
        (0.04, "0.0"),
        (0.09, "0.0"),
        (0.1, "0.1"),
        (0.29, "0.2"),
        (0.3, "0.3"),
        (0.7, "0.7"),
        (0.99, "0.9"),
        (1.0, "1.0"),
    ],
)
def test_band_of(rating: float, band: str) -> None:
    assert band_of(rating) == band


def test_candidate_fields(settings: Settings) -> None:
    path = write_problem(settings, "SET012+1", rating="0.57 v10.0.0, 0.50 v9.0.0", atoms=9)
    cand = read_candidate(path, settings)
    assert cand == Candidate("SET012+1", "SET", "Theorem", 0.57, "0.5", 9, path)


@pytest.mark.parametrize(
    "changes",
    [
        {"status": "Satisfiable"},
        {"status": "ContradictoryAxioms"},
        {"rating": "?"},
        {"formulae": 41},
        {"atoms": 151},
        {"body": "fof(a, axiom, p).\nfof(c, conjecture, q).\nfof(d, conjecture, r)."},
        {"body": "fof(a, axiom, p)."},
    ],
)
def test_candidate_rejections(settings: Settings, changes: dict[str, Any]) -> None:
    path = write_problem(settings, "SET012+1", **changes)
    assert read_candidate(path, settings) is None


def test_candidate_limits_are_inclusive(settings: Settings) -> None:
    path = write_problem(settings, "SET012+1", formulae=40, atoms=150)
    assert read_candidate(path, settings) is not None


def test_used_hypotheses_are_sorted_numerically() -> None:
    proof = """\
fof(f1,axiom,(p),file('/tmp/vm_x.p','h10')).
fof(f2,axiom,(q),file('/tmp/vm_x.p','h2')).
fof(f4,conjecture,(r),file('/tmp/vm_x.p','c')).
fof(f5,plain,(s),inference(cnf_transformation,[],[f2])).
"""
    assert tptp.used_hypotheses(proof) == ["h2", "h10"]
    assert tptp.used_hypotheses("no proof") == []


def fake_row(cand: Candidate) -> FormulaRow:
    return {
        "id": cand.name,
        "suite": "tptp",
        "tptp_name": cand.name,
        "domain": cand.domain,
        "rating": cand.rating,
        "band": cand.band,
        "n_premises": 1,
        "n_atoms": cand.n_atoms,
        "hint": [],
        "premises_fol": ["p"],
        "conclusion_fol": "q",
        "label": "True" if cand.status == "Theorem" else "Uncertain",
        "kind": "entailed" if cand.status == "Theorem" else "open",
        "truth": "valid" if cand.status == "Theorem" else "not_valid",
        "lean_statement": "",
        "tptp": "",
        "ref_model_size": None,
    }


@pytest.fixture
def fake_examine(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []

    def fake(cand: Candidate, settings: Settings) -> TptpExamineRecord:  # noqa: ARG001
        calls.append(cand.name)
        if "BAD" in cand.name:
            return {"id": cand.name, "label": "True", "stage": "lean", "reason": "broken"}
        return {"id": cand.name, "label": "True", "stage": "ok", "row": fake_row(cand)}

    monkeypatch.setattr(tptp, "examine", fake)
    monkeypatch.setattr(
        tptp, "find_countermodel", lambda *_: tptp.Countermodel("Timeout", None, "vampire")
    )
    return calls


@pytest.mark.usefixtures("fake_examine")
def test_quota_is_refilled_after_exclusions(settings: Settings) -> None:
    for i in range(1, 4):
        write_problem(settings, f"SET00{i}+BAD")
    for i in range(1, 6):
        write_problem(settings, f"SET1{i}0+1")
    config = replace(settings, per_band=3, max_per_domain=10, dataset_workers=1)
    build_tptp(config)
    rows = read_jsonl(config.for_suite("tptp").formulas_path)
    assert len(rows) == 3
    assert not any("BAD" in r["id"] for r in rows)
    excluded = read_jsonl(config.for_suite("tptp").excluded_path)
    drawn = [r for r in excluded if r["stage"] != tptp.NEAR_MISS_STAGE]
    assert all(r["stage"] == "lean" and "BAD" in r["id"] for r in drawn)


@pytest.mark.usefixtures("fake_examine")
def test_domain_cap_per_band_and_kind(settings: Settings) -> None:
    for i in range(6):
        write_problem(settings, f"SET10{i}+1")
    write_problem(settings, "GRP100+1")
    write_problem(settings, "GRP101+1")
    write_problem(settings, "SET200+1", status="CounterSatisfiable")
    config = replace(settings, per_band=4, per_band_not_valid=4, max_per_domain=2)
    build_tptp(config)
    rows = read_jsonl(config.for_suite("tptp").formulas_path)
    valid = [r for r in rows if r["truth"] == "valid"]
    assert sorted(r["domain"] for r in valid) == ["GRP", "GRP", "SET", "SET"]
    assert [r["id"] for r in rows if r["truth"] == "not_valid"] == ["SET200+1"]


@pytest.mark.usefixtures("fake_examine")
def test_quotas_are_separate_per_band_and_kind(settings: Settings) -> None:
    for i in range(3):
        write_problem(settings, f"SET00{i}+1", rating="0.00")
        write_problem(settings, f"GRP00{i}+1", rating="0.95")
        write_problem(settings, f"NUM00{i}+1", status="CounterSatisfiable", rating="0.00")
    config = replace(settings, per_band=2, per_band_not_valid=1, max_per_domain=9)
    build_tptp(config)
    stats = json.loads(config.for_suite("tptp").stats_path.read_text())
    assert list(stats["candidates_per_band"]) == [f"{i / 10:.1f}" for i in range(11)]
    assert stats["candidates_per_band"]["0.0"] == 6
    assert stats["candidates_per_band"]["0.9"] == 3
    assert stats["selected_per_band"]["0.0"] == {"entailed": 2, "open": 1}
    assert stats["selected_per_band"]["0.9"] == {"entailed": 2, "open": 0}
    assert stats["selected_per_kind"] == {"entailed": 4, "open": 1}


def test_rerun_is_cache_only_and_identical(settings: Settings, fake_examine: list[str]) -> None:
    for i in range(5):
        write_problem(settings, f"SET00{i}+1")
        write_problem(settings, f"BAD00{i}+1", rating="0.50")
    config = replace(settings, per_band=2, max_per_domain=9)
    suite = config.for_suite("tptp")
    build_tptp(config)
    first = {
        p: p.read_bytes() for p in (suite.formulas_path, suite.excluded_path, suite.stats_path)
    }
    fake_examine.clear()
    build_tptp(config)
    assert fake_examine == []
    for path, content in first.items():
        assert path.read_bytes() == content


@pytest.mark.usefixtures("fake_examine")
def test_selection_depends_on_seed_only(settings: Settings) -> None:
    for i in range(12):
        write_problem(settings, f"SET0{i:02d}+1")
    ids = []
    for seed in (1, 1, 2):
        config = replace(settings, per_band=3, max_per_domain=9, seed=seed)
        tptp_cache = config.tptp_cache_path
        tptp_cache.unlink(missing_ok=True)
        build_tptp(config)
        ids.append([r["id"] for r in read_jsonl(config.for_suite("tptp").formulas_path)])
    assert ids[0] == ids[1]
    assert ids[0] != ids[2]


def test_unsupported_problem_is_excluded_with_reason(settings: Settings) -> None:
    path = write_problem(settings, "SET001+1", body="fof(c, conjecture, $true).")
    cand = read_candidate(path, settings)
    assert cand is not None
    rec = examine(cand, settings)
    assert rec["stage"] == "unsupported"
    assert "$true" in rec["reason"]


@pytest.mark.needs_lean
@pytest.mark.needs_vampire
def test_theorem_row_has_contract_fields_and_hint(settings: Settings) -> None:
    body = (
        "fof(a, axiom, ! [X] : (p(X) => q(X))).\n"
        "fof(b, axiom, r(b)).\n"
        "fof(c, axiom, p(a)).\n"
        "fof(g, conjecture, q(a))."
    )
    path = write_problem(settings, "SET001+1", body=body, formulae=4, atoms=6)
    cand = read_candidate(path, settings)
    assert cand is not None
    rec = examine(cand, replace(settings, prover_limit=20))
    assert rec["stage"] == "ok"
    row = rec["row"]
    assert row["hint"] == ["h1", "h3"]
    assert (row["truth"], row["kind"], row["label"]) == ("valid", "entailed", "True")
    assert row["n_premises"] == 3
    assert row["ref_model_size"] is None
    assert [parse(p, extended=True) for p in row["premises_fol"]]
    assert "fof(h1, axiom" in row["tptp"]


@pytest.mark.needs_lean
@pytest.mark.needs_vampire
def test_counter_satisfiable_row_gets_a_reference_model(settings: Settings) -> None:
    body = "fof(a, axiom, p(a)).\nfof(c, conjecture, ? [X] : (p(X) & X != a))."
    path = write_problem(settings, "SET002+1", status="CounterSatisfiable", body=body)
    cand = read_candidate(path, settings)
    assert cand is not None
    rec = examine(cand, replace(settings, reference_limit=20))
    assert rec["stage"] == "ok"
    assert rec["row"]["truth"] == "not_valid"
    assert rec["row"]["ref_model_size"] == 2
    assert rec["row"]["model_finder"] == "mace4"


@pytest.mark.needs_lean
@pytest.mark.needs_vampire
def test_a_status_that_vampire_contradicts_is_excluded(settings: Settings) -> None:
    body = "fof(a, axiom, p(a)).\nfof(c, conjecture, q(a))."
    path = write_problem(settings, "SET003+1", status="Theorem", body=body)
    cand = read_candidate(path, settings)
    assert cand is not None
    rec = examine(cand, replace(settings, prover_limit=20))
    assert rec["stage"] == "disagree"


THEOREM_BODY = (
    "fof(a, axiom, ! [X] : (p(X) => q(X))).\n"
    "fof(b, axiom, r(b)).\n"
    "fof(c, axiom, p(a)).\n"
    "fof(g, conjecture, q(a))."
)


def theorem_row() -> FormulaRow:
    row = fake_row(Candidate("SET001+1", "SET", "Theorem", 0.0, "0.0", 6, Path()))
    row["premises_fol"] = ["∀x (p(x) → q(x))", "r(b)", "p(a)"]
    row["conclusion_fol"] = "q(a)"
    row["hint"] = ["h1", "h3"]
    return row


def test_near_miss_order_is_deterministic_per_problem(settings: Settings) -> None:
    row = theorem_row()
    config = replace(settings, near_miss_tries=2)
    first = tptp.near_miss_order(row, config)
    assert sorted(first) == ["h1", "h3"]
    assert tptp.near_miss_order(row, config) == first
    assert tptp.near_miss_order(row, replace(config, near_miss_tries=1)) == first[:1]


def test_near_miss_row_renumbers_the_remaining_hypotheses() -> None:
    twin = tptp.near_miss_row(theorem_row(), "h1")
    assert twin["id"] == "SET001+1-nm"
    assert (twin["kind"], twin["label"], twin["truth"]) == ("near_miss", "Uncertain", "not_valid")
    assert twin["dropped"] == "h1"
    assert twin["premises_fol"] == ["r(b)", "p(a)"]
    assert (twin["n_premises"], twin["n_atoms"], twin["hint"]) == (2, 3, [])
    assert "fof(h2, axiom" in twin["tptp"]
    assert "fof(h3" not in twin["tptp"]
    assert "(h2 :" in twin["lean_statement"]
    assert "(h3 :" not in twin["lean_statement"]
    assert twin["tptp_name"] == "SET001+1"


@pytest.mark.needs_lean
@pytest.mark.needs_vampire
def test_dropping_a_used_premise_gives_a_not_valid_twin(settings: Settings) -> None:
    path = write_problem(settings, "SET001+1", body=THEOREM_BODY, formulae=4, atoms=6)
    cand = read_candidate(path, settings)
    assert cand is not None
    config = replace(settings, prover_limit=20, near_miss_limit=20, near_miss_tries=2)
    rec = examine(cand, config)
    assert rec["stage"] == "ok"
    found = tptp._search_twins(rec["row"], {}, config, 1)  # noqa: SLF001
    assert found.rows
    twin = found.rows[0]
    assert twin["n_premises"] == 2
    assert twin["ref_model_size"] is not None
    assert tptp._elaboration_error(twin["lean_statement"], config) is None  # noqa: SLF001
    with with_tptp_file(twin["tptp"]) as tptp_path:
        assert run_vampire(tptp_path, "casc_sat", 20).status == "CounterSatisfiable"


@pytest.mark.needs_vampire
def test_twin_search_is_cache_only_on_rerun(settings: Settings) -> None:
    row = theorem_row()
    config = replace(settings, near_miss_limit=20, near_miss_tries=2)
    first = tptp._search_twins(row, {}, config, 1)  # noqa: SLF001
    cache = {r["id"]: r for r in first.fresh}
    again = tptp._search_twins(row, cache, config, 1)  # noqa: SLF001
    assert again.fresh == []
    assert again.rows == first.rows


def test_twin_search_retries_longer_before_a_twin_is_excluded(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        tptp, "find_countermodel", lambda *_: tptp.Countermodel("Timeout", None, "vampire")
    )
    config = replace(
        settings,
        near_miss_tries=2,
        near_miss_limit=60,
        hard_near_miss_tries=2,
        hard_near_miss_limit=300,
    )
    with ThreadPoolExecutor(1) as pool:
        twins = tptp.near_misses([theorem_row()], pool, config)
    assert twins.rows == []
    assert [(r["id"], r["reason"]) for r in twins.excluded] == [
        ("SET001+1-nm", "model search status Timeout")
    ] * 2
    assert [r["limit"] for r in read_jsonl(config.near_miss_cache_path)] == [60, 60, 300, 300]


def test_twins_fill_a_band_up_to_its_valid_count(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    def found_unless_hard(tptp_text: str, _limit: float) -> tptp.Countermodel:
        if "SET007" in tptp_text:
            return tptp.Countermodel("Timeout", None, "vampire")
        return tptp.Countermodel("CounterSatisfiable", 2, "mace4")

    monkeypatch.setattr(tptp, "find_countermodel", found_unless_hard)
    parent = theorem_row()
    without_hint = theorem_row()
    without_hint["id"], without_hint["hint"] = "SET009+1", []
    hard = theorem_row()
    hard["id"] = "SET007+1"
    native = theorem_row()
    native["id"], native["truth"] = "SET005+1", "not_valid"
    config = replace(settings, near_miss_tries=2)

    def twin_ids(rows: list[FormulaRow]) -> list[str]:
        with ThreadPoolExecutor(1) as pool:
            return [r["id"] for r in tptp.near_misses(rows, pool, config).rows]

    assert twin_ids([parent, without_hint]) == ["SET001+1-nm", "SET009+1-nm"]
    assert twin_ids([parent, hard]) == ["SET001+1-nm", "SET001+1-nm2"]
    assert twin_ids([parent, without_hint, native]) == ["SET001+1-nm"]


def test_spare_problems_fill_a_band_its_own_problems_cannot(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    def found_unless_own(tptp_text: str, _limit: float) -> tptp.Countermodel:
        if "SET001" in tptp_text:
            return tptp.Countermodel("Timeout", None, "vampire")
        return tptp.Countermodel("CounterSatisfiable", 2, "mace4")

    monkeypatch.setattr(tptp, "find_countermodel", found_unless_own)
    spare = theorem_row()
    spare["id"] = "SET008+1"
    config = replace(settings, near_miss_tries=2)
    with ThreadPoolExecutor(1) as pool:
        twins = tptp.near_misses([theorem_row()], pool, config, lambda _band: iter([spare]))
    assert [r["id"] for r in twins.rows] == ["SET008+1-nm"]
