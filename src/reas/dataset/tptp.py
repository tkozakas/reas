import itertools
import json
import random
import re
import subprocess
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from reas.checking.lean import build_file, find_lean
from reas.fol import Formula, UnsupportedFormulaError, parse, render_fol
from reas.fol.lean import to_lean
from reas.fol.syntax import atom_count
from reas.fol.tptp import to_tptp
from reas.fol.tptp_reader import Problem, read_problem
from reas.jsonl import append_jsonl, write_jsonl
from reas.provers.runner import run_mace4, run_vampire, run_vampire_fmb, with_tptp_file
from reas.provers.szs import VALID_STATUSES, fmb_domain_size, mace4_domain_size
from reas.records import (
    UNKNOWN_TRUTH,
    ExcludedRow,
    FormulaRow,
    NearMissRecord,
    TptpExamineRecord,
    load_near_miss,
    load_tptp_examined,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator, Mapping

    from reas.config import Settings

SUITE = "tptp"
PROBLEM_GLOB = "Problems/*/*+*.p"
BANDS = tuple(f"{i / 10:.1f}" for i in range(11))
RATING_STEPS = 100
BAND_STEPS = 10
PROGRESS_EVERY = 10
NEAR_MISS_SUFFIX = "-nm"
NEAR_MISS_KIND = "near_miss"
NEAR_MISS_STAGE = "near_miss"


class Outcome(NamedTuple):
    label: str
    kind: str
    truth: str


OUTCOMES = {
    "Theorem": Outcome("True", "entailed", "valid"),
    "CounterSatisfiable": Outcome("Uncertain", "open", "not_valid"),
}
# TPTP marks a problem Unknown when no system has settled it and Open when mathematics has not.
UNSETTLED_OUTCOMES = {
    "Unknown": Outcome("Unknown", "unknown", UNKNOWN_TRUTH),
    "Open": Outcome("Unknown", "unknown", UNKNOWN_TRUTH),
}
_ALL_OUTCOMES = OUTCOMES | UNSETTLED_OUTCOMES
_STATUS = re.compile(r"^% Status\s*:\s*(\w+)", re.MULTILINE)
_RATING = re.compile(r"^% Rating\s*:\s*(\d+\.\d+)", re.MULTILINE)
_FORMULAE = re.compile(r"Number of formulae\s*:\s*(\d+)")
_ATOMS = re.compile(r"Number of atoms\s*:\s*(\d+)")
_HEADER_END = re.compile(r"^[^%\s]", re.MULTILINE)
_CONJECTURE = re.compile(r"^fof\(\s*[^,]+,\s*conjecture\s*,", re.MULTILINE)
_USED_AXIOM = re.compile(r"file\('[^']*','(h\d+)'\)")
_LEAN_ERROR = re.compile(r"\d+:\d+: error.*")


@dataclass(frozen=True)
class Candidate:
    name: str
    domain: str
    status: str
    rating: float
    band: str
    n_atoms: int
    path: Path


def band_of(rating: float) -> str:
    steps = round(rating * RATING_STEPS)
    if steps >= RATING_STEPS:
        return BANDS[-1]
    return f"{steps // BAND_STEPS / BAND_STEPS:.1f}"


def _first_int(pattern: re.Pattern[str], header: str) -> int | None:
    m = pattern.search(header)
    return int(m.group(1)) if m else None


def read_candidate(
    path: Path, settings: Settings, outcomes: Mapping[str, Outcome] = OUTCOMES
) -> Candidate | None:
    text = path.read_text()
    end = _HEADER_END.search(text)
    header = text[: end.start()] if end else text
    status, rating = _STATUS.search(header), _RATING.search(header)
    formulae, atoms = _first_int(_FORMULAE, header), _first_int(_ATOMS, header)
    if status is None or rating is None or formulae is None or atoms is None:
        return None
    if status.group(1) not in outcomes:
        return None
    if formulae > settings.max_formulas or atoms > settings.max_atoms:
        return None
    if len(_CONJECTURE.findall(text)) != 1:
        return None
    value = float(rating.group(1))
    return Candidate(
        path.stem, path.parent.name, status.group(1), value, band_of(value), atoms, path
    )


def scan_candidates(settings: Settings) -> list[Candidate]:
    paths = sorted(settings.tptp_dir.glob(PROBLEM_GLOB))
    found = (read_candidate(p, settings) for p in paths)
    return [c for c in found if c is not None]


def library_funnel(settings: Settings) -> dict[str, int]:
    problems = list(settings.tptp_dir.glob("Problems/*/*.p"))
    first_order = sorted(settings.tptp_dir.glob(PROBLEM_GLOB))
    known = 0
    for path in first_order:
        text = path.read_text(errors="ignore")
        end = _HEADER_END.search(text)
        header = text[: end.start()] if end else text
        status = _STATUS.search(header)
        if status and status.group(1) in OUTCOMES and _RATING.search(header):
            known += 1
    return {"problems": len(problems), "first_order": len(first_order), "known": known}


def status_counts(paths: Iterable[Path], statuses: Iterable[str]) -> dict[str, int]:
    wanted = set(statuses)
    counts: Counter[str] = Counter()
    for path in paths:
        text = path.read_text(errors="ignore")
        end = _HEADER_END.search(text)
        status = _STATUS.search(text[: end.start()] if end else text)
        if status and status.group(1) in wanted:
            counts[status.group(1)] += 1
    return dict(counts)


def used_hypotheses(proof: str) -> list[str]:
    names = set(_USED_AXIOM.findall(proof))
    return sorted(names, key=lambda n: int(n[1:]))


def _elaboration_error(statement: str, settings: Settings) -> str | None:
    with tempfile.TemporaryDirectory(prefix="vm_lean_") as tmp:
        path = Path(tmp) / "statement.lean"
        path.write_text(build_file(statement, "sorry"))
        try:
            proc = subprocess.run(
                [find_lean(), str(path)],
                capture_output=True,
                text=True,
                timeout=settings.check_timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return f"lean did not finish within {settings.check_timeout} seconds"
    match = _LEAN_ERROR.search(proc.stdout + proc.stderr)
    return match.group().replace(str(path), "statement.lean") if match else None


def _roundtrip_error(formulas: Iterable[Formula], rendered: Iterable[str]) -> str | None:
    for formula, text in zip(formulas, rendered, strict=True):
        try:
            back = parse(text, extended=True)
        except UnsupportedFormulaError as exc:
            return f"rendered text does not parse: {exc}"
        if back != formula:
            return f"rendered text parses to a different formula: {text[:80]}"
    return None


def _rejected(cand: Candidate, stage: str, reason: str) -> TptpExamineRecord:
    outcome = _ALL_OUTCOMES[cand.status]
    return {"id": cand.name, "label": outcome.label, "stage": stage, "reason": reason}


def _row(
    cand: Candidate, problem: Problem, rendered: tuple[list[str], str], lean: str, tptp: str
) -> FormulaRow:
    outcome = _ALL_OUTCOMES[cand.status]
    return {
        "id": cand.name,
        "suite": SUITE,
        "tptp_name": cand.name,
        "domain": cand.domain,
        "rating": cand.rating,
        "band": cand.band,
        "n_premises": len(problem.premises),
        "n_atoms": cand.n_atoms,
        "hint": [],
        "premises_fol": rendered[0],
        "conclusion_fol": rendered[1],
        "label": outcome.label,
        "kind": outcome.kind,
        "truth": outcome.truth,
        "lean_statement": lean,
        "tptp": tptp,
        "ref_model_size": None,
    }


def _prove(row: FormulaRow, cand: Candidate, settings: Settings) -> TptpExamineRecord:
    with with_tptp_file(row["tptp"]) as path:
        res = run_vampire(path, "casc", settings.prover_limit)
    if res.status == "CounterSatisfiable":
        return _rejected(cand, "disagree", f"vampire status {res.status}, expected Theorem")
    if res.status in VALID_STATUSES:
        row["hint"] = used_hypotheses(res.stdout)
    return {"id": cand.name, "label": row["label"], "stage": "ok", "row": row}


class Countermodel(NamedTuple):
    status: str
    size: int | None
    finder: str


def find_countermodel(tptp: str, limit: float) -> Countermodel:
    with with_tptp_file(tptp) as path:
        mace4 = run_mace4(path, limit)
        size = mace4_domain_size(mace4.stdout) if mace4.status == "CounterSatisfiable" else None
        if size is not None:
            return Countermodel(mace4.status, size, "mace4")
        fmb = run_vampire_fmb(path, limit)
    size = fmb_domain_size(fmb.stdout) if fmb.status == "CounterSatisfiable" else None
    status = (
        fmb.status if size is not None or fmb.status != "CounterSatisfiable" else "NoDomainSize"
    )
    return Countermodel(status, size, "vampire")


def _find_model(row: FormulaRow, cand: Candidate, settings: Settings) -> TptpExamineRecord:
    found = find_countermodel(row["tptp"], settings.reference_limit)
    if found.size is None:
        return _rejected(cand, "no_model", f"model search status {found.status}")
    row["ref_model_size"] = found.size
    row["model_finder"] = found.finder
    return {"id": cand.name, "label": row["label"], "stage": "ok", "row": row}


def translate(cand: Candidate, settings: Settings) -> TptpExamineRecord:
    try:
        problem = read_problem(cand.path, settings.tptp_dir)
        formulas = [*problem.premises, problem.conjecture]
        rendered = [render_fol(f) for f in formulas]
        tptp = to_tptp(problem.premises, problem.conjecture, cand.name)
        lean = to_lean(problem.premises, problem.conjecture, cand.name)
    except (UnsupportedFormulaError, RecursionError) as exc:
        return _rejected(cand, "unsupported", str(exc) or type(exc).__name__)
    roundtrip = _roundtrip_error(formulas, rendered)
    if roundtrip is not None:
        return _rejected(cand, "roundtrip", roundtrip)
    elaboration = _elaboration_error(lean, settings)
    if elaboration is not None:
        return _rejected(cand, "lean", elaboration)
    row = _row(cand, problem, (rendered[:-1], rendered[-1]), lean, tptp)
    return {"id": cand.name, "label": row["label"], "stage": "ok", "row": row}


def examine(cand: Candidate, settings: Settings) -> TptpExamineRecord:
    rec = translate(cand, settings)
    row = rec.get("row")
    if row is None:
        return rec
    if cand.status == "Theorem":
        return _prove(row, cand, settings)
    return _find_model(row, cand, settings)


class Examiner:
    def __init__(self, settings: Settings, pool: ThreadPoolExecutor) -> None:
        self.settings = settings
        self.pool = pool
        self.cache: dict[str, TptpExamineRecord] = {}
        if settings.tptp_cache_path.exists():
            self.cache = {r["id"]: r for r in load_tptp_examined(settings.tptp_cache_path)}
        self.examined = 0

    def batch(self, cands: list[Candidate]) -> list[TptpExamineRecord]:
        todo = [c for c in cands if c.name not in self.cache]
        for rec in self.pool.map(lambda c: examine(c, self.settings), todo):
            self.cache[rec["id"]] = rec
            append_jsonl(self.settings.tptp_cache_path, rec)
            self.examined += 1
            if self.examined % PROGRESS_EVERY == 0:
                print(f"  examined {self.examined}")
        return [self.cache[c.name] for c in cands]


class Drawn(NamedTuple):
    rows: list[FormulaRow]
    visited: list[TptpExamineRecord]


class Twins(NamedTuple):
    rows: list[FormulaRow]
    excluded: list[ExcludedRow]
    without_hint: int


class _Search(NamedTuple):
    rows: list[FormulaRow]
    tried: list[NearMissRecord]
    fresh: list[NearMissRecord]


def near_miss_key(name: str, dropped: str) -> str:
    return f"{name}:{dropped}"


class Effort(NamedTuple):
    tries: int
    limit: float


def near_miss_order(row: FormulaRow, settings: Settings, tries: int | None = None) -> list[str]:
    # Without a prover proof any premise may be the needed one, so all are candidates.
    names = row.get("hint") or [f"h{i}" for i in range(1, len(row["premises_fol"]) + 1)]
    names = sorted(names, key=lambda n: int(n[1:]))
    random.Random(f"{settings.seed}:{row['id']}").shuffle(names)
    return names[: tries or settings.near_miss_tries]


def near_miss_row(row: FormulaRow, dropped: str, index: int = 1) -> FormulaRow:
    premises_fol = list(row["premises_fol"])
    del premises_fol[int(dropped[1:]) - 1]
    premises = [parse(p, extended=True) for p in premises_fol]
    conclusion = parse(row["conclusion_fol"], extended=True)
    # The first twin of a problem keeps the plain suffix, so earlier runs still match it.
    name = row["id"] + NEAR_MISS_SUFFIX + ("" if index == 1 else str(index))
    return {
        **row,
        "id": name,
        "n_premises": len(premises),
        "n_atoms": sum(atom_count(f) for f in [*premises, conclusion]),
        "hint": [],
        "dropped": dropped,
        "premises_fol": premises_fol,
        "label": "Uncertain",
        "kind": NEAR_MISS_KIND,
        "truth": "not_valid",
        "lean_statement": to_lean(premises, conclusion, name),
        "tptp": to_tptp(premises, conclusion, name),
        "ref_model_size": None,
    }


def _model_record(twin: FormulaRow, key: str, limit: float) -> NearMissRecord:
    found = find_countermodel(twin["tptp"], limit)
    return {
        "id": key,
        "status": found.status,
        "ref_model_size": found.size,
        "model_finder": found.finder,
        "limit": limit,
    }


def _settled(rec: NearMissRecord | None, limit: float, default_limit: float) -> bool:
    return rec is not None and (
        rec["ref_model_size"] is not None or rec.get("limit", default_limit) >= limit
    )


def _search_twins(
    row: FormulaRow,
    cache: dict[str, NearMissRecord],
    settings: Settings,
    want: int,
    effort: Effort | None = None,
) -> _Search:
    effort = effort or Effort(settings.near_miss_tries, settings.near_miss_limit)
    found: list[FormulaRow] = []
    tried: list[NearMissRecord] = []
    fresh: list[NearMissRecord] = []
    for dropped in near_miss_order(row, settings, effort.tries):
        if len(found) >= want:
            break
        key = near_miss_key(row["id"], dropped)
        rec = cache.get(key)
        if rec is None or not _settled(rec, effort.limit, settings.near_miss_limit):
            rec = _model_record(near_miss_row(row, dropped), key, effort.limit)
            cache[key] = rec
            fresh.append(rec)
        tried.append(rec)
        if rec["ref_model_size"] is not None:
            twin = near_miss_row(row, dropped, len(found) + 1)
            twin["ref_model_size"] = rec["ref_model_size"]
            twin["model_finder"] = rec.get("model_finder", "vampire")
            found.append(twin)
    return _Search(found, tried, fresh)


def _search_all(
    parents: list[FormulaRow],
    want: int,
    ctx: tuple[dict[str, NearMissRecord], ThreadPoolExecutor, Settings],
    effort: Effort | None = None,
) -> dict[str, _Search]:
    cache, pool, settings = ctx
    out = {}
    for parent, found in zip(
        parents,
        pool.map(lambda r: _search_twins(r, cache, settings, want, effort), parents),
        strict=True,
    ):
        for rec in found.fresh:
            append_jsonl(settings.near_miss_cache_path, rec)
        out[parent["id"]] = found
    return out


def _twin_needs(originals: list[FormulaRow]) -> Counter[str]:
    need: Counter[str] = Counter()
    for r in originals:
        need[r.get("band", "")] += 1 if r["truth"] == "valid" else -1
    return need


def _parent_id(twin: FormulaRow) -> str:
    return re.sub(rf"{NEAR_MISS_SUFFIX}\d*$", "", twin["id"])


def _twin_key(twin: FormulaRow) -> str:
    return near_miss_key(_parent_id(twin), twin.get("dropped", ""))


@dataclass
class _Fill:
    need: Counter[str]
    used: set[str]
    seen: dict[str, FormulaRow]

    def take(self, groups: list[list[FormulaRow]], depth: int) -> list[FormulaRow]:
        rows: list[FormulaRow] = []
        for k in range(depth):
            for twins in groups:
                if len(twins) > k:
                    twin = twins[k]
                    band = twin.get("band", "")
                    if _twin_key(twin) not in self.used and self.need[band] > 0:
                        rows.append(twin)
                        self.used.add(_twin_key(twin))
                        self.need[band] -= 1
        return rows


def _renumber(
    twins: list[FormulaRow], parents: dict[str, FormulaRow], settings: Settings
) -> list[FormulaRow]:
    # A twin is numbered by the place of its dropped premise in the problem's drop order,
    # so its id does not depend on which search found it.
    by_parent: dict[str, list[FormulaRow]] = {}
    for twin in twins:
        by_parent.setdefault(_parent_id(twin), []).append(twin)
    out: list[FormulaRow] = []
    for name, group in by_parent.items():
        parent = parents[name]
        order = near_miss_order(parent, settings, settings.hard_near_miss_tries)
        group.sort(key=lambda t: order.index(t.get("dropped", "")))
        for index, twin in enumerate(group, 1):
            row = near_miss_row(parent, twin.get("dropped", ""), index)
            row["ref_model_size"] = twin["ref_model_size"]
            row["model_finder"] = twin.get("model_finder", "vampire")
            out.append(row)
    return out


def _spare_twins(
    fill: _Fill,
    spare: Callable[[str], Iterator[FormulaRow]],
    ctx: tuple[dict[str, NearMissRecord], ThreadPoolExecutor, Settings],
    effort: Effort,
) -> list[FormulaRow]:
    rows: list[FormulaRow] = []
    settings = ctx[2]
    for band in [b for b in fill.need if fill.need[b] > 0]:
        parents = spare(band)
        while fill.need[band] > 0 and (
            batch := list(itertools.islice(parents, settings.dataset_workers))
        ):
            fill.seen.update({p["id"]: p for p in batch})
            found = _search_all(batch, effort.tries, ctx, effort)
            rows += fill.take([f.rows for f in found.values()], effort.tries)
    return rows


def near_misses(
    originals: list[FormulaRow],
    pool: ThreadPoolExecutor,
    settings: Settings,
    spare: Callable[[str], Iterator[FormulaRow]] | None = None,
    *,
    long_search: bool = True,
) -> Twins:
    cache: dict[str, NearMissRecord] = {}
    if settings.near_miss_cache_path.exists():
        cache = {r["id"]: r for r in load_near_miss(settings.near_miss_cache_path)}
    parents = [r for r in originals if r["truth"] == "valid"]
    fill = _Fill(_twin_needs(originals), set(), {p["id"]: p for p in parents})
    ctx = (cache, pool, settings)
    quick = Effort(settings.near_miss_tries, settings.near_miss_limit)
    # Quick searches come first: one twin per problem, then more twins where a band is
    # still short, then other valid problems of a short band, which stay out of the
    # suite themselves. Only then does a short band search longer.
    found = _search_all(parents, 1, ctx)
    rows = fill.take([found[p["id"]].rows for p in parents], 1)

    def short() -> list[FormulaRow]:
        return [p for p in parents if fill.need[p.get("band", "")] > 0]

    found |= _search_all(short(), quick.tries, ctx, quick)
    rows += fill.take([found[p["id"]].rows for p in parents], quick.tries)
    if spare is not None:
        rows += _spare_twins(fill, spare, ctx, quick)
    if long_search:
        long = Effort(settings.hard_near_miss_tries, settings.hard_near_miss_limit)
        found |= _search_all(short(), long.tries, ctx, long)
        rows += fill.take([found[p["id"]].rows for p in parents], long.tries)
        if spare is not None:
            spare_long = Effort(settings.near_miss_tries, settings.hard_near_miss_limit)
            rows += _spare_twins(fill, spare, ctx, spare_long)
    excluded: list[ExcludedRow] = [
        {
            "id": parent["id"] + NEAR_MISS_SUFFIX,
            "label": "Uncertain",
            "stage": NEAR_MISS_STAGE,
            "reason": f"model search status {rec['status']}",
        }
        for parent in parents
        if not found[parent["id"]].rows
        for rec in found[parent["id"]].tried
    ]
    without_hint = sum(1 for r in originals if r["truth"] == "valid" and not r.get("hint"))
    return Twins(_renumber(rows, fill.seen, settings), excluded, without_hint)


def _next_batch(
    pool: list[Candidate], index: int, size: int, taken: Counter[str], cap: int
) -> tuple[list[Candidate], int]:
    batch: list[Candidate] = []
    while index < len(pool) and len(batch) < size:
        cand = pool[index]
        index += 1
        if taken[cand.domain] < cap:
            batch.append(cand)
    return batch, index


def _draw_unit(pool: list[Candidate], quota: int, examiner: Examiner) -> Drawn:
    settings = examiner.settings
    rows: list[FormulaRow] = []
    visited: list[TptpExamineRecord] = []
    taken: Counter[str] = Counter()
    index = 0
    while len(rows) < quota and index < len(pool):
        size = max(quota - len(rows), settings.dataset_workers)
        batch, index = _next_batch(pool, index, size, taken, settings.max_per_domain)
        for cand, rec in zip(batch, examiner.batch(batch), strict=True):
            if len(rows) >= quota:
                break
            row = rec.get("row")
            if rec["stage"] != "ok" or row is None:
                visited.append(rec)
            elif taken[cand.domain] < settings.max_per_domain:
                visited.append(rec)
                taken[cand.domain] += 1
                rows.append(row)
    return Drawn(rows, visited)


def _pools(cands: list[Candidate], settings: Settings) -> dict[tuple[str, str], list[Candidate]]:
    rng = random.Random(settings.seed)
    pools: dict[tuple[str, str], list[Candidate]] = {}
    for band in BANDS:
        for status in OUTCOMES:
            pool = sorted((c for c in cands if c.band == band and c.status == status), key=_name)
            rng.shuffle(pool)
            pools[band, status] = pool
    return pools


def _name(cand: Candidate) -> str:
    return cand.name


def draw(
    cands: list[Candidate], examiner: Examiner, taken: Counter[tuple[str, str]] | None = None
) -> Drawn:
    settings = examiner.settings
    quotas = {"Theorem": settings.per_band, "CounterSatisfiable": settings.per_band_not_valid}
    taken = taken or Counter()
    rows: list[FormulaRow] = []
    visited: list[TptpExamineRecord] = []
    for (band, status), pool in _pools(cands, settings).items():
        drawn = _draw_unit(pool, max(quotas[status] - taken[band, status], 0), examiner)
        print(f"band {band} {status}: {len(drawn.rows)}/{len(pool)} selected")
        rows += drawn.rows
        visited += drawn.visited
    rows.sort(key=lambda r: (r.get("band", ""), r["truth"] != "valid", r["id"]))
    return Drawn(rows, visited)


def _stats(
    cands: list[Candidate], drawn: Drawn, twins: Twins, settings: Settings
) -> dict[str, object]:
    reasons = Counter(
        f"{r['stage']}: {r.get('reason', '')}" for r in drawn.visited if r["stage"] != "ok"
    )
    per_band = {b: sum(1 for c in cands if c.band == b) for b in BANDS}
    per_band_status = {
        b: {s: sum(1 for c in cands if c.band == b and c.status == s) for s in OUTCOMES}
        for b in BANDS
    }
    selected = {
        b: {
            k.kind: sum(1 for r in drawn.rows if r.get("band") == b and r["kind"] == k.kind)
            for k in OUTCOMES.values()
        }
        for b in BANDS
    }
    return {
        "suite": SUITE,
        "tptp_version": settings.tptp_version,
        "candidates": len(cands),
        "candidates_per_band": per_band,
        "candidates_per_band_status": per_band_status,
        "examined": len(drawn.visited),
        "selected": len(drawn.rows),
        "selected_per_band": selected,
        "selected_per_kind": dict(Counter(r["kind"] for r in drawn.rows)),
        "domains": dict(sorted(Counter(r.get("domain", "") for r in drawn.rows).items())),
        "exclusion_reasons": dict(reasons.most_common()),
        "near_miss": len(twins.rows),
        "near_miss_per_band": {b: sum(1 for r in twins.rows if r.get("band") == b) for b in BANDS},
        "near_miss_without_hint": twins.without_hint,
        "near_miss_exclusion_reasons": dict(
            Counter(f"{r['stage']}: {r['reason']}" for r in twins.excluded).most_common()
        ),
        "near_miss_limit_seconds": settings.near_miss_limit,
        "near_miss_tries": settings.near_miss_tries,
        "seed": settings.seed,
        "per_band": settings.per_band,
        "per_band_not_valid": settings.per_band_not_valid,
        "max_per_domain": settings.max_per_domain,
        "max_formulas": settings.max_formulas,
        "max_atoms": settings.max_atoms,
        "vampire_limit_seconds": settings.prover_limit,
        "reference_limit_seconds": settings.reference_limit,
    }


def _write_outputs(
    settings: Settings, drawn: Drawn, twins: Twins, stats: dict[str, object]
) -> None:
    excluded: list[ExcludedRow] = [
        {"id": r["id"], "label": r["label"], "stage": r["stage"], "reason": r.get("reason", "")}
        for r in drawn.visited
        if r["stage"] != "ok"
    ]
    write_jsonl(settings.excluded_path, [*excluded, *twins.excluded])
    write_jsonl(settings.formulas_path, [*drawn.rows, *twins.rows])
    settings.stats_path.write_text(json.dumps(stats, indent=2, ensure_ascii=False) + "\n")


def spare_parents(
    cands: list[Candidate], examiner: Examiner, taken: set[str]
) -> Callable[[str], Iterator[FormulaRow]]:
    pools = _pools(cands, examiner.settings)

    def rows(band: str) -> Iterator[FormulaRow]:
        pool = [c for c in pools.get((band, "Theorem"), []) if c.name not in taken]
        size = examiner.settings.dataset_workers
        for start in range(0, len(pool), size):
            for rec in examiner.batch(pool[start : start + size]):
                row = rec.get("row")
                if rec["stage"] == "ok" and row is not None:
                    yield row

    return rows


def build_tptp(base: Settings) -> None:
    settings = base.for_suite(SUITE)
    settings.suite_dir.mkdir(parents=True, exist_ok=True)
    settings.raw_dir.mkdir(parents=True, exist_ok=True)
    cands = scan_candidates(settings)
    print(f"{len(cands)} candidates in {settings.tptp_dir.name}")
    with ThreadPoolExecutor(settings.dataset_workers) as pool:
        examiner = Examiner(settings, pool)
        print(f"{len(examiner.cache)} examined problems cached")
        drawn = draw(cands, examiner)
        spare = spare_parents(cands, examiner, {r["id"] for r in drawn.rows})
        twins = near_misses(drawn.rows, pool, settings, spare)
    stats = _stats(cands, drawn, twins, settings)
    _write_outputs(settings, drawn, twins, stats)
    print(json.dumps(stats, indent=2, ensure_ascii=False))
