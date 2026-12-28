---
name: neqsim-process-plant-3d-design
calculation_basis: "hybrid"
version: "0.2.1"
description: "Turn a NeqSim process model into a detailed, modular 3D concept design with sized equipment, internals, piping, utilities, instruments, safety systems, supports and registers. USE WHEN: asked to make, design or model a process plant, skid or module in 3D from a NeqSim model, to add detail to one, or to review pipe runs after moving equipment."
last_verified: "2026-12-28"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
tags: [process, 3d, layout, modules, piping, instrumentation, safety, pid, vibration, equipment-list]
min_neqsim_version: "3.32.0"
---

# Process plant 3D design from a NeqSim model

A user who asks for "a model of this process" expects a plant, not vessels joined by
lines. This skill states what a first concept design contains, in which order to
build it, what NeqSim supplies and what remains an assumption. It works with any
drawing tool; it does not replace the tool's own instructions.

Everything it produces is a concept for discussion. It is not a construction,
fabrication or safety design, and it says so on every deliverable.

## When to Use

- "Make a 3D model / module / plant of this NeqSim process."
- "Create a process plant from the solved model" / "Lag prosessanlegg fra modellen".
- "Add internals, piping, instruments, safety system, supports" to such a model.
- "Which pipe runs need review after moving K-101 in the 3D plant?"
- A plant too large for one skid that has to be split into modules.

For a plot plan study alone use `neqsim-plant-layout-study`; for figures of
calculated results alone use `neqsim-engineering-3d-illustration`.

## Inputs

Ask only for what changes the design, then record the rest as assumptions.

- A NeqSim `ProcessSystem` or `ProcessModel`, or enough to build one: fluid
  (mole fractions), rate (kg/h or MSm³/d), pressures (bara), temperatures (°C).
- Operating range: turndown, maximum rate, hot and cold, settle-out, start-up.
- Site: onshore or offshore, jurisdiction, wind rose, occupied buildings,
  ambient temperature (°C), utilities available. Record missing inputs and
  explicitly labelled project assumptions; do not infer legal applicability or
  claim a missing condition has been checked.
- Lift and transport limits (t, m) when modules are needed. None are assumed.

## Outputs

One design per module plus an assembly, and: design basis, equipment list,
interface and battery-limit register, cause-and-effect table, PFD and P&ID, build
sequence, results with utilisation per item over the operating range, vibration
screening, the source-linked layout check table with selected alternative and
coordinates, and a review list of what is missing or guessed. Deliver the lists as
files as well as in the model.

## Engineering Method

### 1. Level of detail: the default checklist

Ask nothing about these; plan all of them for every new plant model and answer each
one as `done`, `not_applicable: reason` or `missing: reason`
(`completeness()` refuses silence). A user may ask for less, but for a plant
concept the layout review itself cannot be marked not applicable. A `done`
layout-review item means the table was produced, not that all rules passed.

| Item | Contains |
| --- | --- |
| design_basis | cases, rates, fluid, limits, assumptions |
| module_partition | modules, footprints, weights, why split there |
| sized_equipment | every unit of the model, tag, size basis |
| layout_review | fresh core layout study, check table and unresolved evidence; never optional |
| equipment_internals | separator inlet device, weir, mist extractor, vortex breakers; scrubber pack or cyclones and drain; exchanger tube bundle, supports, impingement plate; compressor rotor, bearings, seals; manways |
| process_piping | nominal size from actual flow and a stated velocity, nozzles, routing, check valves |
| utility_systems | cooling and heating medium with headers and isolation, nitrogen, instrument air, closed drain |
| valves | control, shutdown, blowdown, isolation, anti-surge recycle, with fail positions |
| instruments | process transmitters and independent safety transmitters, each with a tag and a tapping |
| safety_system | emergency shutdown segments, trips, fire and gas detectors, deluge, manual push buttons |
| relief_blowdown_flare | relief devices, blowdown orifices, flare header, knockout drum |
| drains_vents | on every vessel, exchanger and low or high point |
| compressor_auxiliaries | anti-surge, dry gas seal support system, lube oil, driver and gear |
| electrical_and_control_system | switchgear, drive, transformers, UPS, earthing, lighting, cable trays, control and safety cabinets |
| structure_access_escape | skid, platforms, stairs, handrails, escape route, maintenance and pull-out space, lifting points |
| supports_vibration | supports per span, flow-induced and acoustic vibration, tube vibration |
| interface_register | everything crossing a module or battery limit |
| equipment_list | tag, service, size, design pressure and temperature, duty, weight, material, basis |
| cause_and_effect | each cause against each action |
| pfd_and_pid | same tags as the model |
| build_sequence | buy, make, assemble, test, with hold points |
| results_and_utilisation | per item over all cases, with its limit |
| review | section 8 below, run and reported |

### 2. Split into modules before drawing

Start from the `ProcessModel` areas (`partition()`), then regroup by, in order:
process system, emergency shutdown segment and fire zone, hazardous and
non-hazardous area, lift weight and transport size, maintenance access. Keep a
pressure boundary and its relief device in one segment. Keep a compressor with its
suction drum and seal panel. Flare, utilities and electrical buildings are usually
their own modules.

