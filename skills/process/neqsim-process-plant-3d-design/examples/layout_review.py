"""Read the fresh core layout-study summary and publish its selected checks.

Run the synthetic gas plant outside the source repository:
  neqsim layout-study --demo onshore --out /path/to/study --no-cad --quiet
Save that command's JSON summary, then provide it and an alternative id here.
"""

import argparse
import json
from pathlib import Path

from process_plant_3d_design import review_layout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("summary", type=Path)
    parser.add_argument("alternative_id")
    args = parser.parse_args()
    summary = json.loads(args.summary.read_text(encoding="utf-8"))
    dataset = json.loads(Path(summary["dataset"]).read_text(encoding="utf-8"))
    report = review_layout(
        dataset,
        study_fingerprint=summary["study_fingerprint"],
        alternative_id=args.alternative_id,
    )
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
