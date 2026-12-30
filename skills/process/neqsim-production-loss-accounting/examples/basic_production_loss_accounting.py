"""Synthetic example: production loss accounting for a two-train gas-limited plant.

All numbers are invented for illustration.
"""

import logging

import numpy as np
import pandas as pd
from production_loss_accounting import (
    achievable_and_losses,
    gas_capacity_per_train,
    power_n_minus_1,
    train_availability,
    well_potential,
)

logger = logging.getLogger(__name__)


def main() -> None:
    """Run the full loss-accounting chain on synthetic data and log a summary."""
    rng = np.random.default_rng(1)
    idx = pd.date_range("2025-01-01", periods=120, freq="D")

    # Two compression trains of two machines each; train B is down in March.
    rated = {"A1": 8.0, "A2": 8.0, "B1": 8.0, "B2": 8.0}
    motor = pd.DataFrame({m: 7.0 + rng.normal(0, 0.3, len(idx)) for m in rated}, idx)
    motor.loc["2025-03-01":"2025-03-31", ["B1", "B2"]] = 0.0
    avail = train_availability(motor, {"A": ["A1", "A2"], "B": ["B1", "B2"]}, rated)

    # Three wells, one with first oil in February; partial days on some wells.
    rates = pd.DataFrame(
        {
            "W1": 4000 + rng.normal(0, 150, len(idx)),
            "W2": 3500 + rng.normal(0, 150, len(idx)),
            "W3": np.where(idx >= "2025-02-10", 3000.0, 0.0),
        },
        index=idx,
    )
    hours = pd.DataFrame(24.0, index=idx, columns=rates.columns)
    hours.loc[idx < "2025-02-10", "W3"] = 0.0
    hours.loc["2025-01-20", "W1"] = 8.0
    rates.loc["2025-01-20", "W1"] = 4000 * 8 / 24
    pot = well_potential(rates, hours)

    gor = 120.0
    gas_cap_true = 450_000.0
    oil_gas_limited = avail["n_trains"] * gas_cap_true / gor
    actual = np.minimum(pot["total"], oil_gas_limited) * 0.97
    gas = actual * gor
    per_train, table = gas_capacity_per_train(gas, avail["n_trains"])

    _daily, summary = achievable_and_losses(
        actual_oil=actual,
        well_potential_total=pot["total"],
        n_trains=avail["n_trains"],
        gor=gor,
        gas_capacity_train=per_train,
        nameplate=11_000.0,
        reference_trains=2.0,
    )
    comp = motor.sum(axis=1)
    table_power, basis = power_n_minus_1(
        generator_power=comp + 18.0,
        compression_power=comp,
        n_trains=avail["n_trains"],
        generator_rating=20.0,
        n_generators=3,
        steam_turbine_rating=10.0,
        steam_turbine_availability=0.85,
    )

    logger.info("Gas capacity per train: %.0f (table:\n%s)", per_train, table)
    logger.info("Monthly loss summary:\n%s", summary.round(0))
    logger.info("Power N-1 basis: %s\n%s", basis, table_power.round(1))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main()
