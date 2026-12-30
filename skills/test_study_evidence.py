"""An installed study skill must carry its own evidence register."""

from pathlib import Path

import pytest

SKILLS = Path(__file__).resolve().parent
TEMPLATE = (SKILLS.parent / "templates/study-evidence.md").read_text(encoding="utf-8")
STUDIES = (
    "flow-assurance/neqsim-flowline-solids-study",
    "flow-assurance/neqsim-hydrate-margin-check",
    "flow-assurance/neqsim-hydrate-screening",
    "flow-assurance/neqsim-produced-water-scale-screening",
    "flow-assurance/neqsim-water-mixing-scale-study",
    "flow-assurance/neqsim-wax-margin-check",
    "process/neqsim-debottlenecking-options",
    "process/neqsim-export-product-check",
    "process/neqsim-flowsheet-optimization",
    "process/neqsim-gor-rate-sweep",
    "process/neqsim-process-model-lifecycle",
    "process/neqsim-screening-plot-plan",
    "pvt/neqsim-lab-report-to-e300",
    "pvt/neqsim-pvt-regression-characterization-factor",
)


@pytest.mark.parametrize("study", STUDIES)
def test_study_register_travels_with_skill(study):
    text = (SKILLS / study / "SKILL.md").read_text(encoding="utf-8")
    heading = "## Study evidence"
    assert text.count(heading) == 1
    assert text.index(heading) < text.index("## Python Usage Pattern")
    section = text.split(heading, 1)[1].split("\n## ", 1)[0]
    # Compare the shared fields independently of the engine version. Several
    # stand-alone screens use supplied values and never invoke NeqSim.
    rows = [line for line in TEMPLATE.splitlines() if line.startswith("|")]
    assert len(rows) == 3
    assert "\n".join(rows) in section
    for field in (
        "Before calculation",
        "NeqSim version",
        "pinned workflow commit",
        "input revision",
        "binding bounds",
        "failed cases",
        "work excluded",
        "held-out observation",
    ):
        assert field in section


def test_final_report_keeps_evidence_without_running_a_study():
    path = SKILLS / "reporting/neqsim-final-report-writing-style/SKILL.md"
    text = path.read_text(encoding="utf-8")
    section = text.split("### Preserve the study evidence", 1)[1].split("\n## ", 1)[0]
    assert "Before calculation" not in section
    for field in ("register", "held out", "binding limits", "pinned workflow commit"):
        assert field in section
