"""Rerun E where a run ended without an SZS status, and explain rejected answers."""

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from functools import partial

from reas.config import Settings
from reas.jsonl import read_jsonl, write_jsonl
from reas.llm.loop import check_answer, parse_reply
from reas.provers.baseline import run_formula
from reas.records import load_attempts, load_formulas

WORKERS = 24

settings = Settings.load(suite="tptp", prover_workers=WORKERS)
rows = {r["id"]: r for r in load_formulas(settings.formulas_path)}

# Each array task writes its own part file, which is merged on the laptop.
task = int(os.environ.get("SLURM_ARRAY_TASK_ID", "0"))
tasks = int(os.environ.get("SLURM_ARRAY_TASK_COUNT", "1"))
path = settings.atp_dir / "sweep" / "eprover_1000.jsonl"
redo = [r["id"] for r in read_jsonl(path) if r["status"] == "Unknown"][task::tasks]
print(f"task {task}/{tasks}: rerunning E at 1000 s on {len(redo)} problems")
with ThreadPoolExecutor(settings.prover_workers) as pool:
    fresh = list(pool.map(partial(run_formula, "eprover", 1000.0), [rows[i] for i in redo]))
write_jsonl(path.with_name(f"eprover_1000_part{task}.jsonl"), fresh)
print(
    "statuses:",
    json.dumps(
        {s: sum(1 for r in fresh if r["status"] == s) for s in {r["status"] for r in fresh}}
    ),
)
if task != 0:
    sys.exit(0)

verify = json.loads((settings.suite_dir / "verify.json").read_text())
for name, entry in verify.items():
    for fid in entry["rejected"]:
        if fid not in rows:
            continue
        for line in load_attempts(settings.runs_dir / name):
            if line["id"] == fid and line["accepted"]:
                obj, _ = parse_reply(line["reply"])
                result = check_answer(rows[fid], obj, line["attempt"], settings)
                print(
                    f"{name} {fid}: ok={result.ok} category={result.category}"
                    f" seconds={result.seconds:.1f} laptop_seconds={line['check_seconds']}"
                )
                print("   ", result.message[:300].replace("\n", " "))
sys.stdout.flush()
