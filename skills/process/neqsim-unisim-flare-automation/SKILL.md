---
name: neqsim-unisim-flare-automation
calculation_basis: "hybrid"
version: "1.4.0"
description: "Runs Honeywell UniSim Flare (Flarenet) .usf networks through the 32-bit COM server: lists and loads saved scenarios, sets PSV relieving pressures and rates, solves stepwise, exports per-pipe Mach, pressure and sound power and PSV back pressure, builds NeqSim PsvFlareRateLimit inputs and checks Mach per pipe class, tip Mach, rho-v2, back pressure and AIV together per trial. USE WHEN: a user has a UniSim Flare model and needs PSV maximum rates, header Mach or back pressure."
last_verified: "2026-12-01"
requires:
  python_packages: []
  java_packages: []
  env: ["Windows", "UniSim Flare R510 (UniSimFlare.Application COM server)"]
  network: []
---

# UniSim Flare (Flarenet) Automation

Use this skill to run a Honeywell UniSim Flare network (`.usf`) from an agent without the user
clicking through the GUI, and to pass the hydraulic results to NeqSim. It is not the UniSim Design
reader: `.usf` flare networks need the `UniSimFlare.Application` COM server, not
`UnisimDesign.Application`.

## When to Use

- A user has a `.usf` flare model and asks for the maximum PSV rate within AIV, Mach and back
  pressure limits, the back pressure at a PSV or the Mach number in a header.
- A saved scenario other than the active one must be run, or relieving pressures and rates must be
  changed before solving.
- Flare results feed `neqsim.process.safety.overpressure.PsvFlareRateLimit` or a report.

Search the user's drives for `*.usf` as well as `*.usc` before concluding there is no model.

## Inputs

- `.usf` project path. It is copied into a work folder first; the original is never changed.
- Scenario name (one of `list_scenarios(usf)`).
- Rate factors on the base PSV rate, in solve order (start at the file rate and step down by
  10-20 %).
- Optional: relieving pressure for all scaled PSVs or per PSV (bara), base rate per PSV (kg/h),
  mass-flow overrides by source name, the list of PSVs to scale.

## Outputs

Written by `FlareRunner.run` to the output folder:

- `network_edges.csv`: unit-to-pipe connections, used for routes to the flare tip.
- `pipes_f<factor>.csv`: per pipe with flow; mass flow, length, nominal size, wall, maximum Mach,
  static and total pressure, sound power level, rho-v2, velocity, temperature. A pipe that flows
  against its drawn direction (looped header) is included with `Reversed = True`, positive mass
  flow, Mach and velocity, and inlet and outlet values given in the flow direction.
- `sources_f<factor>.csv`: per active source; mass flow, relieving pressure, temperature, MW, k, Z,
  source sound power level, inlet-line loss, total and static back pressure and the allowable back
  pressure.
- `run_log.csv`: factor, converged flag, solve time.
- `dialogs.txt`: every UniSim Flare dialog the guard answered or left for the user (skill
  `neqsim-desktop-dialog-guard`, installed with `pip install -e skills/devtools/neqsim-desktop-dialog-guard`).
  Without that package the run still works but warns that dialogs are not answered; a dialog then
  blocks the COM call until the time limit.

`rate_limit_inputs(run_dir)` reduces these to the arrays for `PsvFlareRateLimit`, and
`to_neqsim(inputs)` builds the Java object when NeqSim is installed.

## Engineering Method

UniSim Flare solves the network; NeqSim evaluates the limits. The COM behaviour this skill works
around (found on UniSim Flare R510):

