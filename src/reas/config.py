import os
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

ROOT_ENV = "REAS_ROOT"


def find_root() -> Path:
    override = os.environ.get(ROOT_ENV)
    if override:
        return Path(override)
    cwd = Path.cwd()
    for candidate in (cwd, *cwd.parents):
        if (candidate / "pyproject.toml").exists():
            return candidate
    return cwd


SUITES = ("folio", "tptp")
TRAIN_SUITE = "train"
# TPTP problems whose status nobody has settled, so they have no truth to score against.
UNSETTLED_SUITE = "unsettled"
FEEDBACK_MODES = ("error", "none", "hint")


@dataclass(frozen=True)
class Settings:
    root: Path
    suite: str = "folio"
    prover_limit: int = 60
    limit_sweep: tuple[float, ...] = (0.1, 0.3, 1.0, 3.0, 10.0, 30.0, 60.0, 1000.0)
    # The longer time per problem in the comparisons, cut from the longest sweep run.
    long_time_limit: float = 900.0
    check_timeout: int = 60
    max_attempts: int = 5
    feedback: str = "error"
    message_limit: int = 2000
    max_output_tokens: int = 16000
    request_timeout: int = 600
    transport_retries: int = 3
    llm_workers: int = 4
    prover_workers: int = 4
    dataset_workers: int = 8
    per_kind: int = 100
    per_band: int = 10
    per_band_not_valid: int = 10
    max_formulas: int = 40
    max_atoms: int = 150
    max_per_domain: int = 3
    reference_limit: int = 300
    near_miss_limit: int = 60
    near_miss_tries: int = 6
    hard_near_miss_limit: int = 900
    hard_near_miss_tries: int = 8
    tptp_version: str = "v10.0.0"
    seed: int = 42

    def __post_init__(self) -> None:
        known = (*SUITES, TRAIN_SUITE, UNSETTLED_SUITE)
        if self.suite not in known:
            raise SystemExit(f"Unknown suite {self.suite!r}. Known: {', '.join(known)}.")
        if self.feedback not in FEEDBACK_MODES:
            raise SystemExit(
                f"Unknown feedback {self.feedback!r}. Known: {', '.join(FEEDBACK_MODES)}."
            )

    @classmethod
    def load(cls, **overrides: object) -> Settings:
        changes: dict[str, Any] = {
            key: value for key, value in overrides.items() if value is not None
        }
        return replace(cls(root=find_root()), **changes)

    def for_suite(self, suite: str) -> Settings:
        return replace(self, suite=suite)

    @property
    def data_dir(self) -> Path:
        return self.root / "data"

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def tptp_dir(self) -> Path:
        return self.raw_dir / "tptp" / f"TPTP-{self.tptp_version}"

    @property
    def suite_dir(self) -> Path:
        return self.data_dir / self.suite

    @property
    def runs_dir(self) -> Path:
        return self.suite_dir / "runs"

    @property
    def atp_dir(self) -> Path:
        return self.suite_dir / "atp"

    @property
    def formulas_path(self) -> Path:
        return self.suite_dir / "formulas.jsonl"

    @property
    def excluded_path(self) -> Path:
        return self.suite_dir / "excluded.jsonl"

    @property
    def stats_path(self) -> Path:
        return self.suite_dir / "stats.json"

    @property
    def tools_path(self) -> Path:
        return self.data_dir / "tools.json"

    @property
    def cache_path(self) -> Path:
        return self.raw_dir / "examine_cache.jsonl"

    @property
    def tptp_cache_path(self) -> Path:
        return self.raw_dir / "tptp_examine_cache.jsonl"

    @property
    def near_miss_cache_path(self) -> Path:
        return self.raw_dir / "tptp_near_miss_cache.jsonl"

    @property
    def generated_dir(self) -> Path:
        return self.root / "docs" / "generated"

    @property
    def tables_dir(self) -> Path:
        return self.generated_dir / "tables"

    @property
    def plots_dir(self) -> Path:
        return self.generated_dir / "plots"

    @property
    def listings_dir(self) -> Path:
        return self.generated_dir / "listings"

    @property
    def numbers_path(self) -> Path:
        return self.generated_dir / "numbers.tex"

    @property
    def lean_out_dir(self) -> Path:
        return self.root / "lean" / "out"

    @property
    def env_path(self) -> Path:
        return self.root / ".env"
