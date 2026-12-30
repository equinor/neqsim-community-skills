"""Tests for dynamic model identification."""

from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd
import pytest
from dynamic_identification import (
    align,
    find_assemblies,
    frozen_mask,
    run_identification,
    saturation,
)
from dynamic_identification.__main__ import main

needs_tsa = pytest.mark.skipif(
    find_assemblies() is None, reason="TimeSeriesAnalysis assemblies not installed"
)


def _series(values, start="2026-01-01", step_s=1.0):
    index = pd.date_range(
        start, periods=len(values), freq=pd.to_timedelta(step_s, unit="s"), tz="UTC"
    )
    return pd.Series(np.asarray(values, dtype=float), index=index)


def _closed_loop(n=1500, dt=1.0, gain=1.5, tau=20.0, delay=4, kp=0.4, ti=25.0, seed=3):
    rng = np.random.default_rng(seed)
    sp = np.full(n, 50.0)
    sp[400:], sp[1000:] = 55.0, 52.0
    dist = np.zeros(n)
    dist[700:] = 3.0
    y, u = np.zeros(n), np.zeros(n)
    x = integral = 0.0
    a = math.exp(-dt / tau)
    history = [30.0] * (delay + 1)
    y0 = 5 + gain * 30
    for i in range(n):
        error = sp[i] - (y[i - 1] if i else y0)
        integral += error * dt / ti
        u[i] = min(100.0, max(0.0, 30.0 + kp * (error + integral)))
        history.append(u[i])
        x = a * x + (1 - a) * gain * (history[-1 - delay] - 30.0)
        y[i] = y0 + x + dist[i] + rng.normal(0, 0.03)
    return y, sp, u


def test_align_holds_on_change_tags_and_masks_frozen_values():
    fast = _series(np.sin(np.arange(100) / 5.0))
    frozen = np.arange(100, dtype=float)
    frozen[40:60] = 7.0
    sparse = pd.Series(
        [1.0, 2.0],
        index=pd.DatetimeIndex(
            ["2026-01-01T00:00:00", "2026-01-01T00:00:50"], tz="UTC"
        ),
    )
    data = align(
        {"y": fast, "f": _series(frozen), "sp": sparse}, frozen_samples=10, hold=["sp"]
    )
    assert data["timebase_s"] == 1.0
    assert data["bad_fraction"]["sp"] == 0.0
    assert data["values"]["sp"][49] == 1.0 and data["values"]["sp"][50] == 2.0
    assert np.isnan(data["values"]["f"][45]) and not np.isnan(data["values"]["f"][30])
    assert frozen_mask(np.array([1, 1, 1, 2.0]), 3).tolist() == [
        True,
        True,
        True,
        False,
    ]
    stats = saturation(np.array([0.0, 0.1, 50, 100, 99.8, np.nan]), 0, 100)
    assert stats["at_min_fraction"] == pytest.approx(0.4) and stats[
        "at_max_fraction"
    ] == pytest.approx(0.4)


@needs_tsa
def test_open_loop_unit_model_recovers_gain_time_constant_and_delay():
    from dynamic_identification import identify_unit

    n, dt = 600, 1.0
    u = np.where(np.arange(n) < 100, 0.0, 1.0) + np.where(np.arange(n) >= 350, 0.5, 0.0)
    y, state, a = np.zeros(n), 0.0, math.exp(-1.0 / 30.0)
    for i in range(n):
        state = a * state + (1 - a) * 2.0 * u[max(i - 5, 0)]
        y[i] = 10.0 + state
    y += np.random.default_rng(1).normal(0, 0.02, n)
    y[300:305] = np.nan
    result = identify_unit(y, {"u": u}, dt)
    assert result["gains"]["u"] == pytest.approx(2.0, rel=0.05)
    assert result["time_constant_s"] == pytest.approx(30.0, rel=0.2)
    assert result["time_delay_s"] == pytest.approx(5.0, abs=2.0)