Draw each module in its own file in one shared coordinate system, and an assembly
that places them. Keep an interface register for process lines, utilities, flare,
drains, cables and signals: identical tag, position (mm), size and rating on both
sides (`check_interfaces()`). Check each module's mass and envelope against the
stated limits (`check_module_limits()`); unknown is not a pass. Draw the racks and
bridges between modules; they have weight and supports too.

### 3. Size from the model

Run the model over the whole operating range and keep every case, not one design
point. Use NeqSim where it has the class (see Related NeqSim Functionality), and
label each value `NeqSim`, `estimate` or `guess`. Rules that have mattered:

- Copy the vessel size out before `SeparatorMechanicalDesign.calcDesign()`: it can
  overwrite the separator's diameter and length with its own.
- A separator's utilisation constraints are disabled until enabled, so a maximum
  utilisation of 0 means "not evaluated". State the basis (gas load factor,
  K value, droplet size) because they can disagree.
- Give a compressor a speed and check the flow coefficient; the default speed can
  give a wheel far outside the valid range. State the gear the speed implies.
- Size every item for the largest case that reaches it, including recycle.
- When anti-surge matters, run a transient (turndown and trip) and say whether the
  compressor map is a vendor map or generated.
- Seal gas: check the dew point margin along the expansion through the seal for
  cold, settle-out and start cases, not only for warm running.

### 4. Run the physical layout before drawing (required by default)

