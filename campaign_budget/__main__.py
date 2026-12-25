"""Command-line entry point for Campaign Budget Simulator."""

import argparse
import json
from pathlib import Path

import duckdb

from .experiment import run_experiment
from .ingest import ingest
from .source import ValidationError
from .splits import SEED


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m campaign_budget")
    commands = parser.add_subparsers(dest="command", required=True)
    ingest_parser = commands.add_parser("ingest", help="Validate and ingest the original CSV")
    ingest_parser.add_argument("--csv", type=Path, required=True)
    ingest_parser.add_argument("--seed", type=int, default=SEED)
    commands.add_parser("experiment", help="Analyze the full historical experiment")
    commands.add_parser("policies", help="Evaluate the frozen men’s email targeting policies")
    bi_parser = commands.add_parser("powerbi", help="Validate and prepare aggregate imports for Power BI")
    bi_parser.add_argument("--export-dir", type=Path, help="Directory containing the canonical CSV exports")
    memo_parser = commands.add_parser("memo", help="Write an evidence-backed campaign decision memo")
    memo_parser.add_argument("--campaign", required=True)
    memo_parser.add_argument("--budget", type=int, required=True)
    memo_parser.add_argument("--provider", choices=("mock", "openai"), default="mock")
    memo_parser.add_argument("--out", type=Path, required=True, help="Path for the Markdown memo")
    args = parser.parse_args()

    try:
        if args.command == "experiment":
            results = run_experiment()
            print(f"Wrote {len(results)} primary comparisons to exports/experiment_results.csv")
            print("See docs/experiment_readout.md and docs/experiment_eda.md")
            return
        if args.command == "policies":
            from .policies import run_policies

            results = run_policies()
            print(f"Wrote {len(results)} policy comparisons to exports/policy_results.csv")
            print("See docs/policy_readout.md and local data/processed/policy_scores.csv")
            return
        if args.command == "powerbi":
            from .powerbi import EXPORT_DIR, prepare_powerbi

            counts = prepare_powerbi(args.export_dir or EXPORT_DIR)
            print(json.dumps(counts, indent=2))
            print("See powerbi/import and powerbi/reconciliation.md")
            return
        if args.command == "memo":
            from .memo import write_memo

            json_path = write_memo(args.campaign, args.budget, args.provider, args.out)
            print(f"Wrote {args.out} and {json_path}")
            return
        manifest = ingest(args.csv, args.seed)
    except (ValidationError, OSError, UnicodeError, duckdb.Error) as error:
        parser.exit(1, f"{args.command}: {error}\n")

    print(json.dumps({
        "source_sha256": manifest["source"]["sha256"],
        "rows": manifest["source"]["row_count"],
        "split_counts": manifest["split"]["counts"],
    }, indent=2))


if __name__ == "__main__":
    main()