@needs_tsa
def test_pid_and_closed_loop_identification(tmp_path, capsys):
    y, sp, u = _closed_loop()
    folder = tmp_path / "data"
    folder.mkdir()
    for name, values in (("pv", y), ("sp", sp), ("out", u)):
        frame = pd.DataFrame(
            {
                "time": _series(values).index.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "value": values,
            }
        )
        frame.to_csv(folder / f"{name}.csv", index=False)
    config = {
        "series": {k: {"path": str(folder / f"{k}.csv")} for k in ("pv", "sp", "out")},
        "analyses": {
            "loop": {"pv": "pv", "sp": "sp", "out": "out", "out_range": [0, 100]}
        },
        "out_dir": str(tmp_path / "out"),
    }
    config["series"]["sp"]["hold"] = True
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    assert main(["run", str(path)]) == 0
    assert "status=ok" in capsys.readouterr().out
    evidence = json.loads(
        (tmp_path / "out" / "identification_evidence.json").read_text(encoding="utf-8")
    )
    pid = evidence["results"]["loop"]["pid"]
    assert (
        pid["usable"]
        and pid["kp"] == pytest.approx(0.4, rel=0.1)
        and pid["ti_s"] == pytest.approx(25, rel=0.2)
    )
    process = evidence["results"]["loop"]["process_closed_loop"]
    assert process["gains"]["controller_output"] == pytest.approx(1.5, rel=0.2)
    assert process["time_constant_s"] == pytest.approx(20.0, rel=0.3)
    assert (tmp_path / "out" / "identification.png").exists()


@needs_tsa
def test_flat_data_is_reported_unusable(tmp_path):
    rng = np.random.default_rng(0)
    pv = 49.0 + rng.normal(0, 0.01, 400)
    files = {}
    for name, values in (
        ("pv", pv),
        ("sp", np.full(400, 49.0)),
        ("out", 80.0 + rng.normal(0, 0.01, 400)),
    ):
        files[name] = tmp_path / f"{name}.csv"
        pd.DataFrame(
            {"time": _series(values, step_s=3600).index, "avg": values}
        ).to_csv(files[name], index=False)
    evidence = run_identification(
        {
            "series": {k: {"path": str(p)} for k, p in files.items()},
            "analyses": {"loop": {"pv": "pv", "sp": "sp", "out": "out"}},
        }
    )
    assert any("setpoint never changes" in w for w in evidence["warnings"])
    loop = evidence["results"]["loop"]
    assert not (loop["pid"]["usable"] and loop["process_closed_loop"]["usable"])


def test_missing_file_blocks(tmp_path):
    evidence = run_identification(
        {"series": {"pv": {"path": str(tmp_path / "nope.csv")}}}
    )
    assert evidence["status"] == "blocked" and "pv" in evidence["missing"][0]


