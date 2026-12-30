---
name: neqsim-production-loss-accounting
calculation_basis: "screening"
version: "1.0.0"
description: "Screening-level production loss accounting from daily operating history: well potential from rolling P90 on-stream-normalised rates, gas capacity per compression train from data, achievable rate, loss split (well potential, gas capacity, train availability, operational) and power N-1 check. USE WHEN: asked where oil was lost, what limits a gas-constrained host, how much train downtime cost, or whether generators carry N-1 trains."
last_verified: "2026-12-04"
requires:
  python_packages: [numpy, pandas]
  java_packages: []
  env: []
  network: []
---

# Production Loss Accounting

Use this skill to turn daily historian and allocation data into a defensible answer to "how much did we lose, and to what?". It builds an envelope of what the wells could deliver, a gas-handling capacity per compression train demonstrated by the data, an achievable oil rate, and a split of the gap between nameplate and actual into well-potential, gas-capacity, train-availability and operational losses. A power-system N-1 check then tests whether the generators can carry the required number of compression trains with one generator out.

The method was generalised from a gas-handling-limited floating production study. It is a screening tool: the capacities are *demonstrated* by the data, not design ratings, and every category is an attribution, not a measurement.

## When to Use

- An oil host is gas-handling limited and the shortfall against nameplate must be attributed to wells, compression trains or operations.
- A business case for an extra compression train, train reliability work or debottlenecking needs the lost volume per period.
- Modelled losses must be cross-checked against the registered deferment (production loss register).
- The question "can we run N trains with one generator out?" must be answered from measured loads, including the effect of a steam turbine / combined cycle.

## Inputs

All series are daily on one `DatetimeIndex`. Oil and gas in a consistent volume basis per day (for example Sm3/d) so that GOR is gas/oil; all powers in one unit (for example MW).

- `train_availability(motor_power, trains, rated_power, running_fraction=0.6)`: daily average motor power per machine (columns), a mapping train to its machine columns, rated motor power per machine.
- `gas_capacity_per_train(gas_rate, n_trains, quantile=0.9, min_days=10)`: daily handled gas and available train count.
- `well_potential(oil_rate, on_stream_hours, first_oil=None, on_line=None, window="30D", quantile=0.9, min_hours=6)`: daily oil rate and on-stream hours per well (columns), optional first-oil dates and on-line mask.
- `achievable_and_losses(actual_oil, well_potential_total, n_trains, gor, gas_capacity_train, nameplate, reference_trains, registered_deferment=None, period="MS")`: actual oil, the `total` well potential, train count, producing GOR (series or constant), capacity per train, oil nameplate, reference train count (for example installed trains, or N-1), optional registered deferment.
- `power_n_minus_1(generator_power, compression_power, n_trains, generator_rating, n_generators, steam_turbine_rating=0, steam_turbine_availability=0, train_power=None, quantile=0.9)`: total generator output, measured compression motor power, train count, **degraded** per-generator rating, installed generators, steam-turbine output and availability.

## Outputs

- `train_availability`: availability 0..1 per train and `n_trains` (fractional on partial days; NaN when any machine reading is missing).
- `gas_capacity_per_train`: `(per_train, table)`; the table shows days, gas quantile and per-train capacity per train count and which groups were used.
- `well_potential`: potential per well and `total`.
- `achievable_and_losses`: `(daily, summary)`. Daily columns `achievable_actual`, `achievable_ref`, `gas_limit_actual`, `gas_limit_ref`, the four loss categories (`LOSS_COLUMNS`), `excess_over_achievable` and `closure_residual`. The period summary sums volumes and, when a register is given, adds `registered_deferment` and `model_minus_registered` (train-availability plus operational loss minus registered).
- `power_n_minus_1`: `(table, basis)`; per train count `load_p50`, `load_upper`, N-1 capacity and margin with and without the steam turbine and `ok_*` flags; `basis` holds other load, power per train and capacities.

## Engineering Method

1. **Well potential.** Normalise each well-day to a full day, `q_norm = q * 24 / h_on`, and keep only days with `h_on >= 6 h`. The potential of a well is the rolling 30-day P90 of `q_norm`; a shut-in well keeps its last potential; potential is zero before first oil. Plant well potential is the sum over wells on line.
2. **Train availability.** For each machine `a = P_motor / (0.6 * P_rated)` clipped to 0..1; a train is only as available as its weakest machine (`min` over machines); `n_trains` is the sum over trains.
3. **Gas capacity per train.** Group days by rounded `n_trains`; the P90 of daily handled gas in each group is the demonstrated capacity for that train count; divide by the count and take the day-weighted mean over groups with enough days. Zero-train days are excluded.
4. **Achievable rate.** `A(t) = min(W(t), n_trains(t) * C_train / GOR(t), nameplate)` for the actual train count, and `A_ref` with the reference count.
5. **Loss categories** (per day, summed per period):
   - well-potential gap `= nameplate - min(W, nameplate)`
   - gas-capacity gap `= min(W, nameplate) - A_ref` (structural, with reference trains)
   - train-availability loss `= max(0, A_ref - max(actual, A_actual))`
   - operational/other `= max(0, A_actual - actual)`
   The categories plus `closure_residual` add up to `nameplate - actual`; the residual is non-zero only when actual beats the achievable rate or more trains ran than the reference.
