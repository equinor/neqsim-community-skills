"""Command-line interface for raw-table auditing and offline prediction."""

import argparse
import csv
import json
import sys
from pathlib import Path

from .audit import FIELDS, PILOT, audit, read_cache
from .predict import generate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    scan = commands.add_parser(
        "audit", help="print the per-row CSV and a summary on stderr"
    )
    scan.add_argument(
        "data_dir", type=Path, help="directory containing COMP.csv and COMP_EXT.csv"
    )
    scan.add_argument("--cache", type=Path, default=PILOT)
    predict = commands.add_parser("predict", help="print a refreshed JSON cache")
    predict.add_argument("--structures", type=Path, default=PILOT)
    predict.add_argument("--xtb", type=Path, required=True, help="local xTB executable")
    args = parser.parse_args()
    if args.command == "audit":
        cache = read_cache(args.cache)
        summary = audit(
            args.data_dir, cache, csv.DictWriter(sys.stdout, fieldnames=FIELDS)
        )
        provenance = {k: v for k, v in cache.items() if k != "liquids"}
        print(json.dumps({**provenance, "tables": summary}, indent=2), file=sys.stderr)
    else:
        cache = generate(read_cache(args.structures), args.xtb)
        print(json.dumps(cache, indent=2))


if __name__ == "__main__":
    main()