@needs_tsa
def test_neqsim_physics_checks_identified_dynamics_and_separates_faults():
    pytest.importorskip("neqsim")
    from dynamic_identification import identify_unit
    from dynamic_identification.neqsim_bridge import (
        automation_evaluator,
        compare_gains,
        physics_residuals,
        simulate_unit,
        steady_gains,
        two_residual_diagnosis,
    )
    from neqsim import jneqsim

    gas = jneqsim.thermo.system.SystemSrkEos(298.15, 30.0)
    for name, x in (("methane", 0.9), ("ethane", 0.07), ("propane", 0.03)):
        gas.addComponent(name, x)
    gas.setMixingRule("classic")
    feed = jneqsim.process.equipment.stream.Stream("feed", gas)
    feed.setFlowRate(20.0, "kg/sec")
    comp = jneqsim.process.equipment.compressor.Compressor("comp", feed)
    comp.setOutletPressure(90.0, "bara")
    comp.setPolytropicEfficiency(0.78)
    comp.setUsePolytropicCalc(True)
    process = jneqsim.process.processmodel.ProcessSystem()
    process.add(feed)
    process.add(comp)
    process.run()
    evaluate = automation_evaluator(
        process,
        {
            "flow": "feed.flowRate|kg/sec",
            "ps": "feed.pressure|bara",
            "eta": "comp.polytropicEfficiency|",
        },
        {"power": "comp.power|kW", "tout": "comp.outletStream.temperature|C"},
    )
    physics = steady_gains(
        evaluate, {"flow": 20.0, "ps": 30.0}, {"flow": 0.5, "ps": 0.5}, ["power"]
    )
    assert physics["relative_step_error"] < 0.03
    gains = physics["gains"]["power"]
    assert gains["flow"] > 0 > gains["ps"]

    # Historian from the NeqSim steady map through a 60 s lag; identification must agree with NeqSim.
    n, dt, tau = 600, 10.0, 60.0
    rng = np.random.default_rng(5)
    flow = 20 + np.repeat(rng.uniform(-2, 2, n // 60 + 1), 60)[:n]
    press = 30 + np.repeat(rng.uniform(-2, 2, n // 90 + 1), 90)[:n]
    static = 4400.0 + gains["flow"] * (flow - 20) + gains["ps"] * (press - 30)
    y, a = np.empty(n), math.exp(-dt / tau)
    y[0] = static[0]
    for k in range(1, n):
        y[k] = a * y[k - 1] + (1 - a) * static[k]
    y += rng.normal(0, 5, n)
    model = identify_unit(
        y[:400], {"flow": flow[:400], "ps": press[:400]}, dt, estimate_delay=False
    )
    assert model["method"] == "linear" and model["time_constant_s"] == pytest.approx(
        55.0, rel=0.2
    )
    assert compare_gains(model["gains"], gains, tolerance=0.1)["all_consistent"]
    replay = simulate_unit(model, {"flow": flow, "ps": press}, dt)
    assert np.sqrt(np.mean((replay[400:] - y[400:]) ** 2)) < 30.0

    # An efficiency drop moves power and temperature; a meter bias moves power alone.
    w = 90
    f2, p2 = 20 + 2 * np.sin(np.arange(w) / 7), 30 + 2 * np.cos(np.arange(w) / 11)
    expected = np.array(
        [
            [evaluate({"flow": f, "ps": p, "eta": 0.78})[k] for k in ("power", "tout")]
            for f, p in zip(f2, p2)
        ]
    )
    observed = expected.copy()
    for i in range(55, 70):
        point = evaluate({"flow": f2[i], "ps": p2[i], "eta": 0.73})
        observed[i] = [point["power"], point["tout"]]
    observed += rng.normal(size=(w, 2)) * [20, 0.1]
    observed[78:, 0] += 400
    res = physics_residuals(
        {"power": observed[:, 0], "tout": observed[:, 1]},
        {"power": expected[:, 0], "tout": expected[:, 1]},
        slice(0, 40),
    )
    labels = two_residual_diagnosis(res["power"]["flag"], res["tout"]["flag"])
    assert labels[65].startswith("physical") and labels[85].startswith("measurement")
    assert labels[30] == "within baseline"


def test_step_forecast_recovers_timing_and_beats_persistence():
    from dynamic_identification.step_prediction import (
        detect_steps,
        fit_step_dynamics,
        fopdt_step,
        hybrid_step_forecast,
        pooled_dynamics,
        score_forecast,
    )

    rng = np.random.default_rng(7)
    t = np.arange(-7200.0, 21600.0 + 1.0, 300.0)
    fits = []
    for dy in (1.5, -2.0, 0.8):
        y = 60.0 + fopdt_step(t, dy, 1800.0, 600.0) + rng.normal(0.0, 0.1, t.size)
        fits.append(fit_step_dynamics(t, y))
    for f, dy in zip(fits, (1.5, -2.0, 0.8)):
        assert f["dy"] == pytest.approx(dy, abs=0.15) and f["snr"] > 3.0
    dyn = pooled_dynamics(fits)
    assert dyn["tau_s"] == pytest.approx(1800.0, rel=0.35) and dyn[
        "delay_s"
    ] == pytest.approx(600.0, abs=300.0)

    y = 60.0 + fopdt_step(t, -1.2, 1800.0, 600.0) + rng.normal(0.0, 0.1, t.size)
    fc = hybrid_step_forecast(
        60.0, -1.1, dyn["tau_s"], dyn["delay_s"], horizon_s=21600.0, timebase_s=300.0
    )
    assert fc["y_final"] == pytest.approx(58.9) and fc["t95_s"] > fc["t63_s"]
    s = score_forecast(y[t >= 0], fc["y"], 60.0)
    assert s["skill"] > 0.5 and s["sign_agrees"]
    with pytest.raises(ValueError):
        pooled_dynamics([{"snr": 1.0, "tau_s": 1.0, "delay_s": 0.0}])

    idx = pd.date_range("2026-01-01", periods=200, freq="5min")
    moves = pd.DataFrame(
        {"w1": np.r_[np.full(100, 30.0), np.full(100, 22.0)], "w2": np.full(200, 40.0)},
        index=idx,
    )
    steps = detect_steps(
        moves, min_step=3.0, step_samples=6, quiet_before=24, quiet_after=72
    )
    assert (
        len(steps) == 1
        and steps[0]["variable"] == "w1"
        and steps[0]["du"] == pytest.approx(-8.0)
    )
    moves.loc[idx[110], "w2"] = 45.0
    assert (
        detect_steps(
            moves, min_step=3.0, step_samples=6, quiet_before=24, quiet_after=72
        )
        == []
    )


def test_advisory_loop_plans_gates_and_paces_moves():
    from dynamic_identification.advisory import (
        gain_update,
        linear_soft_sensor,
        physics_gate,
        plan_moves,
        response_time,
        schedule_moves,
        sensitivity_matrix,
    )

    base = {"oil": 15000.0, "sep_load": 92.0, "gas_inj": 94.0}
    G = sensitivity_matrix(
        base,
        {
            "subsea": (10.0, {"oil": 15600.0, "sep_load": 97.5, "gas_inj": 96.6}),
            "tlp_hp": (10.0, {"oil": 15400.0, "sep_load": 95.6, "gas_inj": 100.3}),
            "tlp_lp": (10.0, {"oil": 15100.0, "gas_inj": 95.4}),
        },
    )
    assert G["subsea"]["oil"] == pytest.approx(60.0) and G["tlp_lp"]["sep_load"] == 0.0
    plan = plan_moves(
        G,
        base,
        {"oil": 1.0},
        {"sep_load": 98.0, "gas_inj": 98.0},
        {lv: (-10.0, 15.0) for lv in G},
    )
    pred = plan["predicted"]
    assert (
        pred["sep_load"] <= 98.0 + 1e-6
        and pred["gas_inj"] <= 98.0 + 1e-6
        and plan["objective_gain"] > 600.0
    )
    assert set(plan["binding"]) == {"sep_load", "gas_inj"}
    over = plan_moves(
        G,
        dict(base, sep_load=101.0),
        {"oil": 1.0},
        {"sep_load": 98.0, "gas_inj": 98.0},
        {lv: (-10.0, 15.0) for lv in G},
    )
    assert (
        over["predicted"]["sep_load"] <= 101.0 + 1e-6
    )  # exceeded limit may not get worse

    steps = schedule_moves(
        {"tlp_lp": 7.5, "subsea": 10.0},
        {"subsea": 60.0, "tlp_lp": 10.0},
        5.0,
        3 * 3600.0,
    )
    assert [s["lever"] for s in steps] == ["subsea", "subsea", "tlp_lp", "tlp_lp"]
    assert steps[-1]["step"] == pytest.approx(2.5) and steps[2][
        "time_s"
    ] == pytest.approx(6 * 3600.0)

    assert not gain_update(50.0, 60.0, n_moves=1, fit_pct=80.0)["accept"]
    assert not gain_update(50.0, 60.0, n_moves=3, fit_pct=80.0, uncertainty=25.0)[
        "accept"
    ]
    assert not gain_update(150.0, 60.0, n_moves=3, fit_pct=80.0)["accept"]
    assert gain_update(50.0, 60.0, n_moves=3, fit_pct=80.0, uncertainty=5.0)["accept"]
    assert (
        physics_gate(-344.0, 536.0)[0] is False
        and physics_gate(1157.0, 492.0)[0] is False
    )
    assert physics_gate(603.0, 578.0)[0]

    rt = response_time({"time_constant_s": 60.0, "time_delay_s": 3900.0})
    assert rt["t63_s"] == pytest.approx(3960.0)
    meas = pd.DataFrame({"P3": [0.86, 1.06], "T3": [57.8, 57.8]})
    rvp = linear_soft_sensor(
        0.566, {"P3": 0.86, "T3": 57.8}, {"P3": 0.26, "T3": -0.009}, meas
    )
    assert rvp.iloc[1] == pytest.approx(0.566 + 0.052)


def test_schedule_keeps_the_limits_after_every_step():
    pytest.importorskip("scipy")
    from dynamic_identification.advisory import plan_moves, schedule_moves

    # NeqSim-Colab issue 774: two well groups share a compressor at 96 % load, and the limit is 100 %.
    gains = {"A": {"oil": 1.0, "load": 1.0}, "B": {"oil": 0.6, "load": 2.0}}
    state = {"load": 96.0, "oil": 1000.0}
    plan = plan_moves(
        gains, state, {"oil": 1.0}, {"load": 100.0}, {"A": (-10, 20), "B": (-8, 8)}
    )
    value = {"A": 1.0, "B": 0.6}
    steps = schedule_moves(
        plan["moves"],
        value,
        5.0,
        1800.0,
        gains=gains,
        state=state,
        limits={"load": 100.0},
    )
    assert max(s["state"]["load"] for s in steps) <= 100.0 + 1e-6
    assert all(s["within_limits"] for s in steps)
    for lever, move in plan["moves"].items():
        assert sum(s["step"] for s in steps if s["lever"] == lever) == pytest.approx(
            move
        )
    assert steps[-1]["state"]["oil"] == pytest.approx(1015.2)
    assert steps[0]["lever"] == "B" and steps[1]["time_s"] == pytest.approx(1800.0)

    # Over the limit from the start: no step makes it worse.
    steps = schedule_moves(
        {"A": 5.0, "B": -5.0},
        value,
        5.0,
        1.0,
        gains=gains,
        state={"load": 104.0, "oil": 0.0},
        limits={"load": 100.0},
    )
    assert [s["lever"] for s in steps] == ["B", "A"]

    # Each move alone breaks one of two limits: the steps are marked.
    crossed = {"A": {"x": 1.0, "y": -1.0}, "B": {"x": -1.0, "y": 1.0}}
    steps = schedule_moves(
        {"A": 1.0, "B": 1.0},
        value,
        5.0,
        1.0,
        gains=crossed,
        state={"x": 10.0, "y": 10.0},
        limits={"x": 10.0, "y": 10.0},
    )
    assert len(steps) == 2 and not any(s["within_limits"] for s in steps)
    with pytest.warns(UserWarning, match="did not check the limits"):
        schedule_moves({"A": 1.0}, value, 5.0, 1.0)


def test_secondary_flag_alone_has_its_own_label():
    from dynamic_identification.neqsim_bridge import two_residual_diagnosis

    labels = two_residual_diagnosis(
        [False, False, True, True], [True, False, True, False]
    )
    assert "secondary only" in labels[0] and len(set(labels)) == 4
    assert (
        "secondary only" in two_residual_diagnosis([False], [True], ("a", "b", "c"))[0]
    )


def test_fast_and_slow_steps_are_fitted():
    from dynamic_identification.step_prediction import fit_step_dynamics

    def response(tau, delay, interval, end):
        t = np.arange(-60.0 * interval, end, interval)
        y = 100.0 + np.where(
            t > delay, 8.0 * (1 - np.exp(-np.clip(t - delay, 0, None) / tau)), 0.0
        )
        return t, y + np.random.default_rng(1).normal(0, 0.2, len(t))

    for tau, delay, interval, end in ((20, 10, 1, 300), (900, 300, 60, 14400)):
        fit = fit_step_dynamics(*response(tau, delay, interval, end))
        assert fit["tau_s"] == pytest.approx(tau, rel=0.2)
        assert fit["delay_s"] == pytest.approx(delay, rel=0.2)
        assert fit["dy"] == pytest.approx(8.0, rel=0.02)
        assert not fit["at_range_end"]
    t, y = response(20, 10, 1, 300)
    assert fit_step_dynamics(t, y, taus_s=[60, 120], delays_s=[0.0])["at_range_end"]
