from typing import TYPE_CHECKING, cast

import pytest

from reas.report.tptp_data import Inputs, hybrid_system, prover_system
from reas.report.tptp_portfolio import (
    available,
    members,
    portfolio_numbers,
    portfolio_plot,
    portfolio_table,
    race,
)

if TYPE_CHECKING:
    from pathlib import Path

    from reas.records import AtpRow, AttemptRow, FormulaRow

IDS = frozenset({"p1", "p2", "p3", "p4", "p5"})
LIMIT = 60.0


def _formula(fid: str, band: str) -> FormulaRow:
    return cast("FormulaRow", {"id": fid, "band": band})


def _atp(fid: str, seconds: float | None) -> AtpRow:
    solved = seconds is not None
    return {
        "id": fid,
        "status": "x",
        "verdict": "valid" if solved else "none",
        "seconds": seconds if seconds is not None else LIMIT,
        "correct": solved,
        "limit": LIMIT,
    }


def _line(fid: str, *, accepted: bool) -> AttemptRow:
    return cast(
        "AttemptRow",
        {
            "id": fid,
            "attempt": 1,
            "claimed_verdict": "valid",
            "check_category": "ok" if accepted else "unsolved",
            "check_message": "",
            "llm_seconds": 2.0,
            "check_seconds": 1.0,
            "input_tokens": 1,
            "output_tokens": 1,
            "cost_usd": 0.5,
            "served_by": None,
            "accepted": accepted,
            "reply": "",
            "reasoning": None,
            "finish_reason": "stop",
            "feedback": "error",
        },
    )


@pytest.fixture
def inputs() -> Inputs:
    vampire = prover_system(
        "Vampire",
        [_atp("p1", 1.0), _atp("p2", 2.0), _atp("p3", None), _atp("p4", None), _atp("p5", None)],
    )
    eprover = prover_system(
        "E",
        [_atp("p1", None), _atp("p2", 3.0), _atp("p3", 4.0), _atp("p4", None), _atp("p5", None)],
    )
    flash = hybrid_system(
        "Flash",
        "Flash hybrid",
        {
            "p1": [_line("p1", accepted=False)],
            "p3": [_line("p3", accepted=True)],
            "p4": [_line("p4", accepted=True)],
            "p5": [_line("p5", accepted=False)],
        },
    )
    return Inputs(
        formulas=[
            _formula("p1", "0.1"),
            _formula("p2", "0.1"),
            _formula("p3", "0.1"),
            _formula("p4", "0.5"),
            _formula("p5", "0.5"),
        ],
        stats={},
        provers=[vampire, eprover],
        sweep={},
        hybrids={"deepseek-v4.1-flash": flash},
        verdicts={},
    )


def test_race_takes_the_first_verified_answer(inputs: Inputs) -> None:
    provers, models = members(inputs, LIMIT)
    assert race(provers, IDS, LIMIT).solved == {"p1", "p2", "p3"}
    row = race([*provers, *models], IDS, LIMIT)
    assert row.solved == {"p1", "p2", "p3", "p4"}
    assert row.by_model == 2
    assert row.mean == pytest.approx((1 + 2 + 3 + 3) / 4)


def test_race_bills_a_model_until_another_member_answers(inputs: Inputs) -> None:
    provers, models = members(inputs, LIMIT)
    row = race([*provers, *models], IDS, LIMIT)
    assert row.cost == pytest.approx(0.5 * 1 / 3 + 0.5 + 0.5 + 0.5)


def test_race_drops_model_answers_past_the_limit_and_bills_up_to_it(inputs: Inputs) -> None:
    provers, models = members(inputs, 1.5)
    row = race([*provers, *models], IDS, 1.5)
    assert row.by_model == 0
    assert "p4" not in row.solved
    assert row.cost == pytest.approx(0.5 * 1 / 3 + 3 * 0.5 * 1.5 / 3)


def test_numbers_table_and_plot(inputs: Inputs, tmp_path: Path) -> None:
    assert available(inputs)
    out = portfolio_numbers(inputs, (LIMIT, LIMIT))
    assert out["tptpProversSolvedLong"] == "3"
    assert out["tptpProversWithFlashSolvedLong"] == "4"
    assert out["tptpProversWithFlashByModelLong"] == "2"
    assert out["tptpAllSolvedShort"] == "4"
    path = tmp_path / "portfolio.tex"
    portfolio_table(path, inputs, (LIMIT, LIMIT))
    body = path.read_text()
    rows = [line for line in body.splitlines() if line.count("&") == 6 and "Solved" not in line]
    solved = [int(line.split("&")[3]) for line in rows]
    assert solved
    assert solved == sorted(solved, reverse=True)
    assert body.index("Vampire and E &") > body.index("Vampire, E and DeepSeek Flash")
    plot = tmp_path / "band.dat"
    portfolio_plot(plot, inputs, LIMIT)
    lines = plot.read_text().splitlines()
    assert lines[0] == "band Vampire Provers ProversWithFlash All"
    assert len(lines) == 3
