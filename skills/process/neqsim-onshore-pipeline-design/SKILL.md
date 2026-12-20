---
name: neqsim-onshore-pipeline-design
version: "0.1.0"
description: "Organize source-labelled onshore route inputs, design scenarios, native NeqSim calculation evidence and specialist handoffs. USE WHEN: an onshore gas or liquid pipeline study needs location classes, B31.4/B31.8 design, hydrotest sections, buried restraint, fracture screening or crossing, buoyancy and upheaval checks."
last_verified: "2026-12-20"
calculation_basis: advisory
trust_level: community
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
---

# Onshore Pipeline Design Study

This documentation-only skill organizes route data, scenarios, source evidence and reporting around
native NeqSim Java calculations. It contains no engineering formulas or alternative numerical
implementation. The implementation campaign is [core issue 6170](https://github.com/equinor/neqsim/issues/6170),
covering [NeqSim-Colab issues 594–599](https://github.com/EvenSol/NeqSim-Colab/issues/594).
Candidate source and draft pull requests do not establish runtime availability or engineering qualification.

## When to Use

Use this skill to assemble or review an onshore route design basis, compare existing and planned
development, evaluate the interaction of selected walls and hydrotest sections, or prepare a
traceable handoff for pipeline, geotechnical, fracture or station-piping specialists. Apply only
the scope requested by the user; record other checks as not assessed when they are outside that scope.

For a complete route study, retain all six capability groups below. A passing straight-pipe check
does not resolve class transitions, a pressure-test plan, restraint, fracture or route features.

## Inputs

Each input needs a value, unit, source identifier, revision, location/case applicability and evidence
role: measured, specified, derived, assumed or synthetic. Keep a separate verification state for
licensed code-table values. A numeric source label is not proof that a table was checked.

| Input group | Required content and units |
| --- | --- |
| Route and survey | Route ID, chainage and elevation in metres, coordinate reference system, vertical datum, survey date, point quality flags, terrain and cover; retain incoming and outgoing spans at every material transition |
| Buildings and development | Chainage and lateral offset in metres, dwelling/assembly/multistorey classification, existing versus planned status, planning source and explicit boundary policy |
| Design basis | Gas or liquid service; governing code edition; class/division/facility; design, operating and test pressure with absolute/gauge basis; installation, operation, shutdown and minimum temperature with units |
| Geometry and material | Outside diameter, nominal/assessment wall, corrosion allowance and manufacturing tolerance in metres; grade and strength in MPa; modulus and expansion units; available wall catalogue and provenance |
| Project factors | Every factor, allowable, threshold and project fact with its role and source; retain `CODE_TABLE_VERIFICATION_OPEN` until the controlled source and applicability are reviewed |
| Hydrotest | Ordered route spans, grade/wall on both sides of joints, test medium density in kg/m3, lower pressure requirement, upper hoop-stress fraction, pump/head constraints and liquid/pipe thermal properties |
| Buried restraint | Signed temperature changes, operating/test/shutdown/cold cases, effective restraint model, cover and soil-weight/friction bounds, coated diameter, contents and end conditions; movement/anchor thresholds and sources |
| Fluid and fracture | Composition basis, EOS/mixing rule, initial pressure/temperature and their actual endpoint pairing, decompression range, diameter/wall, steel grade, Charpy energy in J and cited correction factors |
| Route features | Highway/rail geometry, live-load footprint and sourced API RP 1102 factors; external/fill-water densities, concrete limit and restraint capacities; overbend span/height, effective compression and reviewed soil-cover model |
| Runtime evidence | NeqSim version/commit, active Java/API or MCP service identity, discovered signatures, calculation method versions, test/qualification references and the selected Python interpreter if used |

Never flatten class or material transitions into a single station value. The two adjoining spans
can impose different minimum pressure, maximum stress and material-strength constraints at one chainage.

## Outputs

Deliver a route input ledger, runtime capability record, scenario matrix, result ledger and
specialist handoff list. The calculation record must keep the exact submitted inputs and returned
result, including method version, readiness, units, check demands/resistances/utilizations,
source references, warning/referral codes and review state.

The report identifies the controlling locations and cases, wall choices and steel quantities,
hydrotest section tradeoffs, restraint sensitivities, fracture limitations and outstanding route
features. Keep a failed inequality visible. Distinguish numerical failure, missing evidence,
unsupported method, specialist referral and a passing implemented check. An overall design-approval
field must remain false or unissued; this skill does not approve a design.

## Engineering Method

### 1. Establish runtime and source availability

Discover the active implementation before generating a call. In a source checkout use the current
capability-search workflow; with MCP use search and API inspection, then the supported generic
`runCapability` route or a curated tool. Record the actual callable signature and return type.
The scalar MCP routes require String-returning JSON facades; Map-returning Java methods are not
assumed executable by the generic runner.

The APIs below belong to the core 6170 implementation campaign. They may not yet exist in a
released JAR or deployed server. Verify each required method at runtime. If one is absent, record
`BLOCKED_RUNTIME_CAPABILITY`, identify the missing method and the core campaign, and continue with
input preparation and the remaining authorized work. Do not install packages, switch interpreters,
fetch a different JAR or substitute Python formulas during the study.

| Capability group | Native implementation to discover | Interpretation boundary |
| --- | --- | --- |
| #594 class location and development | `ClassLocationStudy`, `ClassLocationRouteDesign`; candidate scalar route `ClassLocationScreening.calculateJson(String)` | Caller-controlled class/boundary/facility rules and factor sources; preserve count margins and changed route intervals |
| #595 hydrotest planning | `PipelineHydrotestPlan`; `OnshorePipelineScreening.calculateHydrotestJson`, `calculateHydrotestEndpointsJson`, `calculateHydrotestThermalJson` | Minimum section count applies to the explicit route/grid and constraints; preserve both sides of every joint and thermal hold failures |
| #596 buried restraint | `BuriedPipeRestraintAnalysis.analyze(Input)` and `calculateJson(String)`; inspected `fromPipeOutlet` / `fromTemperatureProfile` adapters | Signed load cases and lower/upper soil bounds; movement or anchor thresholds route to soil-spring/station stress review |
| #597 B31 design foundation | `AsmeB318PipelineDesignKernel`, `AsmeB314PipelineDesignKernel`; `OnshorePipelineScreening.calculateB318Json` / `calculateB314Json` | Separate pressure, longitudinal, combined, test, bend and handling checks; standard-wall selection is bounded by supplied catalogue and factors |
| #598 decompression and fracture | `PipelineDecompressionCurve`, `DuctileFractureArrestScreening`; `PipelineFractureScreening.calculateDecompressionJson` / `calculateFractureArrestJson` | A thermodynamic decompression curve is not fracture qualification; keep high-strength, dense-CO2, hydrogen and acoustic limitations as referrals |
| #599 route checks | `OnshoreRouteScreeningCalculator`; `OnshoreRouteScreening.calculateCrossingJson`, `calculateBuoyancyJson`, `calculateUpheavalJson` | Explicit crossing charts, fully submerged static weight balance, and a declared local elastic overbend model; keep their separate limits |

### 2. Prepare route evidence and scenarios

Use survey processing to retain the raw data, reject or flag bad points, normalize units and
document the chosen interpolation. Do not smooth away local high points, overbends, class boundaries
or grade/wall transitions. Treat building plans, soil data and crossing details as distinct evidence
sets linked by chainage and revision.

Create named scenarios for current/planned development, catalogue wall choices, maximum operating
temperature, minimum temperature, hydrotest, shutdown, empty/water-filled conditions and relevant
fluid/decompression initial states. Freeze the baseline input ledger before changing one variable.
Never combine the maximum pressure from one endpoint with the minimum temperature from another
unless that synthetic combination is an explicitly justified design case.

### 3. Run the native calculation chain

Start with the source-labelled B31 design basis. Pass route classification and facility segments
into wall selection, then pass the actual selected span walls/grades to hydrotest and restraint.
Retain multiple candidate walls when fewer test sections may justify added steel. Run fracture and
route-feature methods for the applicable cases. Copy returned source and referral metadata into
the study ledger instead of recomputing or simplifying the checks in report code.

For any non-calculated result, preserve its readiness findings or numerical diagnostic. A computed
check failure remains a failure even when the workflow completes. Do not change a factor solely
to obtain a pass. State the design change and its source, then create a new scenario and rerun.

### 4. Preserve the hydrotest regression and comparison basis

The corrected synthetic route regression uses 60 km, 600 independent 100 m spans, the frozen
class/grade/elevation table in `PipelineHydrotestPlanTest.workedRoute`, and both adjoining material
constraints at every boundary. Only the Class 1 wall varies:

| Class 1 nominal wall | Minimum sections for this frozen case |
| --- | ---: |
| 9.53 mm | 17 |
| 10.31 mm | 7 |
| 11.13 mm | 5 |
| 11.91 mm | 3 |

Class 2 remains 11.91 mm and Class 3 remains 14.27 mm. Use the actual native regression and its
independent partition check; do not rebuild the route with a stochastic building generator or
hard-code these counts into a planner. The historical count of 16 omitted a transition constraint.
These are regression expectations for one case, not design rules for another route.

### 5. Review boundaries and report evidence

Use separate report rows for `PASS_IMPLEMENTED_CHECK`, `FAIL_IMPLEMENTED_CHECK`, `BLOCKED_INPUT`,
`BLOCKED_RUNTIME_CAPABILITY`, `FAILED_NUMERICAL_EVALUATION` and `SPECIALIST_REVIEW_REQUIRED`.
These are report labels; preserve the native status and referral code alongside them.

Keep `CALCULATED_REVIEW_REQUIRED` and `engineeringApprovalRequired` from the native result.
Count or margin thresholds, sour service, geohazards, HDD/river crossings, AC interference,
hydrogen/CO2 service, large movements, multiple hydrotest sections and fracture-domain exclusions
must remain explicit project facts or returned referral rules. Do not manufacture a licensed-table
verification or silently equate a screening pass with a complete design acceptance.

## Python Usage Pattern

No Python package or numerical example is provided by this skill. Prefer the discovered MCP
String JSON facade for an individual calculation. For a batch study, reuse the already-selected
interpreter and the existing NeqSim runtime; preserve JVM/object ownership and the exact input/result
records. In a core source checkout use its documented `neqsim_dev_setup` bootstrap so the Java
classes come from that checkout. In an installed environment inspect the installed classpath/version.

Keep any Python code limited to input validation, scenario iteration, serialization, comparison and
report assembly. Use the selected interpreter's absolute path or `sys.executable` for child work.
Report missing packages/runtime APIs as blockers; this workflow does not create environments or
perform runtime dependency installation. The public [example](examples/synthetic-route-study.md)
is an evidence and scenario specification, not an unexecuted calculation script.

## Validation Checklist

- Confirm each requested native capability exists in the active runtime and save its inspected signature.
- Preserve explicit units, pressure basis, datum, survey/plan revision and both sides of transitions.
- Keep code-edition, factor origin and `CODE_TABLE_VERIFICATION_OPEN` separate from numerical evidence.
- Run the native B31, route, hydrotest, restraint, fracture and route-feature controls applicable to scope.
- Reproduce 17/7/5/3 only with the frozen hydrotest scenario and record the actual execution result.
- Include passing and failing checks, missing-input cases, out-of-domain/referral cases and design alternatives.
- Keep equations in Java; verify report transformations against saved native results.
- Identify required qualified engineering review and every unresolved dependency in the final report.

## Common Mistakes

| Symptom | Cause | Correction |
| --- | --- | --- |
| A source class is reported as callable but execution fails | Runtime predates the candidate API or the facade has an unsupported return type | Inspect the active method and require a supported String JSON route |
| The thin-wall route shows 16 instead of 17 hydrotest sections | A boundary keeps only one material's constraint | Retain independent incoming/outgoing spans and rerun the native regression |
| A class-study alternative changes unrelated terrain or buildings | Baseline input generation was rerun | Freeze the route and vary only the named planning or wall scenario |
| A concrete limit is reported as a successful size | A cap was confused with achieved stability | Preserve finite-solution, thickness-limit and achieved-margin decisions |
| A fracture result invents toughness for excluded service | Referral was replaced by correlation extrapolation | Keep the unsupported scope and specialist handoff visible |
| A local overbend pass is called global-buckling approval | Model and soil assumptions were dropped from the report | Retain the declared initial-curvature/profile basis and review limits |

## Limitations

This advisory workflow prepares and interprets evidence. It adds no numerical engine and grants no
qualification to candidate Java APIs. Native check coverage, independent software verification,
physical validation, controlled-standard review and project approval are distinct evidence levels.
The package includes no licensed standard tables, company policy, private data, credentials or
production approval criteria. Examples are synthetic. The workflow needs no GUI or interactive sign-in.

## Related NeqSim Functionality

The capability table names the candidate native classes and their scalar adapters. Existing
`PipeBeggsAndBrills` process results may supply an inspected temperature profile or endpoint state;
verify state freshness and units before passing them to a design case. Existing F110/F114 response
screens have their own scope and do not establish onshore soil resistance or solve this route study.
Use `neqsim-pipeline-survey-processing` for survey preparation and the selected reporting skill for
presentation; the engineering calculations remain in the native core methods.

## References

- [Native onshore implementation and acceptance ledger, core 6170](https://github.com/equinor/neqsim/issues/6170).
- [Class study request 594](https://github.com/EvenSol/NeqSim-Colab/issues/594), [hydrotest request 595](https://github.com/EvenSol/NeqSim-Colab/issues/595), [restraint request 596](https://github.com/EvenSol/NeqSim-Colab/issues/596).
- [Typed B31 request 597](https://github.com/EvenSol/NeqSim-Colab/issues/597), [fracture request 598](https://github.com/EvenSol/NeqSim-Colab/issues/598), [route checks request 599](https://github.com/EvenSol/NeqSim-Colab/issues/599).
- [Core NeqSim](https://github.com/equinor/neqsim), including the implementation's checked-in tests and public JSON fixtures at the reviewed commit.
- [Community placement guide](../../../docs/where-does-this-go.md).
