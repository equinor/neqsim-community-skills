"""Production loss accounting and constraint attribution from operating history.

Screening-level method that turns daily historian data into a well-potential
envelope, a data-derived gas-handling capacity per compression train, an
achievable oil rate and a split of the shortfall into loss categories. A
power-system N-1 check tests whether the generators can carry the plant with
the required number of compression trains when one generator is out.

All inputs are daily ``pandas`` objects on a shared ``DatetimeIndex``. Units
only need to be consistent: oil and gas rates in the same volume basis per day
(for example Sm3/d) so that ``GOR = gas / oil`` is dimensionless, and all
power figures in the same unit (for example MW).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
import pandas as pd

LOSS_COLUMNS = (
    "well_potential_gap",
    "gas_capacity_gap",
    "train_availability_loss",
    "operational_loss",
)


def train_availability(
    motor_power: pd.DataFrame,
    trains: Mapping[str, Sequence[str]],
    rated_power: Mapping[str, float],
    running_fraction: float = 0.6,
) -> pd.DataFrame:
    """Daily availability of each compression train from motor power.

    A machine counts as fully available on a day when its average motor power
    reaches ``running_fraction`` of its rating. A train is only as available as
    its least-loaded machine, so the train availability is the minimum over its
    machines of ``power / (running_fraction * rated)`` clipped to 0..1.

    Args:
        motor_power: Daily average motor power, one column per machine.
        trains: Train name to the machine columns that make up the train.
        rated_power: Machine column to rated motor power (same unit).
        running_fraction: Fraction of rating that counts as running.

    Returns:
        DataFrame with one availability column per train and ``n_trains``, the
        sum over trains (fractional on partial days). With no trains the
        frame has only ``n_trains`` set to zero. A day with missing machine
        data gives NaN for that train and for ``n_trains``.
    """
    if not 0.0 < running_fraction <= 1.0:
        raise ValueError("running_fraction must be in (0, 1]")
    out = pd.DataFrame(index=motor_power.index)
    for train, machines in trains.items():
        if not machines:
            raise ValueError(f"train {train!r} has no machines")
        ratios = []
        for machine in machines:
            if machine not in motor_power.columns:
                raise KeyError(f"machine {machine!r} not in motor_power")
            rated = float(rated_power[machine])
            if rated <= 0.0:
                raise ValueError(f"rated power of {machine!r} must be positive")
            ratios.append(motor_power[machine] / (running_fraction * rated))
        stacked = pd.concat(ratios, axis=1)
        out[train] = stacked.min(axis=1, skipna=False).clip(0.0, 1.0)
    if trains:
        out["n_trains"] = out[list(trains)].sum(axis=1, min_count=len(trains))
        out.loc[out[list(trains)].isna().any(axis=1), "n_trains"] = np.nan
    else:
        out["n_trains"] = 0.0
    return out


def gas_capacity_per_train(
    gas_rate: pd.Series,
    n_trains: pd.Series,
    quantile: float = 0.9,
    min_days: int = 10,
) -> tuple[float, pd.DataFrame]:
    """Gas-handling capacity per compression train from produced gas.

    Days are grouped by the rounded number of available trains; within each
    group the ``quantile`` (default P90) of daily produced gas is the
    demonstrated capacity for that train count. Groups with zero trains or
    fewer than ``min_days`` days are reported but not used for the estimate.

    Args:
        gas_rate: Daily produced (handled) gas rate.
        n_trains: Daily number of available trains, from
            :func:`train_availability`.
        quantile: Quantile of daily gas taken as the capacity, 0..1.
        min_days: Minimum days in a group for it to count.

    Returns:
        ``(per_train, table)``: the day-weighted mean of the per-train
        capacities of the qualifying groups (NaN if none qualify), and a table
        indexed by train count with ``days``, ``gas_quantile``, ``per_train``
        and ``used``.
    """
    if not 0.0 < quantile <= 1.0:
        raise ValueError("quantile must be in (0, 1]")
    frame = pd.DataFrame({"gas": gas_rate, "n": n_trains}).dropna()
    frame["n"] = frame["n"].round().astype(int)
    rows = []
    for n, group in frame.groupby("n"):
        q = float(group["gas"].quantile(quantile))
        per_train = q / n if n > 0 else np.nan
        rows.append(
            {
                "n_trains": n,
                "days": len(group),
                "gas_quantile": q,
                "per_train": per_train,
                "used": bool(n > 0 and len(group) >= min_days),
            }
        )
    table = pd.DataFrame(
        rows, columns=["n_trains", "days", "gas_quantile", "per_train", "used"]
    ).set_index("n_trains")
    used = table[table["used"]]
    if used.empty:
        return float("nan"), table
    per_train = float(np.average(used["per_train"], weights=used["days"]))
    return per_train, table


def well_potential(
    oil_rate: pd.DataFrame,
    on_stream_hours: pd.DataFrame,
    first_oil: Mapping[str, object] | None = None,
    on_line: pd.DataFrame | None = None,
    window: str = "30D",
    quantile: float = 0.9,
    min_hours: float = 6.0,
) -> pd.DataFrame:
    """Daily well potential from on-stream-normalised well rates.

    Each day's well rate is scaled to a full day, ``rate * 24 / hours``, and
    only days with at least ``min_hours`` on stream are used, so partial days
    neither depress nor inflate the potential. The potential of a well is the
    rolling ``quantile`` (default P90) over ``window`` of the normalised rate.
    A well that has no valid day in the window keeps its last potential (it is
    shut in, not depleted). Potential is zero before the well's first oil.

    Args:
        oil_rate: Daily oil rate, one column per well (daily volume).
        on_stream_hours: On-stream hours per day, same shape as ``oil_rate``.
        first_oil: Optional well to first-oil date. Missing wells use the first
            day with a valid, positive normalised rate.
        on_line: Optional boolean frame; a well only counts in ``total`` on
            days it is on line. Default: every well after first oil.
        window: Rolling time window (pandas offset string).
        quantile: Rolling quantile, 0..1.
        min_hours: Minimum on-stream hours for a day to count.

    Returns:
        DataFrame with one potential column per well and ``total``.
    """
    if not oil_rate.columns.equals(on_stream_hours.columns):
        raise ValueError("oil_rate and on_stream_hours must have the same columns")
    if not 0.0 < min_hours <= 24.0:
        raise ValueError("min_hours must be in (0, 24]")
    hours = on_stream_hours.reindex(oil_rate.index)
    normalised = (oil_rate * 24.0 / hours).where(hours >= min_hours)
    normalised = normalised.where(normalised >= 0.0)
    potential = normalised.rolling(window, min_periods=1).quantile(quantile).ffill()
    first_oil = dict(first_oil or {})
    for well in oil_rate.columns:
        start = first_oil.get(well)
        if start is None:
            valid = normalised[well][normalised[well] > 0.0]
            start = valid.index[0] if not valid.empty else None
        if start is None:
            potential[well] = 0.0
            continue
        potential.loc[potential.index < pd.Timestamp(start), well] = 0.0
    potential = potential.fillna(0.0)
    if on_line is not None:
        mask = on_line.reindex(index=potential.index, columns=potential.columns)
        counted = potential.where(mask.eq(True), 0.0)
    else:
        counted = potential
    potential["total"] = counted.sum(axis=1)
    return potential


def achievable_and_losses(
    actual_oil: pd.Series,
    well_potential_total: pd.Series,
    n_trains: pd.Series,
    gor: pd.Series | float,
    gas_capacity_train: float,
    nameplate: float,
    reference_trains: float,
    registered_deferment: pd.Series | None = None,
    period: str | None = "MS",
) -> tuple[pd.DataFrame, pd.DataFrame | None]:
    """Achievable oil rate and loss attribution against nameplate.

    ``achievable(t) = min(well potential, n_trains * gas_capacity_train / GOR,
    nameplate)``, evaluated with the actual and with a reference train count
    (for example N-1). The gap from nameplate to actual is split into:

    * ``well_potential_gap = nameplate - min(wells, nameplate)``
    * ``gas_capacity_gap = min(wells, nameplate) - achievable_ref``
    * ``train_availability_loss = max(0, achievable_ref - max(actual,
      achievable_actual))``
    * ``operational_loss = max(0, achievable_actual - actual)``

    ``closure_residual`` is what the categories do not explain; it is non-zero
    when actual exceeds the achievable rate (``excess_over_achievable``) or when
    more trains ran than the reference. A large excess means the capacity
    estimate is too low, not that the plant beat physics.

    Args:
        actual_oil: Daily actual oil rate.
        well_potential_total: Daily well potential, ``total`` from
            :func:`well_potential`.
        n_trains: Daily number of available trains.
        gor: Producing gas-oil ratio (gas/oil, consistent units), series or
            constant. Non-positive or missing GOR removes the gas constraint.
        gas_capacity_train: Gas-handling capacity per train (gas rate/day).
        nameplate: Oil nameplate (daily volume).
        reference_trains: Train count of the reference case, for example
            ``total_trains - 1`` for N-1.
        registered_deferment: Optional daily registered deferment (oil) for the
            cross-check.
        period: Pandas offset alias for the period summary (default month
            start); ``None`` skips it.

    Returns:
        ``(daily, summary)``; ``summary`` sums daily volumes per period and adds
        ``registered_deferment`` and ``model_minus_registered`` when given.
    """
    if nameplate <= 0.0:
        raise ValueError("nameplate must be positive")
    if not gas_capacity_train >= 0.0:
        raise ValueError("gas_capacity_train must be a non-negative number")
    index = actual_oil.index
    gor_s = pd.Series(gor, index=index, dtype=float) if np.isscalar(gor) else gor
    gor_s = gor_s.reindex(index).astype(float)
    wells = well_potential_total.reindex(index).astype(float)
    trains = n_trains.reindex(index).astype(float).clip(lower=0.0)
    valid_gor = gor_s > 0.0

    def _gas_limit(n: pd.Series) -> pd.Series:
        limit = n * gas_capacity_train / gor_s.where(valid_gor)
        return limit.where(valid_gor, np.inf)

    capped_wells = wells.clip(upper=nameplate)
    ref = pd.Series(float(reference_trains), index=index)
    daily = pd.DataFrame(index=index)
    daily["actual"] = actual_oil.astype(float)
    daily["well_potential"] = wells
    daily["n_trains"] = trains
    daily["gas_limit_actual"] = _gas_limit(trains)
    daily["gas_limit_ref"] = _gas_limit(ref)
    daily["achievable_actual"] = np.minimum(capped_wells, daily["gas_limit_actual"])
    daily["achievable_ref"] = np.minimum(capped_wells, daily["gas_limit_ref"])
    daily["well_potential_gap"] = nameplate - capped_wells
    daily["gas_capacity_gap"] = capped_wells - daily["achievable_ref"]
    best = np.maximum(daily["actual"], daily["achievable_actual"])
    daily["train_availability_loss"] = (daily["achievable_ref"] - best).clip(lower=0.0)
    daily["operational_loss"] = (daily["achievable_actual"] - daily["actual"]).clip(
        lower=0.0
    )
    daily["excess_over_achievable"] = (
        daily["actual"] - daily["achievable_actual"]
    ).clip(lower=0.0)
    daily["closure_residual"] = (
        nameplate - daily["actual"] - daily[list(LOSS_COLUMNS)].sum(axis=1)
    )
    if registered_deferment is not None:
        daily["registered_deferment"] = registered_deferment.reindex(index)
    if period is None:
        return daily, None
    sum_cols = ["actual", "achievable_actual", "achievable_ref", *LOSS_COLUMNS]
    sum_cols += ["excess_over_achievable", "closure_residual"]
    summary = daily[sum_cols].resample(period).sum(min_count=1)
    summary["days"] = daily["actual"].resample(period).count()
    if registered_deferment is not None:
        summary["registered_deferment"] = (
            daily["registered_deferment"].resample(period).sum(min_count=1)
        )
        modelled = summary["train_availability_loss"] + summary["operational_loss"]
        summary["model_minus_registered"] = modelled - summary["registered_deferment"]
    return daily, summary


def power_n_minus_1(
    generator_power: pd.Series,
    compression_power: pd.Series,
    n_trains: pd.Series,
    generator_rating: float,
    n_generators: int,
    steam_turbine_rating: float = 0.0,
    steam_turbine_availability: pd.Series | float = 0.0,
    train_power: float | None = None,
    quantile: float = 0.9,
) -> tuple[pd.DataFrame, dict[str, float]]:
    """Power-system N-1 check for running ``n`` compression trains.

    ``other_load = generator_power - compression_power`` is the non-compression
    load measured in the data. The per-train power is the median of
    ``compression_power / n_trains`` on days with at least one train, unless
    given. ``load(n) = other_load + n * train_power`` is compared with the N-1
    capacity ``(n_generators - 1) * generator_rating`` (use the degraded,
    site-rated figure), with and without the steam turbine (combined cycle)
    weighted by its availability.

    Args:
        generator_power: Daily total generator output.
        compression_power: Daily measured compression motor power (sum).
        n_trains: Daily number of available trains.
        generator_rating: Degraded rating per gas-turbine generator.
        n_generators: Installed gas-turbine generators.
        steam_turbine_rating: Steam-turbine output when available.
        steam_turbine_availability: Fraction 0..1, series or constant.
        train_power: Power per train; estimated from data when ``None``.
        quantile: Upper quantile of other load used as the design load.

    Returns:
        ``(table, basis)``: table indexed by train count with ``load_p50``,
        ``load_upper``, capacities and margins with and without the steam
        turbine; ``basis`` holds the derived scalars.
    """
    if n_generators < 1:
        raise ValueError("n_generators must be at least 1")
    if generator_rating <= 0.0:
        raise ValueError("generator_rating must be positive")
    frame = pd.DataFrame(
        {"gen": generator_power, "comp": compression_power, "n": n_trains}
    ).dropna()
    if frame.empty:
        raise ValueError("no overlapping generator, compression and train data")
    other = frame["gen"] - frame["comp"]
    if train_power is None:
        running = frame[frame["n"] >= 1.0]
        if running.empty:
            raise ValueError("no day with a running train; pass train_power")
        train_power = float((running["comp"] / running["n"]).median())
    if np.isscalar(steam_turbine_availability):
        st_avail = float(steam_turbine_availability)
    else:
        st_avail = float(steam_turbine_availability.mean())
    st_avail = min(max(st_avail, 0.0), 1.0)
    other_p50 = float(other.median())
    other_upper = float(other.quantile(quantile))
    cap_gt = (n_generators - 1) * generator_rating
    cap_cc = cap_gt + steam_turbine_rating * st_avail
    max_n = int(np.ceil(frame["n"].max())) if frame["n"].max() > 0 else 0
    rows = []
    for n in range(max_n + 1):
        load_p50 = other_p50 + n * train_power
        load_upper = other_upper + n * train_power
        rows.append(
            {
                "n_trains": n,
                "load_p50": load_p50,
                "load_upper": load_upper,
                "capacity_n_minus_1": cap_gt,
                "margin_n_minus_1": cap_gt - load_upper,
                "capacity_n_minus_1_with_st": cap_cc,
                "margin_n_minus_1_with_st": cap_cc - load_upper,
                "ok_n_minus_1": cap_gt >= load_upper,
                "ok_n_minus_1_with_st": cap_cc >= load_upper,
            }
        )
    table = pd.DataFrame(rows).set_index("n_trains")
    basis = {
        "other_load_p50": other_p50,
        "other_load_upper": other_upper,
        "train_power": float(train_power),
        "steam_turbine_availability": st_avail,
        "capacity_n_minus_1": cap_gt,
        "capacity_n_minus_1_with_st": cap_cc,
        "days": float(len(frame)),
    }
    return table, basis
