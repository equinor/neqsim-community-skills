import csv
from pathlib import Path

import pytest
from unisim_flare_automation import (
    AcceptanceLimits,
    FlareNetwork,
    classify_pipes,
    evaluate_run,
    select_trials,
    superimposed_back_pressure,
    tip_exit_mach,
)


def _edge(src: str, src_type: str, role: str, pipe: str) -> dict:
    return {
        "From": src,
        "FromType": src_type,
        "Role": role,
        "To": pipe,
        "ToType": "clsPipe",
    }


EDGES = [
    _edge("PSV-A", "ReliefValves", "Outlet", "tail-a"),
    _edge("PSV-B", "ReliefValves", "Outlet", "tail-b"),
    _edge("PV-1", "ControlValves", "Outlet", "cv-line"),
    _edge("Tee1", "Tees", "Upstream", "tail-a"),
    _edge("Tee1", "Tees", "Branch", "tail-b"),
    _edge("Tee1", "Tees", "Downstream", "sub"),
    _edge("Tee2", "Tees", "Upstream", "sub"),
    _edge("Tee2", "Tees", "Branch", "cv-line"),
    _edge("Tee2", "Tees", "Downstream", "header"),
    _edge("TIP-1", "Tips", "Inlet", "header"),
]
LIMITS = AcceptanceLimits(
    back_pressure_barg=12.0,
    mach_tail_pipe=0.7,
    mach_sub_header=0.6,
    mach_main_header=0.6,
    mach_tip=1.0,
    rho_v2=200000.0,
)