6. **Power N-1.** `other_load = generator output - compression motor power`; per-train power from data (median of compression power / trains). `load(n) = other_load + n * P_train` against `(N_gen - 1) * rating_degraded`, and against that plus `P_steam_turbine * availability` for combined cycle.

## Python Usage Pattern

```python
from production_loss_accounting import (
    achievable_and_losses, gas_capacity_per_train, power_n_minus_1,
    train_availability, well_potential,
)

avail = train_availability(motor_kw, {"A": ["A1", "A2"], "B": ["B1", "B2"]}, rated_kw)
pot = well_potential(well_oil, well_hours, first_oil=first_oil_dates)
c_train, cap_table = gas_capacity_per_train(plant_gas, avail["n_trains"])
daily, monthly = achievable_and_losses(
    plant_oil, pot["total"], avail["n_trains"], gor=plant_gas / plant_oil,
    gas_capacity_train=c_train, nameplate=nameplate, reference_trains=2,
    registered_deferment=deferment,
)
power_table, basis = power_n_minus_1(gen_mw, comp_mw, avail["n_trains"],
                                     generator_rating=degraded_mw, n_generators=3)
```

A runnable synthetic example is in `examples/basic_production_loss_accounting.py`.

## Related NeqSim Functionality

This skill performs no thermodynamic calculation; it attributes measured losses. Follow-up work uses validated NeqSim models:

- `neqsim.process.equipment.compressor.Compressor` with its compressor chart and `neqsim.process.processmodel.ProcessSystem` to test whether the *demonstrated* gas capacity per train is a machine, cooler or scrubber limit, or an operating choice.
- `neqsim-capacity-and-utilization-analysis` (core skill: `CapacityConstraint`, `BottleneckTracker`) for model-based bottleneck ranking.
- `neqsim-capacity-increase-screening` (core skill) to rank the levers once the losses are attributed.
- `neqsim-gas-turbine-performance-screening` (this repo) for the degraded site rating used in the N-1 check.
- `neqsim-reliability-data-screening` (this repo) to turn train availability into failure and repair statistics.

## Validation Checklist

- [ ] Daily rates are allocated or metered daily totals, not snapshots; the historian read type is known (see Common Mistakes).
- [ ] The well-potential `total` is close to actual on good, unconstrained days.
- [ ] The capacity table has enough days per train count, and the per-train figure is similar across counts (otherwise the train is not the limit).
- [ ] `closure_residual` is zero, or explained by `excess_over_achievable` / extra trains.
- [ ] Period sums of train-availability plus operational loss are compared with the registered deferment and large differences explained.
- [ ] The generator rating used for N-1 is the degraded site rating, not the ISO nameplate.

## Common Mistakes

- **Daily averages of partial days.** A day with 6 h on stream averages to a quarter rate; without normalising by on-stream hours the P90 potential is biased low and a restart looks like a loss.
- **Not normalising by on-stream hours, or normalising very short days.** `rate * 24 / h` on a 1 h day amplifies meter noise; keep the 6 h minimum.
- **AVG vs INT historian reads.** An interpolated (INT/snapshot) value at midnight is not the daily mean; use time-weighted average (AVG) aggregates for power, rates and hours, or the daily allocation.
- **Nameplate vs measured capacity.** The gas capacity here is what the plant *demonstrated*; nameplate or design capacity overstates achievable and inflates operational loss. Conversely, P90 of a plant that was always throttled understates the true limit.
- **Counting a running machine at low load as available.** The 0.6 x rated threshold treats idling/recycle running as partially available; adjust `running_fraction` to the machine's real minimum load.
- **Using ISO generator rating in N-1.** Ambient temperature and degradation reduce gas-turbine output; use the degraded rating.
- **Double counting with the register.** Registered deferment often includes planned shutdowns and well issues; compare like with like.

## Limitations

- Screening-level attribution; no hydraulic or thermodynamic model of wells, separation or compression.
- Assumes a single binding gas constraint proportional to the number of trains; other limits (water handling, export, injection) need their own term.
- GOR is taken as the plant producing GOR; a change in well mix changes the gas limit and is not modelled separately.
- Rolling P90 lags step changes in well potential (stimulation, new perforations) by up to the window length.
- N-1 uses daily averages; peaks during starts and transients need a dynamic power study.

## References

- ISO 14224:2016, Petroleum, petrochemical and natural gas industries - Collection and exchange of reliability and maintenance data for equipment (availability and downtime definitions).
- ISO 20815:2018, Petroleum, petrochemical and natural gas industries - Production assurance and reliability management (production availability and loss categories).
- NORSOK Z-016, Regularity management and reliability technology (production regularity concepts).