| Behaviour | Workaround in the generated script |
| --- | --- |
| COM class registered for 32-bit clients only (`REGDB_E_CLASSNOTREG` from 64-bit) | run with `%WINDIR%\SysWOW64\WindowsPowerShell\v1.0\powershell.exe` |
| `OpenModel` needs a by-reference string | `$app.OpenModel([ref]$path)` |
| Only the active scenario is in `Scenarios`; others are `.scn` files inside the `.usf` zip | deserialise with `BinaryFormatter`, then `Scenarios[0].Copy([ref]$scn)` |
| `Item(i)` on a collection returns the same unit for every index; the pipe collection cannot be enumerated | read pipe results from the scenario `SegRes` collection, geometry from `SegRes.GetOwner()`, routes from the `ConObject` connections of valves, tees, connectors, separators and the tip |
| `PropertyByName` on a collection item fails for several properties | read `SourceData` fields (`PresTotalCalc`, `PresCalc`, `PresAllow`, `TotalPresDrop`, `SoundPowerLevel`) on enumerated relief and control valves |
| A source with a near-zero rate (13 kg/h) or a cold start at a low rate does not converge | override the rate, start at the file rate and step down |
| A rate step of 0.2 from a converged point fails, and every later factor then fails too (steps of 0.1 converged down to 0.5 of the file rate) | the runner re-solves the last converged factor and approaches a failed target in halving steps (`max_substeps`) |
| A solve that returns in 3-4 s has not converged | check `Done` for every factor (`run_log.csv`) |

Flare's source sound power level is the same equation as TR1951 equation (a) in NeqSim
(`AcousticInducedVibrationScreening.pwlTr1951`); in a platform study the two agreed to 0.01 dB.
Use that as a check that the PSV data were read correctly.

## Python Usage Pattern

```python
from unisim_flare_automation import FlareRunner, FlareRunRequest, extract_scenarios, rate_limit_inputs, to_neqsim

files = extract_scenarios(r"C:\models\flare.usf", r"C:\task\step2_analysis\flare")
request = FlareRunRequest(
    project=str(files["__project__"]),
    output_dir=r"C:\task\step2_analysis\flare\run",
    scenario_file=str(files["PSV group relief"]),
    factors=[1.0, 0.8, 0.6, 0.5],
    relieving_pressure_all_bara=32.28,
)
log = FlareRunner().run(request)
inputs = rate_limit_inputs(r"C:\task\step2_analysis\flare\run")
study = to_neqsim(inputs)
result = study.evaluate(False, 0.15, 1.6)  # no +5 dB PSV credit
```

## All criteria simultaneously

The maximum rate is the highest trial at which every criterion passes together. The governing
criterion is only the first one to fail; it does not replace the check of the others at the
accepted rate. `evaluate_run` checks each converged trial against all of them:

- back pressure at every PSV outlet, as total pressure (default) or built-up pressure. Built-up is
  total minus superimposed. Pass `superimposed_bara` from a solve with the other sources flowing
  alone. Without it the trials are fitted and extrapolated to zero PSV flow, never below
  atmospheric pressure: an extrapolation over a long range can fall below atmospheric and would
  make the built-up pressure larger than the total gauge pressure. For balanced-bellows and
  pilot valves the limit applies to the total back pressure; read the valve type from the source
  description (`DescribeCalculations` gives `Valve Type = Balanced`) or the data sheet.
- Mach per pipe class from `classify_pipes`. A tail pipe runs from the PSV to the first tee. A
  sub-header carries only the group's flow. A main header also carries other sources.
- Mach in the header from the knock-out drum to the flare tip. A project basis often allows a
  higher Mach number there than in the main headers upstream of the drum. Set
  `AcceptanceLimits.mach_drum_to_tip` to give these pipes their own class (`drum-to-tip header`)
  and limit. Ask which limit applies; do not assume the main-header limit. Left at `None`, the
  pipes stay in their sub-header or main-header class.
- Mach in the tail pipes of the other sources (`control-valve tail pipe`), against the tail-pipe
  limit. It is reported per trial (`mach_control-valve tail pipe`, `other_tail_pass`) but is not
  part of `utilisation`: the back pressure rises with the PSV rate, so this Mach number falls and
  cannot limit the maximum PSV rate. It can fail at low PSV rates; report that separately.
- Mach at the flare-tip exit plane at atmospheric pressure (`tip_exit_mach`). The Mach number at the
  tip inlet pipe is not the tip Mach.
- rho v2 in every flowing pipe, including pipes that carry only other sources.
- AIV from NeqSim through a callable.

The model itself says how its author classed the pipes. Each pipe has `IsTailPipe`, and the scenario
carries `HeadMach`, `TailMach`, `HeadRv2` and `TailRv2`. Read them before asking which class or
limit applies to a line. A Mach criterion for a tail pipe applies downstream of the enlargement
after the valve: a pipe of valve-outlet size a few centimetres long, before the reducer, is not
the tail pipe.

