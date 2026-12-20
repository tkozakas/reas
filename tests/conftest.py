import shutil
from collections.abc import Callable
from typing import TYPE_CHECKING

import pytest

from reas.config import Settings
from reas.fol import parse
from reas.fol.lean import to_lean
from reas.fol.tptp import to_tptp
from reas.records import FormulaRow

if TYPE_CHECKING:
    from pathlib import Path

BINARY_MARKERS = {
    "needs_lean": "lean",
    "needs_vampire": "vampire",
    "needs_eprover": "eprover",
}
CHEVROLET = [
    "Chevrolet(luminaAPV)",
    "Chevrolet(astro) ∧ Van(astro)",
    "∀x (Chevrolet(x) → Car(x) ⊕ Van(x))",
]
ZELDA = [
    "JapaneseMade(zelda)",
    "∀x (Top10(x) → JapaneseMade(x))",
    "∀x (Sold(x) → Top10(x))",
    "Sold(zelda)",
]

type RowFactory = Callable[[str, str], FormulaRow]


def pytest_configure(config: pytest.Config) -> None:
    for marker, binary in BINARY_MARKERS.items():
        config.addinivalue_line("markers", f"{marker}: needs {binary} on PATH")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        for marker, binary in BINARY_MARKERS.items():
            if marker in item.keywords and shutil.which(binary) is None:
                item.add_marker(pytest.mark.skip(reason=f"{binary} not on PATH"))


@pytest.fixture
def chevrolet_premises() -> list[str]:
    return list(CHEVROLET)


@pytest.fixture
def chevrolet_conclusion() -> str:
    return "Van(astro)"


@pytest.fixture
def zelda_premises() -> list[str]:
    return list(ZELDA)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings.load(root=tmp_path)


@pytest.fixture
def example_row() -> RowFactory:
    def make(conclusion: str, truth: str) -> FormulaRow:
        ps = [parse(p) for p in CHEVROLET]
        c = parse(conclusion)
        return {
            "id": "test_row",
            "story_id": 1,
            "premises_fol": CHEVROLET,
            "conclusion_fol": conclusion,
            "label": "True" if truth == "valid" else "False",
            "kind": "entailed" if truth == "valid" else "refuted",
            "truth": truth,
            "lean_statement": to_lean(ps, c, "row"),
            "tptp": to_tptp(ps, c, "row"),
            "ref_model_size": None,
        }

    return make
