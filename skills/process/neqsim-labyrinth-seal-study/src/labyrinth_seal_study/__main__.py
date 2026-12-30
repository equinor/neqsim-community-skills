"""Print a local case review. Exit 1 for blockers, 2 for invalid input."""

import argparse
import json

from . import read_case


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path")
    parser.add_argument("--reference-bara", type=float, default=1.01325)
    args = parser.parse_args()
    try:
        case = read_case(args.path, reference_bara=args.reference_bara)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(case, indent=2, allow_nan=False))
    return int(bool(case["blockers"]))


if __name__ == "__main__":
    raise SystemExit(main())
