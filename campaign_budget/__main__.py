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
    args = parser.parse_args()

    try:
        if args.command == "experiment":
            results = run_experiment()
            print(f"Wrote {len(results)} primary comparisons to exports/experiment_results.csv")
            print("See docs/experiment_readout.md and docs/experiment_eda.md")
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