Load `neqsim-plant-layout-study` and its geometry/delivery companions. The core
[plant layout study guide](https://github.com/equinor/neqsim/blob/master/docs/development/PLANT_LAYOUT_STUDY.md#standards-basis)
owns the standards register and source-qualified checks; do not duplicate the
register in community skills. Select applicable legal and adopted standards from
the declared facility type, jurisdiction and service. Use inspected authorized
copies for edition, clause and numerical limits; missing access or applicability
remains `NOT_EVALUATED`. Never redistribute licensed provisions.

With the calling workflow's selected runtime, initialize the core study and
populate its task-local specification with tags, sized envelopes, placement
constraints, access reservations, exits, equipment/stream identities and source
records. Run `neqsim layout-study study.yaml --out DIR` and review its alternatives
and checks before drawing. A blocked or unavailable core command is a missing
layout review, not permission to mark the design complete. Retain the command's
summary, canonical `dataset/plant_layout.json`, and `dataset/checks.csv`.

Use `review_layout(dataset, study_fingerprint=..., alternative_id=...)` with the
fingerprint from that fresh command. Deliver the selected alternative's placements
and every core check, including failures and missing evaluations. Show modeled
geometry checks separately from source-linked rules. The helper will not present
a source-rule PASS without recorded inspected-source details. A software geometry
PASS is not a standards PASS. Preserve `NOT_APPLICABLE` only with the declared
scope/justification. Never bypass a failed source rule, invent a numerical limit,
or interpret FEASIBLE as design approval.

Review ignition/hydrocarbon segregation with wind, independent escape and
headroom, maintenance/pull-out/lift access, congestion/confinement, flare and vent
exposure, occupied buildings and critical utilities, and electrical equipment
against the hazardous-area classification. Run available core corridor, access
envelope, obstruction and separation checks. Core corridor connectivity alone
does not prove two independent routes from every area; escalate unimplemented or
unqualified checks to the layout/safety specialists and mark them NOT_EVALUATED.
Each full principle starts as NOT_EVALUATED until its specialist evidence is
reviewed. Cite evidence by tags, coordinates, measurement, source, edition and
clause where applicable. No safety or compliance certification is implied.

### 5. Draw it

Use the host's 3D tool when it has one, and follow that tool's instructions for
parts, materials, tabs and checks. Give every part its plant tag. Draw internals
inside hollow shells and keep a section view for each. One part per thing that is
bought, lifted or maintained.

Without a 3D tool, write the geometry as a script for CadQuery or OpenSCAD (STEP,
STL or glTF output), or use `neqsim-engineering-3d-illustration` for scenes, and
keep the same tags, coordinates and registers. Say what could not be drawn.

Use the selected layout's coordinates and tags. After any geometry, envelope,
route, hazard or basis change, rerun the layout study and review the updated
checks before releasing the concept; never reuse a stale check table.

### 6. Show the results on the design

Put the calculated values next to the parts they belong to: state per stream,
duty and power, utilisation per item (1.0 = at the stated limit), with sliders or a
case table over the operating range where the host supports it. Mark results that
were not recalculated after a design change.

### 7. Documents from the same tags

PFD from the NeqSim model (`neqsim process-report`). For the P&ID try the NeqSim
P&ID workflow (`neqsim-pid-process-operations`) first; if it cannot show the plant's
loops, say so and mark any hand-drawn sheet as a concept. Valve fail positions and
the cause-and-effect table are proposals until a HAZOP and SIL study.

### 8. Review before calling it done

Run this list and report what fails. Each entry was a real mistake in a concept.

- Confirm the selected alternative and its checks are current after the final
  geometry change; reconcile the model and drawing's tags and coordinates.
  Include the full source-linked check table and unresolved qualifications.

- A relief device can still reach the volume it protects with every shutdown valve
  closed (none was downstream of the discharge shutdown valve).
- No relief device, rupture disc or vent discharges into the module or a walkway.
- Flare and relief branches are sized for velocity and vibration, not for a neat
  drawing.
- Liquid from a low-pressure vessel is not routed into a higher-pressure line.
- Exchanger tube bundles have supports checked for vibration at both ends.
- Platforms have headroom, rails and width; the escape route is continuous; bundle,
  rotor and seal pull-out space is free.
- Lifting points and holes that are claimed are actually modelled.
- Weights add up; every item has a mass or is listed as unknown.
- Views, tables and documents made before a change are redone or marked stale.
- The drawing tool's own build and overlap checks pass.

Say what was not checked: pipe stress, thermal expansion, nozzle loads,
foundations, structural strength, noise, hazardous area classification.

## Python Usage Pattern

```python
from process_plant_3d_design import CHECKLIST, completeness, partition

plan = partition(model, module_of={"E-102": "Cooling"},
                 velocity_m_s={"gas": 15.0, "liquid": 3.0})
print(plan["modules"], plan["interfaces"], plan["battery_limits"])
status = {item: "missing: not started" for item in CHECKLIST}
print(completeness(status)["complete"])  # False until every item is answered
```

`model` is a solved `ProcessModel` or `ProcessSystem`; see
`examples/two_module_plant.py`. The suggested size is a nominal diameter from the
stated velocity, not a line design.

### Reviewing a change to an existing layout

Keep the baseline. Use the same normalized study, tag mapping, coordinate frame,
routing settings and constraints for both alternatives. Confirm the displacement
vector and deck in plant coordinates. P&ID sheet coordinates cannot supply them.
Run `neqsim layout-study` with `--route` for both, including the revised
placements. Check that the placements actually reflect the requested edit.
Never reuse the baseline route estimates for the edited model.

```python
from process_plant_3d_design import compare_layout_routes

impact = compare_layout_routes(study, baseline, revised)
print(impact["changed_tags"], impact["unplaced_tags"], impact["review"])
```

Review connections at moved or rotated equipment even when their length stays
constant. Also review changes to other paths, including equal-length reroutes.
Missing estimates, unplaced endpoints and routes through maintenance envelopes
remain open with a null length difference. A changed endpoint identity or
direction requires reconciliation against the source before comparison.

Record the revisions alongside the alternative IDs. Mark affected drawings,
tables and dependent results stale pending review. The signed difference is
revised minus baseline in metres and carries the `SCREENING_ESTIMATE` label.
Require verified line geometry and operating inputs before recalculating
pressure loss or compressor duty. The helper cannot verify route freshness.

## Validation Checklist

- [ ] Mass balance over the battery limits closes.
- [ ] No unconnected units are left unexplained.
- [ ] Every interface agrees on both sides.
- [ ] Every checklist item is answered.
- [ ] The final layout check table is current, and geometry and standards
  qualification are reported separately; no missing evidence is a PASS.
- [ ] Every value shows its basis; the concept status is on every deliverable.

## Common Mistakes

| Symptom | Cause | Fix |
| --- | --- | --- |
| A stream shows as a battery limit inside the plant | It was wrapped in a new `Stream`, so identity was lost | Connect equipment to the outlet stream itself |
| Vessel shrinks after design | Mechanical design wrote back to the unit | Store sizes first and set them again |
| Utilisation is 0 | Constraints not enabled | Enable them and state the basis |
| Figures disagree with the model | Geometry changed after the tables | Rerun and repack, or mark stale |

## Limitations

- Concept and screening only; no code compliance is claimed.
- The helpers organise data. They do not size, route, lay out or check strength.
- `partition()` sees process streams only. Add utilities, cables and signals to the
  register by hand.
- No pop-ups, installs or sign-ins: a missing package is reported, not installed.

## Related NeqSim Functionality

- `neqsim.process.processmodel.ProcessSystem`, `ProcessModel`
- `neqsim.process.mechanicaldesign` (separator, compressor, shell and tube, valve)
- `neqsim.process.equipment.compressor.CompressorChartGenerator`, `AntiSurge`
- `neqsim.process.equipment.compressor.DryGasSealAnalyzer`
- `neqsim.process.measurementdevice.FlowInducedVibrationAnalyser`
- `neqsim process-report`, `neqsim layout-study`
- Skills: `neqsim-plant-layout-study`, `neqsim-pid-process-operations`,
  `neqsim-engineering-3d-illustration`, `neqsim-flow-induced-vibration-screening`,
  `neqsim-acoustic-induced-vibration-screening`, `neqsim-dry-gas-seal-screening`,
  `neqsim-relief-load-screening`, `neqsim-compressor-antisurge-recycle`

## References

- NeqSim repository: https://github.com/equinor/neqsim
- NeqSim Skills Guide: https://github.com/equinor/neqsim/blob/master/docs/integration/skills_guide.md
