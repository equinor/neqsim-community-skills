# Synthetic onshore route study specification

This is an evidence and scenario specification, not an executed model or approved project design.
Use the native fixtures and tests at the reviewed core commit after the runtime capability gate passes.

## Route and design cases

Use the frozen 60 km, 100 m-grid geometry and class/grade boundaries from
`PipelineHydrotestPlanTest.workedRoute` in the core implementation. The diameter is 0.6096 m and
the synthetic grade basis is 448 MPa. Preserve both adjacent spans at each joint. Keep Class 2
wall at 11.91 mm and Class 3 at 14.27 mm while varying only Class 1 wall:

| Class 1 wall | Expected native minimum-section count |
| --- | ---: |
| 9.53 mm | 17 |
| 10.31 mm | 7 |
| 11.13 mm | 5 |
| 11.91 mm | 3 |

The actual run must reproduce the frozen test inputs, including elevation anchors, pressure limits,
medium density and the source-labelled project factors. The counts are not reusable rules for a
different route. Record steel and fill quantities from the native results for each scenario.

## Capability and evidence checks

1. Record the runtime version/commit and inspect all requested methods. If a method is absent,
   retain `BLOCKED_RUNTIME_CAPABILITY` and finish the input package without calculating substitutes.
2. Separate existing and planned building scenarios. Preserve the supplied boundary rule, count
   margins and facility factors; retain `CODE_TABLE_VERIFICATION_OPEN` for illustrative factors.
3. Run B31 design and hydrotest comparisons, then maximum-temperature, cold, test and shutdown
   restraint cases with documented lower/upper soil inputs.
4. Use the checked-in native fixtures `onshore_project_basis.json`, `class-location-static.json`, `hydrotest_hold.json`,
   `onshore_crossing.json`, `onshore_buoyancy.json`, `onshore_upheaval.json`,
   `decompression-static.json` and `fracture-arrest-static.json` where applicable. Their presence
   and signatures must be verified at the runtime/source commit used for the study.
5. For the synthetic buoyancy fixture, keep the empty check failure visible while the filled case
   passes. Preserve finite-solution and thickness-limit decisions and optional restraint spacings.
6. Include a failing railway-equivalent-stress example, an insufficient-cover example, and an
   out-of-domain fracture referral from native tests. Do not convert these to successful design outcomes.

## Report skeleton

Deliver the input/source ledger; runtime and method record; scenario comparison; per-location
checks; hydrotest transition evidence and minimum-section verification; restraint sensitivities;
fracture and route-feature limitations; data gaps; and named specialist review actions.
Attach exact native results. Keep review-required status and missing controlled-table verification
alongside every illustrative conclusion. Never label this synthetic specification an executed study.
