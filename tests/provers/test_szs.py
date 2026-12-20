import pytest

from reas.provers import fmb_domain_size, parse_status, verdict_of


def test_parse_status_reads_the_szs_line() -> None:
    assert parse_status("% SZS status Theorem for x\n") == "Theorem"


def test_parse_status_without_a_line_is_unknown() -> None:
    assert parse_status("Time limit reached") == "Unknown"


@pytest.mark.parametrize(
    ("status", "verdict"),
    [
        ("Theorem", "valid"),
        ("ContradictoryAxioms", "valid"),
        ("CounterSatisfiable", "not_valid"),
        ("GaveUp", "none"),
        ("Timeout", "none"),
    ],
)
def test_verdict_of(status: str, verdict: str) -> None:
    assert verdict_of(status) == verdict


def test_fmb_domain_size_is_the_largest_element() -> None:
    out = "fof(declare_$i1,type,fmb_$i_1: $i).\nfof(declare_$i2,type,fmb_$i_2: $i).\n"
    assert fmb_domain_size(out) == 2


def test_fmb_domain_size_is_none_without_elements() -> None:
    assert fmb_domain_size("% SZS status CounterSatisfiable") is None
