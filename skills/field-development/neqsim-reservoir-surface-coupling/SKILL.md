---
name: neqsim-reservoir-surface-coupling
calculation_basis: "screening"
version: "0.2.0"
description: "Couples a reservoir-simulator agent (OPM Flow/Eclipse) and a NeqSim surface model in a fixed-point loop: surface THP/lift/rate constraints per year, reservoir profile under them, repeat until they agree; downstream NeqSim calculations read only the converged profile. USE WHEN: a tie-back or field-development study combines reservoir simulation with surface hydraulics, or two agents would otherwise hand off one-way with an assumed BHP floor."
last_verified: "2026-12-10"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
---

# Reservoir-Simulator <-> Surface-Network Coupling

A field-development answer is only consistent when the reservoir and the surface solve the same problem. A one-way
hand-off (reservoir profile with an assumed bottomhole-pressure floor -> surface model) hides the disagreement: the
surface model may find it cannot lift the wells at that floor, while the reservoir still reports production. This skill
makes the two agents talk: each iteration the surface side answers the reservoir's last profile with the constraints it
can actually honour, and the reservoir re-runs under exactly those constraints.

```
iter_0/reservoir_profile.json      reservoir free run (assumed floor)            reservoir agent
iter_k/surface_constraints.json    THP, lift gas, rate target per well and year   NeqSim network optimiser
iter_k+1/reservoir_profile.json    simulated under iter_k constraints + VFP       reservoir agent
coupling_ledger.json               cum oil, max rate change, status, hashes       this skill
converged/reservoir_profile.json   the only profile downstream calculations use   this skill
```

## When to Use

- A tie-back or host study uses both a reservoir simulator and NeqSim wells, flowlines or a network.
- Production ends on pressure (aquifer or depletion drive), so the surface back-pressure sets recovery.
- Several agents (reservoir, network, host process, economics) must use one consistent profile.
- Lift gas, tie-in routing or arrival pressure are being optimised and their effect on recovery must be fed back.

## Inputs

- A NeqSim VFP table for the wells (`neqsim.process.util.optimizer.EclipseVFPExporter`, BHP computed with
  `PipeBeggsAndBrills`) built on the same fluid the reservoir deck uses.
- A reservoir model that accepts per-year well controls (ORAT target, THP limit, VFP table, ALQ) - OPM Flow `WCONPROD`/`WELTARG`.
- A surface optimiser that, for a given reservoir profile (rates, water cut, GOR, pressure, PI per year), returns the
  THP, lift and achievable rate per well and year (network split, lift allocation, choke, host gas limits).

## Outputs

- `surface_constraints.json` (schema `surface_constraints.v1`): `years`, `vfp_file`, per-well `thp_bara`, `alq_Sm3d`,
  `orat_target_Sm3d`, optional `min_bhp_bara`, `active_constraint`, `option`.
- `reservoir_profile.json` (schema `reservoir_profile.v1`): `years`, `oil_rate_Sm3_d`, `water_cut` (fraction),
  `avg_pressure_bara`, `run_id`, plus gas/water rates, GOR, BHP/THP, control mode, QC.
- `coupling_ledger.json`: per iteration cumulative oil (MSm3), max yearly rate change (Sm3/d), constraint hash, status.
- `converged/`: the profile and the constraints it was simulated under.

## Engineering Method

1. **Same fluid, same VFP.** Build the black-oil tables and the VFP table from one NeqSim fluid; the reservoir deck and
   the surface model must not use different fluids.
2. **Iteration 0.** Reservoir free run with an engineering BHP floor; `CouplingLoop.add_profile(0, ...)`.
3. **Surface answer.** The NeqSim optimiser takes profile k and returns constraints k (`add_constraints(k, ...)`). Inside
   NeqSim, represent the reservoir state of run k with `ReservoirStateProxy` (pressure, water cut, GOR, PI versus
   cumulative) bound to each well by `ReservoirStateWellBinding`, and solve wells plus network with
   `FieldWellNetworkCoupler`; when the proxy reports `isOutsideValidity()` or the surface strategy changes, that is the
   signal for the next reservoir run (this loop). If a
   year's rate is not deliverable, it gives the THP/lift of the maximum deliverable rate - not the reservoir's rate.
4. **Reservoir answer.** The reservoir re-runs under constraints k with the VFP table (THP-controlled wells) and
   returns profile k+1 (`add_profile(k+1, ...)`).
