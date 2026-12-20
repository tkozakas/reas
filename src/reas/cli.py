import argparse
from pathlib import Path

from reas.config import FEEDBACK_MODES, SUITES, TRAIN_SUITE, UNSETTLED_SUITE, Settings

RUN_SUITES = (*SUITES, TRAIN_SUITE, UNSETTLED_SUITE)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="reas")
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build-dataset", help="build data/<suite>/formulas.jsonl")
    build.add_argument("--suite", choices=(*SUITES, UNSETTLED_SUITE))
    build.add_argument("--per-kind", type=int)
    build.add_argument("--per-band", type=int)
    build.add_argument("--seed", type=int)
    build.add_argument("--workers", type=int)
    atp = sub.add_parser("run-atp", help="run Vampire and E on data/<suite>/formulas.jsonl")
    atp.add_argument("--suite", choices=(*SUITES, UNSETTLED_SUITE))
    atp.add_argument("--workers", type=int)
    atp.add_argument("--limit-seconds", type=int)
    atp.add_argument("--sweep", action="store_true", help="also run every limit in limit_sweep")
    llm = sub.add_parser("run-llm", help="run a model on data/<suite>/formulas.jsonl")
    llm.add_argument("--suite", choices=RUN_SUITES)
    llm.add_argument("--model", required=True)
    llm.add_argument("--mode", choices=("verdict", "hybrid"), required=True)
    llm.add_argument("--feedback", choices=FEEDBACK_MODES)
    llm.add_argument("--limit", type=int, help="run only the first LIMIT formulas")
    llm.add_argument("--attempts", type=int)
    llm.add_argument("--workers", type=int)
    llm.add_argument(
        "--continue",
        dest="continue_runs",
        action="store_true",
        help="continue hybrid runs that stopped early without an accepted answer",
    )
    llm.add_argument("--tag", default="", help="write to <model>_<mode>_<TAG>.jsonl, a repeat run")
    llm.add_argument(
        "--unsolved-only",
        action="store_true",
        help="only problems without an accepted proof-mode answer in any run of the model",
    )
    llm.add_argument(
        "--unsolved-by",
        nargs="+",
        default=[],
        metavar="MODEL",
        help="skip problems with an accepted proof-mode answer in any run of these models",
    )
    llm.add_argument("--max-band", type=float, help="skip TPTP problems rated above MAX_BAND")
    llm.add_argument("--ids", type=Path, help="run only the problems listed in this file")
    llm.add_argument("--max-output-tokens", type=int)
    llm.add_argument("--request-timeout", type=int, help="seconds per model call")
    verify = sub.add_parser(
        "verify-accepted", help="check every accepted answer again, without changing the runs"
    )
    verify.add_argument("--suite", choices=RUN_SUITES)
    verify.add_argument("--workers", type=int)
    sub.add_parser("report", help="write LaTeX tables, plot data, and numbers")
    train = sub.add_parser("build-train", help="write the training pool")
    train.add_argument("--per-band", type=int, default=60, help="valid TPTP problems per band")
    train.add_argument("--workers", type=int)
    sft = sub.add_parser("export-sft", help="write chat-format SFT data from accepted answers")
    sft.add_argument("--out", type=Path, required=True)
    sft.add_argument(
        "--model", required=True, help="comma-separated aliases whose accepted answers to export"
    )
    return parser


def _build_dataset(args: argparse.Namespace) -> None:
    settings = Settings.load(
        suite=args.suite,
        per_kind=args.per_kind,
        per_band=args.per_band,
        seed=args.seed,
        dataset_workers=args.workers,
    )
    if settings.suite == "tptp":
        from reas.dataset.tptp import build_tptp

        build_tptp(settings)
    elif settings.suite == UNSETTLED_SUITE:
        from reas.dataset.unsettled import build_unsettled

        build_unsettled(settings)
    else:
        from reas.dataset import build_dataset

        build_dataset(settings)


def _run_llm(args: argparse.Namespace) -> None:
    from reas.llm.run import Selection, continue_hybrid, run_llm

    settings = Settings.load(
        suite=args.suite,
        feedback=args.feedback,
        max_attempts=args.attempts,
        llm_workers=args.workers,
        max_output_tokens=args.max_output_tokens,
        request_timeout=args.request_timeout,
    )
    if args.continue_runs:
        if args.mode != "hybrid":
            raise SystemExit("--continue only applies to --mode hybrid.")
        continue_hybrid(settings, args.model)
        return
    only_ids = frozenset(args.ids.read_text().split()) if args.ids else None
    pick = Selection(
        args.limit,
        args.tag,
        args.unsolved_only,
        args.max_band,
        tuple(args.unsolved_by),
        only_ids,
    )
    run_llm(settings, args.model, args.mode, pick)


def main() -> None:
    args = _parser().parse_args()
    if args.command == "build-dataset":
        _build_dataset(args)
    elif args.command == "run-atp":
        from reas.provers.baseline import run_atp

        run_atp(
            Settings.load(
                suite=args.suite, prover_workers=args.workers, prover_limit=args.limit_seconds
            ),
            sweep=args.sweep,
        )
    elif args.command == "run-llm":
        _run_llm(args)
    elif args.command == "verify-accepted":
        from reas.llm.verify import verify_accepted

        verify_accepted(Settings.load(suite=args.suite, prover_workers=args.workers))
    elif args.command == "report":
        from reas.report import report

        report(Settings.load())
    elif args.command == "build-train":
        from reas.train import build_train

        build_train(Settings.load(per_band=args.per_band, dataset_workers=args.workers))
    elif args.command == "export-sft":
        from reas.train import export_own_sft

        export_own_sft(Settings.load(), args.out, args.model)
