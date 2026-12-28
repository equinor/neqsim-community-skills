"""Command line: ``python -m reservoir_to_topside_3d system.json results.json figures``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .results import QUANTITIES, load_results
from .views import illustration_set


def main(argv: list[str] | None = None) -> int:
    """Write the illustration set. The exit code is 1 when a picture fails its check."""
    parser = argparse.ArgumentParser(
        prog="reservoir_to_topside_3d", description=__doc__
    )
    parser.add_argument("system", type=Path, help="system specification (JSON)")
    parser.add_argument("results", type=Path, help="calculated results (JSON)")
    parser.add_argument("out_dir", type=Path, help="folder for the pictures")
    parser.add_argument("--color-by", choices=QUANTITIES, default="pressure_bara")
    options = parser.parse_args(argv)
    spec = json.loads(options.system.read_text(encoding="utf-8"))
    try:
        manifest = illustration_set(
            spec, load_results(options.results), options.out_dir, options.color_by
        )
    except ValueError as problem:
        parser.exit(2, f"Not drawn: {problem}\n")
    sys.stdout.write(f"{manifest['status']}: {options.out_dir}\n")
    for figure in manifest["figures"]:
        for message in figure["quality"]["messages"]:
            sys.stdout.write(f"  {figure['view']}: {message}\n")
    return 1 if manifest["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