To get the superimposed back pressure from the flare solver, step the PSV rate down in small
steps (0.05 of the file rate at a time, smaller below 0.1) to below 1 % of the rate, with the other
sources flowing, and then set `SourceData.Ignored = 1` on the PSVs. A larger jump returns
`Done = True` in a few seconds with pressures that are negative or stale, so check that the PSV
outlet pressure is physical after every solve. Solves take minutes where another tail pipe is
choked. The back pressure does not fall in a straight line towards zero flow: in one study it was
3.67 bara at 35 % of the rate, 1.59 at 10 %, 1.20 at 1 % and 1.19 bara with the PSVs off.

`select_trials` returns the initial, final accepted and first failed trials. It also reports
whether they bracket the limit within 1 % of the rate.

A commonly requested study basis is `AcceptanceLimits.common_study_basis()`:

| Criterion | Limit |
| --- | --- |
| Total back pressure at each PSV outlet | 12 barg |
| Mach, tail pipes (PSV to the first tee) | 0.7 |
| Mach, all headers upstream of the knock-out drum | 0.8 (`header_mach`) |
| Mach, knock-out drum to tip, and tip exit | 1.0 |
| rho v2, every flowing pipe | 200 000 kg/(m s2) |
| AIV | project AIV limits, or the NeqSim screening |

Use it when the requester gives no other basis, and ask them to confirm it. A design standard can
set a lower header limit (often 0.6): record the basis in the assumptions and also report the rate
at the stricter header limit (`common_study_basis(header_mach=0.6)`). In one study the rate was
401 t/h at 0.6, and about 536 t/h at 0.8, where rho v2 in the sub-header then governed.

At the accepted rate, also report, as findings rather than limits: the PSV vendor allowable back
pressure and 30 % of set pressure for balanced valves, the PSV inlet loss against 3 % of set pressure,
and PSV capacity at the calculated back pressure. Give the rate at which each is reached.

```python
from unisim_flare_automation import AcceptanceLimits, evaluate_run

limits = AcceptanceLimits.common_study_basis()  # confirm with the requester
for s in inputs["relieving"]:
    s["P1_bara"] = 32.28  # relieving pressure at the PSV inlet flange
study = to_neqsim(inputs)
base = inputs["base_rate_kgh"]
out = evaluate_run(run_dir, psv_names, limits, tip_diameter_mm=876.3,
                   aiv_margin_db=lambda w: float(study.aivMargin(w / base, False)))
trials = out["trials"]  # initial, final_accepted, first_failed, bracketed
```

Work in this order:

1. Run a coarse sweep from the file rate down to well below the expected limit.
2. Evaluate the sweep with `evaluate_run`.
3. Run a second sweep that ends just below and just above the boundary.
4. Report only converged trials as the final accepted and first failed rates.

Name the trial factors so that they stay distinct at three decimals. The runner writes
`pipes_f0.419.csv` for both 0.4192 and 0.4193, so `FlareRunRequest.validate()` rejects such a
list. End each sweep at the last factor you need: stepping far down in one go (for example from
0.81 to 0.35) can take many minutes of substeps.

The Mach number in a sub-header often rises slowly with the rate, because the pressure rises
with the flow. When such a pipe governs, a 1 % change in the Mach limit or prediction can move
the accepted rate by several percent. Report that sensitivity with the result.

AIV in Flare (`SourceData.SoundPowerLevel`) uses the static back pressure (`PresCalc`, `BP_static_bara`).
`rate_limit_inputs` therefore fits the static back pressure for AIV. Total pressure gives a level about
0.1 dB lower.

## The same study in NeqSim alone

NeqSim `FlareHeaderNetwork` solves the same network (isenthalpic flow, SRK, Gardel tees, looped
headers, knock-out drum, tip curve). Use it as the independent check of a Flare result, or instead
of Flare when only the network data are available. With equinor/neqsim#5441 it finds the flow
direction of loop pipes itself, so give the pipes as drawn; do not copy the directions from the
Flare result. Before that change the pipes must be given in their flow direction.
It also gives the Mach number at the tip exit and the total back pressure of each source.

