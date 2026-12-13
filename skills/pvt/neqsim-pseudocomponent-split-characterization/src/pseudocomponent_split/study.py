"""Run the community laboratory gate and the NeqSim report as one command."""

import argparse
from html import escape
from pathlib import Path

from pseudocomponent_split.assay import prepare_lab_study


def write_hold(path: Path, study: dict, error: str) -> None:
    """Issue a QC-only disposition without creating or approving a model."""
    metadata = study.get("study", {})
    title = escape(str(metadata.get("title", "Untitled study")))
    purpose = escape(str(metadata.get("intended_use", "Not supplied")))
    rows = []
    for sample in study.get("samples", []):
        values = [
            sample.get(key) for key in ("id", "type", "source", "contamination_review")
        ]
        cells = "".join(
            f"<td>{escape(str(value)) if value else 'Not supplied'}</td>"
            for value in values
        )
        rows.append(f"<tr>{cells}</tr>")
    path.write_text(
        f"""<!doctype html><html lang="en"><meta charset="utf-8">
<title>Sample review: {title}</title>
<style>body{{max-width:55rem;margin:3rem auto;font:16px/1.5 sans-serif}}
strong{{color:#902000}}pre{{white-space:pre-wrap;overflow-wrap:anywhere}}
table{{width:100%;border-collapse:collapse;table-layout:fixed}}
th,td{{padding:8px;text-align:left;border:1px solid #ccc;overflow-wrap:anywhere}}
th{{color:white;background:#1f3a5f}}</style>
<h1>{title}</h1><strong>HOLD — sample and assay review only</strong>
<p>Intended use: {purpose}</p>
<p>No model or calibration is issued. Resolve the finding and obtain
independent review before rerunning.</p>
<h2>Blocking finding</h2><pre>{escape(error)}</pre>
<h2>Sample evidence and decisions</h2><table><thead><tr><th>Sample</th>
<th>Type</th><th>Source</th><th>Contamination review</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<h2>Release conditions</h2><p>Confirm bottle and test identity, source
units, recovery and contamination history. For a correction, supply the
mass or mole balance, revised cut properties and an independent check.
Resolve bulk assay discrepancies against the laboratory records or resample.</p>
</html>""",
        encoding="utf-8",
    )


def main() -> None:
    """Run in a new case directory so a hold never exposes stale exports."""
    from pvt_study import load_study, run_pipeline, write_json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    study = load_study(args.input)
    args.out.mkdir(parents=True, exist_ok=False)
    try:
        assay = study["bulk_assay"]
        if not isinstance(assay, dict) or not isinstance(assay.get("targets"), dict):
            raise TypeError("Provide bulk_assay.targets as a mapping")
        case = prepare_lab_study(
            study, reference_basis=assay["reference_basis"], targets=assay["targets"]
        )
    except (ValueError, KeyError, TypeError) as exc:
        hold = args.out / "sample_review.html"
        write_hold(hold, study, str(exc))
        parser.error(f"{exc}; QC report: {hold}")
    write_json(args.out / "reviewed_input.json", case)
    run_pipeline(case, args.out / "study", strict=True)


if __name__ == "__main__":
    main()
