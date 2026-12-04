import numpy as np
import pandas as pd
import pytest
from production_loss_accounting import (
    LOSS_COLUMNS,
    achievable_and_losses,
    gas_capacity_per_train,
    power_n_minus_1,
    train_availability,
    well_potential,
)


def _days(n, start="2025-01-01"):
    return pd.date_range(start, periods=n, freq="D")


def test_train_availability_takes_weakest_machine_and_clips():
    idx = _days(3)
    power = pd.DataFrame(
        {"A1": [10.0, 3.0, 0.0], "A2": [12.0, 10.0, 0.0], "B1": [5.0, 10.0, 20.0]},
        index=idx,
    )
    trains = {"A": ["A1", "A2"], "B": ["B1"]}
    rated = {"A1": 10.0, "A2": 10.0, "B1": 10.0}
    out = train_availability(power, trains, rated)
    # A1 day 2: 3 / 6 = 0.5 is the weakest machine; day 1 clipped to 1
    assert out["A"].tolist() == pytest.approx([1.0, 0.5, 0.0])
    assert out["B"].tolist() == pytest.approx([5.0 / 6.0, 1.0, 1.0])
    assert out["n_trains"].tolist() == pytest.approx([1.0 + 5.0 / 6.0, 1.5, 1.0])


def test_train_availability_with_no_trains_is_zero():
    idx = _days(2)
    out = train_availability(pd.DataFrame(index=idx), {}, {})
    assert out["n_trains"].tolist() == [0.0, 0.0]


def test_gas_capacity_uses_p90_per_train_count_and_skips_zero_trains():
    idx = _days(40)
    n = pd.Series([2.0] * 20 + [1.0] * 15 + [0.0] * 5, index=idx)
    gas = pd.Series(
        list(np.linspace(1.0, 2.0, 20)) + list(np.linspace(0.5, 1.0, 15)) + [0.1] * 5,
        index=idx,
    )
    per_train, table = gas_capacity_per_train(gas, n, min_days=10)
    assert not table.loc[0, "used"]
    p90_two = float(np.quantile(np.linspace(1.0, 2.0, 20), 0.9)) / 2.0
    p90_one = float(np.quantile(np.linspace(0.5, 1.0, 15), 0.9))
    assert per_train == pytest.approx((20 * p90_two + 15 * p90_one) / 35)


def test_well_potential_normalises_partial_days_and_is_zero_before_first_oil():
    idx = _days(6)
    rates = pd.DataFrame(
        {"W1": [100.0, 50.0, 100.0, 4.0, 100.0, 100.0], "W2": [0.0] * 3 + [80.0] * 3},
        index=idx,
    )
    hours = pd.DataFrame(
        {"W1": [24.0, 12.0, 24.0, 1.0, 24.0, 24.0], "W2": [0.0] * 3 + [24.0] * 3},
        index=idx,
    )
    pot = well_potential(rates, hours, window="30D", quantile=0.9)
    # 50 m3 in 12 h is a full-rate day; 1 h day is rejected and does not drag P90
    assert pot["W1"].tolist() == pytest.approx([100.0] * 6)
    assert pot["W2"].tolist() == pytest.approx([0.0, 0.0, 0.0, 80.0, 80.0, 80.0])
    assert pot["total"].iloc[-1] == pytest.approx(180.0)


def test_well_potential_explicit_first_oil_zeroes_earlier_days():
    idx = _days(4)
    rates = pd.DataFrame({"W1": [100.0] * 4}, index=idx)
    hours = pd.DataFrame({"W1": [24.0] * 4}, index=idx)
    pot = well_potential(rates, hours, first_oil={"W1": "2025-01-03"})
    assert pot["W1"].tolist() == pytest.approx([0.0, 0.0, 100.0, 100.0])


def _loss_case(actual):
    idx = _days(len(actual))
    return achievable_and_losses(
        actual_oil=pd.Series(actual, index=idx),
        well_potential_total=pd.Series(900.0, index=idx),
        n_trains=pd.Series([2.0, 1.0, 0.0][: len(actual)], index=idx),
        gor=100.0,
        gas_capacity_train=40000.0,
        nameplate=1000.0,
        reference_trains=2.0,
        registered_deferment=pd.Series(0.0, index=idx),
        period="MS",
    )


def test_losses_split_and_close_against_nameplate():
    daily, summary = _loss_case([700.0, 350.0, 0.0])
    # gas limit per train = 400; reference (2 trains) = 800
    assert daily["achievable_actual"].tolist() == pytest.approx([800.0, 400.0, 0.0])
    assert daily["well_potential_gap"].tolist() == pytest.approx([100.0] * 3)
    assert daily["gas_capacity_gap"].tolist() == pytest.approx([100.0] * 3)
    assert daily["train_availability_loss"].tolist() == pytest.approx(
        [0.0, 400.0, 800.0]
    )
    assert daily["operational_loss"].tolist() == pytest.approx([100.0, 50.0, 0.0])
    assert daily["closure_residual"].abs().max() == pytest.approx(0.0)
    month = summary.iloc[0]
    assert month["model_minus_registered"] == pytest.approx(1350.0)
    assert set(LOSS_COLUMNS) <= set(summary.columns)


def test_actual_above_achievable_gives_no_operational_loss_and_flags_excess():
    daily, _ = _loss_case([500.0, 450.0])
    second = daily.iloc[1]
    assert second["operational_loss"] == 0.0
    assert second["excess_over_achievable"] == pytest.approx(50.0)
    # train loss is measured from what was actually produced
    assert second["train_availability_loss"] == pytest.approx(350.0)


def test_power_n_minus_1_derives_train_power_and_margins():
    idx = _days(4)
    n = pd.Series([2.0, 2.0, 1.0, 1.0], index=idx)
    comp = n * 10.0
    gen = comp + 30.0
    table, basis = power_n_minus_1(
        gen,
        comp,
        n,
        generator_rating=25.0,
        n_generators=3,
        steam_turbine_rating=15.0,
        steam_turbine_availability=0.8,
    )
    assert basis["train_power"] == pytest.approx(10.0)
    assert basis["other_load_p50"] == pytest.approx(30.0)
    assert table.loc[2, "load_upper"] == pytest.approx(50.0)
    assert bool(table.loc[2, "ok_n_minus_1"]) is True
    assert table.loc[2, "margin_n_minus_1_with_st"] == pytest.approx(12.0)


def test_power_n_minus_1_without_running_train_needs_train_power():
    idx = _days(2)
    zero = pd.Series(0.0, index=idx)
    with pytest.raises(ValueError):
        power_n_minus_1(zero + 30.0, zero, zero, 25.0, 3)
    table, _ = power_n_minus_1(zero + 30.0, zero, zero, 25.0, 3, train_power=10.0)
    assert list(table.index) == [0]
