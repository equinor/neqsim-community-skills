import csv
import subprocess
import zipfile
from pathlib import Path

import pytest
from unisim_flare_automation import (
    FlareNetwork,
    FlareRunner,
    FlareRunRequest,
    build_run_script,
    extract_scenarios,
    list_scenarios,
    nps_outside_diameter_mm,
    rate_limit_inputs,
)
from unisim_flare_automation import runner as runner_module

EDGES = [
    {
        "From": "PSV-A",
        "FromType": "ReliefValves",
        "Role": "Outlet",
        "To": "tail-a",
        "ToType": "clsPipe",
    },
    {
        "From": "PSV-B",
        "FromType": "ReliefValves",
        "Role": "Outlet",
        "To": "tail-b",
        "ToType": "clsPipe",
    },
    {
        "From": "PV-1",
        "FromType": "ControlValves",
        "Role": "Outlet",
        "To": "cv-line",
        "ToType": "clsPipe",
    },
    {
        "From": "Tee1",
        "FromType": "Tees",
        "Role": "Upstream",
        "To": "tail-a",
        "ToType": "clsPipe",
    },
    {
        "From": "Tee1",
        "FromType": "Tees",
        "Role": "Branch",
        "To": "tail-b",
        "ToType": "clsPipe",
    },
    {
        "From": "Tee1",
        "FromType": "Tees",
        "Role": "Downstream",
        "To": "sub",
        "ToType": "clsPipe",
    },
    {
        "From": "Tee2",
        "FromType": "Tees",
        "Role": "Upstream",
        "To": "sub",
        "ToType": "clsPipe",
    },
    {
        "From": "Tee2",
        "FromType": "Tees",
        "Role": "Branch",
        "To": "cv-line",
        "ToType": "clsPipe",
    },
    {
        "From": "Tee2",
        "FromType": "Tees",
        "Role": "Downstream",
        "To": "header",
        "ToType": "clsPipe",
    },
    {
        "From": "TIP-1",
        "FromType": "Tips",
        "Role": "Inlet",
        "To": "header",
        "ToType": "clsPipe",
    },
]


