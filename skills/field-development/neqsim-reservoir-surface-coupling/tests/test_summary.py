"""Annual OPM summary handoff tests."""

import pytest
from reservoir_surface_coupling.summary import read_summary, replay_summary

HEADER = "year,FOPR_Sm3_d,FWPR_Sm3_d,FGPR_Sm3_d,FPR_bara\n"


def test_replay(tmp_path):
    path = tmp_path / "summary.csv"
    path.write_text(HEADER + "2030,75,25,900,210\n2031,0,0,0,200\n")

    def surface(case):
        if case["year"] == 2031:
            raise RuntimeError("no flow")
        return {
            "converged": True,
            "arrival_bara": 40,
            "arrival_C": 12,
            "hydrate_margin_C": -1,
            "wax_margin_C": 1,
        }

    result = replay_summary(path, "test", surface)
    assert result["profile"]["water_cut"] == [0.25, None]
    assert result["replay"][0]["output"]["hydrate_margin_C"] == -1
    assert result["replay"][1]["reason"] == "no flow"
    assert replay_summary(path, "test", lambda _: {})["replay"][0]["status"] == "failed"


@pytest.mark.parametrize("bad", ["nan", "-1", "inf", ""])
def test_invalid(tmp_path, bad):
    path = tmp_path / "summary.csv"
    path.write_text(HEADER + f"2030,{bad},25,900,210\n")
    with pytest.raises(ValueError, match="line 2"):
        read_summary(path, "test")


def test_duplicate_year(tmp_path):
    path = tmp_path / "summary.csv"
    path.write_text(HEADER + "2030,75,25,900,210\n" * 2)
    with pytest.raises(ValueError, match="increasing"):
        read_summary(path, "test")
