from typing import TYPE_CHECKING

from reas.fol import parse
from reas.fol.lean import to_lean
from reas.fol.tptp import to_tptp
from reas.llm.prompts import SYSTEM_HYBRID

if TYPE_CHECKING:
    from reas.config import Settings

THESIS_EXAMPLE = (
    [
        "Chevrolet(luminaAPV)",
        "Chevrolet(astro) ∧ Van(astro)",
        "∀x (Chevrolet(x) → Car(x) ⊕ Van(x))",
    ],
    "Van(astro)",
    "astro_van",
)


def write_listings(settings: Settings) -> None:
    premises, conclusion, name = THESIS_EXAMPLE
    ps = [parse(p) for p in premises]
    c = parse(conclusion)
    settings.listings_dir.mkdir(parents=True, exist_ok=True)
    (settings.listings_dir / "prompt_hybrid.txt").write_text(SYSTEM_HYBRID + "\n")
    (settings.listings_dir / "example.lean").write_text(to_lean(ps, c, name))
    (settings.listings_dir / "example.p").write_text(to_tptp(ps, c, name))
