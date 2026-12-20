"""Twin search for the training pool, split across array tasks.

Each task writes its records to its own part file. The laptop merges the parts into the cache and
runs `build-train`, which then finds every search it needs in the cache.
"""

import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from reas.config import Settings
from reas.dataset.tptp import Effort, Examiner, _search_twins, draw, scan_candidates
from reas.jsonl import write_jsonl
from reas.records import load_near_miss
from reas.train.pool import NO_DOMAIN_CAP, _eval_rows, _kept_rows, _status, problem_base

task = int(os.environ.get("SLURM_ARRAY_TASK_ID", "0"))
tasks = int(os.environ.get("SLURM_ARRAY_TASK_COUNT", "1"))
workers = int(os.environ.get("POOL_WORKERS", "46"))

settings = Settings.load(per_band=60, dataset_workers=workers)
eval_bases = {problem_base(r["id"]) for r in _eval_rows(settings, "tptp")}
kept = _kept_rows(settings, eval_bases)
kept_ids = {r["id"] for r in kept}
taken: dict = {}
for r in kept:
    taken[r["band"], _status(r)] = taken.get((r["band"], _status(r)), 0) + 1
candidates = scan_candidates(settings)
allowed = [c for c in candidates if problem_base(c.name) not in eval_bases]
fresh = [c for c in allowed if c.name not in kept_ids]
config = replace(settings, per_band_not_valid=settings.per_band, max_per_domain=NO_DOMAIN_CAP)
cache = {r["id"]: r for r in load_near_miss(settings.near_miss_cache_path)}
with ThreadPoolExecutor(workers) as pool:
    drawn = draw(fresh, Examiner(config, pool), Counter(taken))
    parents = sorted(
        (r for r in [*kept, *drawn.rows] if r["truth"] == "valid"), key=lambda r: r["id"]
    )[task::tasks]
    effort = Effort(config.near_miss_tries, config.near_miss_limit)
    print(f"task {task}/{tasks}: {len(parents)} pool problems, {len(cache)} cached records")
    found = list(
        pool.map(lambda r: _search_twins(r, cache, config, config.near_miss_tries, effort), parents)
    )
records = [rec for f in found for rec in f.fresh]
out = settings.raw_dir / f"near_miss_part{task}.jsonl"
write_jsonl(out, records)
print(f"task {task}: {len(records)} new records, {sum(len(f.rows) for f in found)} twins found")