5. **Convergence.** `check(k+1)`: stop when max |Δq| < 50 Sm3/d over the core years (those carrying 95 % of the
   cumulative oil) and |Δcum| < 1 % (defaults), else repeat. The low-rate tail, where a well shuts in or re-opens on
   about 1 bar of THP, is judged by the cumulative test only - it does not settle on a rate tolerance. Use
   `relax_constraints(prev, new, 0.5)` if THP or lift oscillate between iterations. Typical: 2-3 iterations.
6. **Publish and consume.** `publish(k)`; every downstream calculation (host utilisation, flow assurance, emissions,
   economics) calls `load_profile(root)`, which has no fallback to a memo, hand-typed or rescaled profile.
7. **Cases.** Run the low/high reservoir cases under the converged constraints of the base case (or iterate them too)
   and publish them as `reservoir_profile_low.json` / `_high.json`.

### Coupled well/template placement candidates

For a placement study, run the same loop independently for each finalist under a candidate-specific root, for example
`candidates/<candidate_id>/coupling/`. Keep a study manifest beside each root that binds the candidate ID to the
evidence-basis ID/hash, source hashes, well trajectory/heel/toe, template or slot, route, fluid, reservoir model,
schedule, network model and host-capacity basis, with the origin of each input
(measured, supplied, interpreted, assumed or unavailable). Track execution,
numerical QC, evidence origin and human approval independently; completion of a
run or QC does not imply engineering approval. The `CouplingLoop` folder isolates the iteration outputs; this
manifest is the caller's provenance record and does not change the `surface_constraints.v1` or `reservoir_profile.v1`
schemas.

First reproduce the frozen baseline using its original inputs and compare the reproduced run with its retained
simulator outputs and QC. Do not rank candidates until the baseline reproduction is accepted. For each candidate,
run the NeqSim network against its placement-dependent route and host constraints, feed those constraints to the
reservoir simulator, and repeat until the ordinary convergence checks pass. Only actual simulator outputs with a
run ID, input/constraint hashes, QC and converged ledger status are eligible for ranking. Keep stalled, failed and
corrected attempts in the candidate record; failed or unconverged runs are excluded rather than treated as zero,
discarded silently, or replaced by an assumed profile.

Compare candidate results only on the common basis, schedule and constraint definitions. Iterate hydraulic and host
process-capacity calculations for finalists before describing a best candidate as optimal. Use already supplied
low/base/high cases and vary placement-ranking weights when in scope; a formal reservoir uncertainty study requires
separate user scope. Missing CRS, datum or survey data does not block local-frame screening, but it does block a
fabricated precise site or clearance and must remain `NEEDS_REVIEW`.

## Python Usage Pattern

```python
from reservoir_surface_coupling import CouplingLoop, load_profile, relax_constraints

loop = CouplingLoop("step2_analysis/coupling", rate_tol_Sm3d=50.0, cum_tol=0.01)
loop.add_profile(0, free_run_profile)              # from the reservoir agent
loop.check(0)
loop.add_constraints(0, network_answer_to(free_run_profile))   # NeqSim optimiser
loop.add_profile(1, reservoir_run_under(loop.root / "iter_0/surface_constraints.json"))
entry = loop.check(1)                              # {'status': 'continue' | 'converged', ...}
# ... repeat until converged, then
loop.publish(entry["k"])
profile = load_profile("step2_analysis/coupling")   # the only input for downstream NeqSim calculations
```

## Validation Checklist

- [ ] Reservoir deck and VFP built from the same fluid version (record both versions in the profile).
- [ ] VFP-controlled reservoir run reproduces the BHP of the surface model at the same rate/THP/lift (within ~3 bar).
- [ ] Ledger shows convergence (or the non-converged status is reported).
- [ ] Every downstream script reads `load_profile`; no memo or rescaled profile in any valued case.
- [ ] Iteration-0 vs converged difference is reported: it is the value of coupling.

## Common Mistakes

- Valuing the surface effect by rescaling the reservoir profile to a cumulative instead of re-simulating.
- Giving the reservoir a rate the surface cannot deliver (the loop then never closes).
- Using different fluids in the deck and the VFP table (GOR and density mismatch shows up as BHP error).
- Treating a fixed BHP floor as reservoir physics; it is a surface constraint and must come from the surface model.

## Limitations

- Annual-average coupling; within-year dynamics (slugging, start-up) are not captured.
- The convergence check compares field oil rate; for multi-well fields also inspect per-well controls.
- Host constraints that depend on other fields (shared gas compression) must be included in the surface optimiser.

## Related NeqSim Functionality