def _write_csv(path: Path, rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def test_project_scenarios_are_listed_and_extracted(tmp_path: Path) -> None:
    usf = tmp_path / "plant.usf"
    with zipfile.ZipFile(usf, "w") as archive:
        archive.writestr("fnxyy.tmp", b"network")
        archive.writestr("Case A.scn", b"a")
        archive.writestr("Case B.scn", b"bb")
    assert list_scenarios(usf) == ["Case A", "Case B"]
    out = extract_scenarios(usf, tmp_path / "work")
    assert out["__project__"].read_bytes() == usf.read_bytes()
    assert out["Case B"].read_bytes() == b"bb"
    assert usf.exists()


def test_non_zip_project_is_rejected(tmp_path: Path) -> None:
    bad = tmp_path / "x.usf"
    bad.write_bytes(b"not a zip")
    with pytest.raises(ValueError):
        list_scenarios(bad)


def test_routes_follow_the_network_to_the_tip() -> None:
    net = FlareNetwork(EDGES)
    assert net.tip == "tip-1"
    assert net.route("PSV-A") == ["tail-a", "sub", "header"]
    assert net.route("pv-1") == ["cv-line", "header"]
    with pytest.raises(KeyError):
        net.route("unknown")


def test_script_contains_the_com_workarounds() -> None:
    script = build_run_script()
    for needle in (
        "UniSimFlare.Application",
        "OpenModel([ref]$f)",
        "BinaryFormatter",
        "$scn.Copy([ref]$src)",
        "$scn.SegRes",
        "GetOwner()",
        "ConObject($k)",
        "CalculateMe = $true",
        "Solve-At $lastOk",
        "max_substeps",
    ):
        assert needle in script


def test_runner_uses_hidden_32bit_host(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ps = tmp_path / "powershell.exe"
    ps.write_text("")
    calls = {}

    class FakePopen:
        pid = 4242
        returncode = 0

        def __init__(self, cmd, **kwargs):
            calls["cmd"] = cmd
            calls["kwargs"] = kwargs
            _write_csv(
                tmp_path / "out" / "run_log.csv",
                [{"factor": "1.0", "done": "True", "solve_s": "12.0"}],
            )

        def communicate(self, timeout=None):
            calls["timeout"] = timeout
            return "", ""

    class FakeGuard:
        def stop(self):
            calls["guard_stopped"] = True

        def report_lines(self):
            return ["FLARE DIALOG answered (info): 'Solved' -> OK"]

    def fake_guard(pid, out):
        calls["guard_pid"] = pid
        return FakeGuard()

    monkeypatch.setattr(subprocess, "Popen", FakePopen)
    monkeypatch.setattr(runner_module, "_start_dialog_guard", fake_guard)
    req = FlareRunRequest(
        project=str(tmp_path / "p.usf"), output_dir=str(tmp_path / "out"), factors=[1.0]
    )
    log = FlareRunner(ps).run(req)
    assert log[0]["done"] == "True"
    assert calls["cmd"][0] == str(ps)
    assert calls["kwargs"]["creationflags"] == getattr(
        subprocess, "CREATE_NO_WINDOW", 0
    )
    assert (tmp_path / "out" / "_request.json").exists()
    assert calls["guard_pid"] == 4242 and calls["guard_stopped"]
    assert "answered" in (tmp_path / "out" / "dialogs.txt").read_text(encoding="utf-8")


def test_request_validation() -> None:
    with pytest.raises(ValueError):
        FlareRunRequest(project="p", output_dir="o", factors=[]).validate()
    with pytest.raises(ValueError):
        FlareRunRequest(
            project="p", output_dir="o", mass_flow_override_kgh={"PSV-A": 0.0}
        ).validate()
    # 0.8125 and 0.813 both give pipes_f0.813.csv, so the second trial would overwrite the first
    with pytest.raises(ValueError, match="0.813"):
        FlareRunRequest(
            project="p", output_dir="o", factors=[0.812, 0.8125, 0.813]
        ).validate()
    FlareRunRequest(
        project="p", output_dir="o", factors=[0.812, 0.8126, 0.814]
    ).validate()


def test_nominal_size_to_outside_diameter() -> None:
    assert nps_outside_diameter_mm("8 inch") == 219.1
    assert nps_outside_diameter_mm("36 inch") == pytest.approx(914.4)
    assert nps_outside_diameter_mm("-", default_mm=219.1) == 219.1
    with pytest.raises(ValueError):
        nps_outside_diameter_mm("-")


def test_rate_limit_inputs_from_run_files(tmp_path: Path) -> None:
    _write_csv(tmp_path / "network_edges.csv", EDGES)
    base = 100000.0
    for f in (0.5, 0.8, 1.0):
        w = base * f
        pipes = [
            {
                "Pipe": "tail-a",
                "W_kgh": w,
                "Nominal": "8 inch",
                "Wall_mm": 8.18,
                "Len_m": 3.0,
                "MachMax": 0.3 * f,
            },
            {
                "Pipe": "tail-b",
                "W_kgh": w,
                "Nominal": "8 inch",
                "Wall_mm": 8.18,
                "Len_m": 3.0,
                "MachMax": 0.3 * f,
            },
            {
                "Pipe": "sub",
                "W_kgh": 2 * w,
                "Nominal": "18 inch",
                "Wall_mm": 7.92,
                "Len_m": 5.0,
                "MachMax": 0.5 * f,
            },
            {
                "Pipe": "cv-line",
                "W_kgh": 50000,
                "Nominal": "12 inch",
                "Wall_mm": 10.3,
                "Len_m": 2.0,
                "MachMax": 0.2,
            },
            {
                "Pipe": "header",
                "W_kgh": 2 * w + 50000,
                "Nominal": "36 inch",
                "Wall_mm": 19.05,
                "Len_m": 150,
                "MachMax": 0.66 * f,
            },
        ]
        _write_csv(tmp_path / f"pipes_f{f:.3f}.csv", pipes)
        src = [
            {
                "Type": "ReliefValves",
                "Name": n,
                "Scaled": "True",
                "Mass_kgh": w,
                "Pin_bara": 32.28,
                "T_C": 51.8,
                "MW": 20.2,
                "SPL_dB": 165.0,
                "InletDp_bar": 0.05 * f * f,
                "BP_total_bara": 10.0 * f,
                "BP_static_bara": 9.5 * f,
                "BP_allow_bara": 12.3,
            }
            for n in ("PSV-A", "PSV-B")
        ] + [
            {
                "Type": "ControlValves",
                "Name": "PV-1",
                "Scaled": "False",
                "Mass_kgh": 50000,
                "Pin_bara": 22,
                "T_C": 70,
                "MW": 21.7,
                "SPL_dB": 162.0,
                "InletDp_bar": "",
                "BP_total_bara": "",
                "BP_static_bara": "",
                "BP_allow_bara": "",
            }
        ]
        _write_csv(tmp_path / f"sources_f{f:.3f}.csv", src)
    inputs = rate_limit_inputs(tmp_path)
    assert inputs["factors"] == [0.5, 0.8, 1.0]
    assert inputs["base_rate_kgh"] == pytest.approx(base)
    assert [s["name"] for s in inputs["relieving"]] == ["PSV-A", "PSV-B"]
    assert inputs["relieving"][0]["route"] == ["tail-a", "sub", "header"]
    assert inputs["relieving"][0]["back_pressure_bara"] == pytest.approx(
        [4.75, 7.6, 9.5]
    )
    assert inputs["fixed"][0]["route"] == ["cv-line", "header"]
    assert inputs["segments"]["sub"]["Di_mm"] == pytest.approx(457.2 - 2 * 7.92)
    assert inputs["mach_utilisation"][-1] == pytest.approx(0.66 / 0.6)
    assert inputs["back_pressure_utilisation"][-1] == pytest.approx(10.0 / 12.3)
    assert inputs["tail_pipes"] == ["tail-a", "tail-b"]


def test_script_keeps_pipes_that_flow_against_their_drawn_direction() -> None:
    """A looped header has pipes with negative flow; they must be reported, not skipped."""
    script = build_run_script()
    assert "$w -le 0" not in script
    assert "if ($w -eq 0) { continue }" in script
    assert "W_kgh = [math]::Abs($w); Reversed = $rev" in script
    assert "$mach += [math]::Abs($m)" in script
    assert "[array]::Reverse($pres)" in script
