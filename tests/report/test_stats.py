from reas.report.stats import pct


def test_pct_of_zero_is_not_available() -> None:
    assert pct(0, 0) == "n/a"