- `neqsim.process.equipment.pipeline.PipeBeggsAndBrills` - tubing and flowline hydraulics for VFP and network.
- `neqsim.process.util.optimizer.EclipseVFPExporter` - VFPPROD tables for the reservoir deck.
- `neqsim.blackoil.BlackOilConverter`, `neqsim.blackoil.io.EclipseEOSExporter` - PVTO/PVDG/PVTW from the same EOS fluid.
- `neqsim.thermo.util.readwrite.EclipseFluidReadWrite` - E300 fluid shared with the reservoir side.
- `neqsim.process.fielddevelopment.hybrid.ReservoirStateProxy` and `ReservoirStateWellBinding` - reservoir state from one
  simulator run applied to NeqSim wells (inner layer of the loop; `isOutsideValidity()` triggers the next run).
- `neqsim.process.equipment.network.FieldWellNetworkCoupler` - well deliverability coupled to the canonical field network.
- This skill is the outer loop: it orchestrates and records the re-runs; the calculations run in NeqSim and the reservoir simulator.

## References

- OPM Flow manual: `WCONPROD`, `WELTARG`, `VFPPROD` keywords (opm-project.org).
- Hepguler, G., Barua, S., Bard, W. (1997). Integration of a field surface and production network with a reservoir
  simulator. SPE Computer Applications 9(3), 88-92.
- Ghorayeb, K., Holmes, J., Torrens, R., Grewal, B. (2003). A general purpose controller for coupling multiple reservoir
  simulations and surface facility networks. SPE 79702.

## Annual OPM replay

Use `reservoir_surface_coupling.summary.read_summary(path, run_id)` for metric
field exports. Pass a pathlib Path. Supply one observation per year in this order.

```csv
year,FOPR_Sm3_d,FWPR_Sm3_d,FGPR_Sm3_d,FPR_bara
2030,7500,2500,900000,210
2031,6100,3900,810000,186
```

Record sampling convention, standard conditions, deck digest and simulator version.
For annual averages, integrate rates over time before computing water cut.
No liquid gives an undefined cut. Preserve the gas rate independently of oil.
Use `replay_summary(path, run_id, solve_year)` with an explicit project adapter.
It receives year, oil_rate_Sm3_d, water_rate_Sm3_d, gas_rate_Sm3_d,
water_cut and avg_pressure_bara. Allocate rates to active wells using measured
splits or a documented inflow model. Never use FPR as wellhead pressure.
Run tubing, choke, gathering lines and host with a consistent fluid and datum.
Return converged, arrival_bara, arrival_C, hydrate_margin_C and wax_margin_C.
Use the minimum local fluid temperature minus the local onset along the route
for each margin. Raise ValueError with the constraint and location on infeasibility.
Keep failed years in the ledger. A successful replay alone cannot establish
two-way convergence. Use the fixed-point loop above before releasing a forecast.

## Three-well tieback and two-stage separation

Run `examples/tieback.py` with a prepared NeqSim Python environment and this
package on the import path. The optional live route uses JPype and a NeqSim
build with RecombinationFluidFactory, TwoFluidPipe cell-face geometry and
coldest-section cooldown. The CSV importer itself has no JVM dependency.

The example recombines stock-tank oil, gas and water for three producing
wells. Supply a dedicated factory with the full component union, including
water. The workflow sets OIL, WCT and GOR on that factory. Supply the common
wellhead pressure and temperature, each stock-tank oil rate in Sm³/day,
surface GOR in Sm³/Sm³, and cut as a fraction of surface liquids. Use the
NeqSim-Colab oil-well performance and SURF notebooks as starting points
for a calibrated well model when a specified wellhead is inadequate.

The model mixes feeds, solves a two-fluid line and riser, throttles to HP
and LP separation, recompresses LP gas to HP pressure and pumps HP water.
LP water is reported separately. Section pressures are cell values.
Arrival pressure comes from the outlet. The two can differ on a steep riser.
Inspect the mass residual and every failed case before ranking alternatives.
The sweep replaces each well's cut with a common scenario value. Use None
to keep individual cuts. The rate factor scales oil at constant GOR and cut.

Use only as screening. Label synthetic inputs assumed and store measured,
tuned, fitted and independently checked inputs separately with source and
revision. Record the fluid basis, engine revision and complete case JSON.
The sample uses assumed constant wax and hydrate onsets and an analytical
coldest-section cooldown in hours. It cannot establish transient restart
limits. A missing vendor NPSHr requires review. A high discharge flag calls
for staged compression and intercooling review. Neither calculation certifies
equipment suitability. A converged hydraulic case can still violate limits.
