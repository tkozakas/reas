# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["fireworks-training-cookbook==2026.11.5.1", "fireworks-ai==1.2.42", "python-dotenv"]
# ///
"""Serverless LoRA SFT of DeepSeek V4.1 Flash on Fireworks, one sampler checkpoint per epoch.

uv run fireworks/train.py --data data/train/sft/pool.jsonl --run-dir fireworks/runs/<name>
"""

from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

from dotenv import load_dotenv
from training.recipes import sft_loop

BASE_MODEL = "accounts/fireworks/models/deepseek-v4p1-flash-1017"
TOKENIZER_MODEL = "deepseek-ai/DeepSeek-V4.1-Flash-1017"
TRAIN_PRICE_PER_M = 4.98


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--data", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--epochs", type=int, default=2)
    ap.add_argument("--batch-size", type=int, default=8)
    ap.add_argument("--learning-rate", type=float, default=1e-4)
    ap.add_argument("--lora-rank", type=int, default=32)
    ap.add_argument("--max-seq-len", type=int, default=32768)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument(
        "--dry-run", action="store_true", help="write the plan and cost estimate, train nothing"
    )
    a = ap.parse_args()
    load_dotenv()

    rows = [json.loads(line) for line in Path(a.data).read_text().splitlines() if line.strip()]
    random.Random(a.seed).shuffle(rows)
    run_dir = Path(a.run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    shuffled = run_dir / "train.jsonl"
    shuffled.write_text(
        "".join(json.dumps({"messages": r["messages"]}, ensure_ascii=False) + "\n" for r in rows)
    )
    steps_per_epoch = -(-len(rows) // a.batch_size)
    chars = sum(
        len(m.get("content", "")) + len(m.get("reasoning_content", ""))
        for r in rows
        for m in r["messages"]
    )
    approx_tokens = chars // 3
    plan = {
        "rows": len(rows),
        "epochs": a.epochs,
        "batch_size": a.batch_size,
        "steps": a.epochs * steps_per_epoch,
        "learning_rate": a.learning_rate,
        "lora_rank": a.lora_rank,
        "max_seq_len": a.max_seq_len,
        "base_model": BASE_MODEL,
        "approx_tokens_per_epoch": approx_tokens,
        "approx_train_cost_usd": round(approx_tokens * a.epochs * TRAIN_PRICE_PER_M / 1e6, 2),
    }
    (run_dir / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
    print(json.dumps(plan, indent=2), flush=True)
    if a.dry_run:
        return

    cfg = sft_loop.Config(
        serverless=True,
        log_path=str(run_dir / "log"),
        base_model=BASE_MODEL,
        tokenizer_model=TOKENIZER_MODEL,
        renderer_name="deepseek_v41",
        dataset=str(shuffled),
        seed=a.seed,
        epochs=a.epochs,
        batch_size=a.batch_size,
        learning_rate=a.learning_rate,
        lora_rank=a.lora_rank,
        lora_alpha=2 * a.lora_rank,
        max_seq_len=a.max_seq_len,
        sampler_save_interval=steps_per_epoch,
        dcp_save_interval=steps_per_epoch,
        render_samples_file=str(run_dir / "render_samples.jsonl"),
    )
    started = time.time()
    result = sft_loop.main(cfg)
    summary = {**(result or {}), "wall_seconds": round(time.time() - started, 1)}
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2, default=str) + "\n")
    print(json.dumps(summary, indent=2, default=str), flush=True)


if __name__ == "__main__":
    main()