One study was repeated this way on 2026-12-01 (6 sources, 61 pipes, 39 tees, two loops, 37 rates):
maximum rate +0.37 %, the same governing pipe, pressure in every pipe within 0.08 %, Mach number
within 0.004 and AIV margin within 0.004 dB near the limit; 0.15 s per solve against 20 to 240 s.
The Flare model file is then needed only for the network data, which this skill exports
(`pipes`, `nodes` and `sources` of the model export).

Because a NeqSim search takes seconds, run the sensitivity of the accepted rate to the model
inputs with it. In that study 30 % lower fitting losses in the header system lowered the accepted
rate by 18 %: less resistance downstream lowers the pressure in the governing sub-header and
raises its Mach number. For a Mach criterion a model with too high losses is not on the safe side.

## Validation Checklist

- [ ] The `.usf` was copied before opening; the original file is unchanged.
- [ ] Every factor used in the result has `done = True` in `run_log.csv`.
- [ ] Header flow equals the sum of the active sources.
- [ ] Flare's source sound power level matches `pwlTr1951` for the same PSV within 1 dB.
- [ ] Mach limits, the AIV credit decision and the relieving-pressure definition are recorded.
- [ ] The AIV-limited rate is labelled as extrapolated if it lies below the converged range.
- [ ] All criteria pass together at the final accepted trial, the PSV split is equal (`split_ratio` 1.0)
      and the first failed trial is a converged solve within 1 % of the rate (`bracketed`).

## Common Mistakes

| Symptom | Cause | Fix |
| --- | --- | --- |
| `Class not registered` | 64-bit host | Use the SysWOW64 PowerShell |
| Every pipe shows the same values | `Pipes.Item(i)` used | Read `scenario.SegRes` |
| `Done = False` after a few seconds | Cold start or near-zero source | Step the rate down from the file rate; override tiny sources |
| PWL 9.9 dB too high in NeqSim | Imperial `screen` used | Use `pwlTr1951` |
| No `.usf` found | Only `*.usc` searched | Search Downloads, Documents and OneDrive for `*.usf` |
| A header pipe is missing from `pipes_f*.csv` | Runner before 1.1.1 skipped pipes with negative flow | Update; reversed pipes are now listed with `Reversed = True` |
| Built-up back pressure larger than the total gauge pressure | Superimposed pressure extrapolated below atmospheric | Pass `superimposed_bara` from a solve with the other sources alone (1.2.0 also clamps the fit) |
| The pipe from the knock-out drum to the tip governs at the main-header Mach limit | It was classed as a main header | Confirm its limit and set `mach_drum_to_tip` |
| Control-valve Cv 15.6 % too high | IEC mass-flow equation with N6 = 27.3 (which gives Cv with kg/h, bar, kg/m3) multiplied by 1.156 again | Use NeqSim `ControlValveSizing_IEC_60534.sizeControlValveGas`, or 31.6 for Kv |
| Run hangs until the time limit, no output | A UniSim Flare dialog blocks the COM call | Install `neqsim-desktop-dialog-guard`; read `dialogs.txt`; an escalated dialog (Cancel/No) means that step did not run |
| A stopped run keeps a CPU core busy | The 32-bit PowerShell child is still solving | Stop that `powershell` process by its id before starting a new run |

## Limitations

- Windows only and needs a UniSim Flare licence; tested on R510.
- Pipe inside diameter is not exposed through COM. It is computed from the nominal size and wall
  thickness (ASME B36.10 outside diameters), with a default for dummy pipes.
- Only relief and control valves are read as sources; bleeds and other source types are ignored.
- Results are only as good as the Flare model; the limits are screening-level.

## References

- Honeywell UniSim Flare R510 Reference Guide (installed with the product, `Help` folder).
- API Standard 521, Pressure-relieving and Depressuring Systems.
- Energy Institute, Guidelines for the Avoidance of Vibration Induced Fatigue Failure in Process Pipework.
- NeqSim `PsvFlareRateLimit` documentation: https://github.com/equinor/neqsim/blob/master/docs/safety/psv_flare_rate_limit.md