def _write(path: Path, rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def test_pipes_are_classified_by_route_and_other_sources() -> None:
    net = FlareNetwork(EDGES)
    classes = classify_pipes(net, {"Tee1", "Tee2"}, ["PSV-A", "PSV-B"], ["PV-1"])
    assert classes == {
        "tail-a": "tail pipe",
        "tail-b": "tail pipe",
        "sub": "sub-header",
        "header": "main header",
        "cv-line": "control-valve tail pipe",
    }


DRUM_EDGES = EDGES[:-1] + [
    _edge("KOD-1", "HorizontalSeparators", "Primary Inlet", "header"),
    _edge("KOD-1", "HorizontalSeparators", "Outlet", "stack"),
    _edge("TIP-1", "Tips", "Inlet", "stack"),
]


def test_header_downstream_of_the_knock_out_drum_is_its_own_class() -> None:
    net = FlareNetwork(DRUM_EDGES)
    args = (net, {"Tee1", "Tee2"}, ["PSV-A", "PSV-B"], ["PV-1"])
    assert classify_pipes(*args)["stack"] == "main header"
    classes = classify_pipes(*args, drums={"KOD-1"})
    assert classes["stack"] == "drum-to-tip header"
    assert classes["header"] == "main header"


def _drum_run(folder: Path, factors: tuple[float, ...], cv_tail_mach) -> None:
    """Write a run folder where the pipe from the drum to the tip is at Mach 0.8 at the highest rate."""
    _write(folder / "network_edges.csv", DRUM_EDGES)
    for f in factors:
        w = 100000.0 * f

        def pipe(name: str, flow: float, mach: float) -> dict:
            return {
                "Pipe": name,
                "W_kgh": flow,
                "MachMax": mach,
                "RhoV2Max": 1000.0,
                "T_in": 40,
                "MW": 20,
            }

        _write(
            folder / f"pipes_f{f:.3f}.csv",
            [
                pipe("tail-a", w, 0.3),
                pipe("tail-b", w, 0.3),
                pipe("sub", 2 * w, 0.4),
                pipe("cv-line", 30000, cv_tail_mach(f)),
                pipe("header", 2 * w + 30000, 0.5),
                pipe("stack", 2 * w + 30000, 0.8 * f),
            ],
        )
        _write(
            folder / f"sources_f{f:.3f}.csv",
            [
                {"Name": "PSV-A", "Mass_kgh": w, "BP_total_bara": 9.0 * f, "k": 1.3},
                {"Name": "PSV-B", "Mass_kgh": w, "BP_total_bara": 9.0 * f, "k": 1.3},
                {"Name": "PV-1", "Mass_kgh": 30000, "BP_total_bara": 2, "k": 1.3},
            ],
        )


def test_drum_to_tip_header_has_its_own_mach_limit(tmp_path: Path) -> None:
    _drum_run(tmp_path, (0.5, 0.7, 1.0), lambda f: 0.2)
    as_main = evaluate_run(str(tmp_path), ["PSV-A", "PSV-B"], LIMITS, 2000.0)
    assert as_main["rows"][-1]["failing"] == ["Mach main header"]
    limits = AcceptanceLimits(12.0, 0.7, 0.6, 0.6, 1.0, 200000.0, mach_drum_to_tip=1.0)
    own = evaluate_run(str(tmp_path), ["PSV-A", "PSV-B"], limits, 2000.0)
    assert own["rows"][-1]["all_pass"]
    assert own["rows"][-1]["mach_drum-to-tip header"] == pytest.approx(0.8)
    assert own["rows"][-1]["utilisation"]["Mach drum-to-tip header"] == pytest.approx(
        0.8
    )
    assert own["rows"][-1]["mach_main header"] == pytest.approx(0.5)


def test_common_study_basis_accepts_a_header_between_the_two_limits(
    tmp_path: Path,
) -> None:
    _drum_run(tmp_path, (1.0,), lambda f: 0.2)
    psvs = ["PSV-A", "PSV-B"]
    basis = AcceptanceLimits.common_study_basis()
    assert evaluate_run(str(tmp_path), psvs, basis, 2000.0)["rows"][-1]["all_pass"]
    strict = AcceptanceLimits.common_study_basis(header_mach=0.45)
    row = evaluate_run(str(tmp_path), psvs, strict, 2000.0)["rows"][-1]
    assert row["failing"] == ["Mach main header"]


def test_other_source_tail_pipe_is_reported_but_does_not_limit_the_psv_rate(
    tmp_path: Path,
) -> None:
    # the back pressure rises with the PSV rate, so the Mach number behind the control valve falls
    _drum_run(tmp_path, (0.5, 0.7, 1.0), lambda f: 0.5 / f)
    limits = AcceptanceLimits(12.0, 0.7, 0.6, 0.6, 1.0, 200000.0, mach_drum_to_tip=1.0)
    out = evaluate_run(str(tmp_path), ["PSV-A", "PSV-B"], limits, 2000.0)
    low, high = out["rows"][0], out["rows"][-1]
    assert low["mach_control-valve tail pipe"] == pytest.approx(1.0)
    assert not low["other_tail_pass"] and low["all_pass"]
    assert high["other_tail_pass"]
    assert out["trials"]["final_accepted"] is high


def test_superimposed_back_pressure_is_never_below_atmospheric(tmp_path: Path) -> None:
    # total back pressure proportional to the rate extrapolates to 0 bara at zero PSV flow
    _drum_run(tmp_path, (0.5, 0.7, 1.0), lambda f: 0.2)
    fitted = evaluate_run(str(tmp_path), ["PSV-A", "PSV-B"], LIMITS, 2000.0)
    assert fitted["superimposed_bara"]["PSV-A"] == pytest.approx(1.01325)
    top = fitted["rows"][-1]
    assert top["bp_builtup_bar"] == pytest.approx(top["bp_total_barg"])
    given = evaluate_run(
        str(tmp_path), ["PSV-A", "PSV-B"], LIMITS, 2000.0, superimposed_bara=1.2
    )
    assert given["superimposed_basis"] == "given"
    assert given["rows"][-1]["bp_builtup_bar"] == pytest.approx(9.0 - 1.2)


def test_tip_exit_mach_is_sonic_at_the_sonic_flux() -> None:
    k, mw, t0, d = 1.3, 20.0, 50.0, 500.0
    t = (t0 + 273.15) / (1 + 0.5 * (k - 1))
    sonic_kgh = (
        1.01325e5
        * (k * mw / 1000 / (8.314462618 * t)) ** 0.5
        * 3.141592653589793
        / 4
        * (d / 1000) ** 2
        * 3600
    )
    assert tip_exit_mach(sonic_kgh, t0, mw, k, d) == pytest.approx(1.0, abs=1e-6)
    assert tip_exit_mach(0.5 * sonic_kgh, t0, mw, k, d) < 1.0
    assert tip_exit_mach(1.2 * sonic_kgh, t0, mw, k, d) == pytest.approx(1.2, rel=1e-6)


def test_superimposed_back_pressure_is_the_quadratic_intercept() -> None:
    f = [0.4, 0.6, 0.8, 1.0]
    assert superimposed_back_pressure(
        f, [1.3 + 2 * x + 5 * x * x for x in f]
    ) == pytest.approx(1.3, abs=1e-9)
    with pytest.raises(ValueError):
        superimposed_back_pressure([0.5, 1.0], [2.0, 3.0])


def test_final_accepted_is_below_the_first_failure_even_if_a_criterion_recovers() -> (
    None
):
    rows = [
        {"W_psv_kgh": 10.0, "all_pass": True},
        {"W_psv_kgh": 20.0, "all_pass": True},
        {"W_psv_kgh": 20.1, "all_pass": False},
        {"W_psv_kgh": 40.0, "all_pass": True},
    ]
    trials = select_trials(rows)
    assert trials["final_accepted"]["W_psv_kgh"] == 20.0
    assert trials["first_failed"]["W_psv_kgh"] == 20.1
    assert trials["initial"]["W_psv_kgh"] == 40.0
    assert trials["bracketed"]


def test_run_folder_is_evaluated_with_all_criteria_and_aiv(tmp_path: Path) -> None:
    _write(tmp_path / "network_edges.csv", EDGES)
    for f in (0.4, 0.7, 1.0):
        w = 100000.0 * f
        pipes = [
            {
                "Pipe": "tail-a",
                "W_kgh": w,
                "MachMax": 0.3 * f,
                "RhoV2Max": 50000 * f * f,
                "T_in": 40,
                "MW": 20,
            },
            {
                "Pipe": "tail-b",
                "W_kgh": w,
                "MachMax": 0.3 * f,
                "RhoV2Max": 50000 * f * f,
                "T_in": 40,
                "MW": 20,
            },
            {
                "Pipe": "sub",
                "W_kgh": 2 * w,
                "MachMax": 0.7 * f,
                "RhoV2Max": 90000 * f * f,
                "T_in": 40,
                "MW": 20,
            },
            {
                "Pipe": "cv-line",
                "W_kgh": 30000,
                "MachMax": 0.2,
                "RhoV2Max": 150000,
                "T_in": 40,
                "MW": 20,
            },
            {
                "Pipe": "header",
                "W_kgh": 2 * w + 30000,
                "MachMax": 0.5 * f,
                "RhoV2Max": 80000 * f * f,
                "T_in": 40,
                "MW": 20,
            },
        ]
        src = [
            {"Name": "PSV-A", "Mass_kgh": w, "BP_total_bara": 2 + 8 * f * f, "k": 1.3},
            {"Name": "PSV-B", "Mass_kgh": w, "BP_total_bara": 2 + 8 * f * f, "k": 1.3},
            {"Name": "PV-1", "Mass_kgh": 30000, "BP_total_bara": 2, "k": 1.3},
        ]
        _write(tmp_path / f"pipes_f{f:.3f}.csv", pipes)
        _write(tmp_path / f"sources_f{f:.3f}.csv", src)
    out = evaluate_run(
        str(tmp_path),
        ["PSV-A", "PSV-B"],
        LIMITS,
        2000.0,
        aiv_margin_db=lambda w: (w - 60000.0) / 10000.0,
    )
    assert out["superimposed_bara"]["PSV-A"] == pytest.approx(2.0, abs=1e-9)
    low, mid, high = out["rows"]
    assert low["all_pass"] and low["split_ratio"] == 1.0
    assert mid["failing"] == ["AIV"]
    assert set(high["failing"]) == {"Mach sub-header", "AIV"}
    assert high["bp_builtup_bar"] == pytest.approx(8.0)
    assert out["trials"]["final_accepted"] is low
    assert out["trials"]["first_failed"] is mid
