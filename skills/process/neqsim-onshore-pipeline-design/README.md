# Onshore pipeline design study

`neqsim-onshore-pipeline-design` is a documentation-only workflow for organizing public route data,
source-labelled factors, scenarios, native NeqSim results and specialist handoffs. Read [SKILL.md](SKILL.md)
for the runtime gate and complete workflow.

It covers the six groups tracked in [core issue 6170](https://github.com/equinor/neqsim/issues/6170):
class location, hydrotest planning, buried restraint, B31.4/B31.8 design, decompression/fracture and
crossing/buoyancy/upheaval. Numerical methods remain in Java. Candidate source availability must be
checked against the active runtime before any calculation is promised.

The [synthetic route example](examples/synthetic-route-study.md) defines evidence and expected
boundaries, including the corrected 17/7/5/3 hydrotest regression. It contains no executable example
or duplicated engineering formula. The [validation notes](tests/README.md) distinguish repository
metadata checks from native equation tests and project qualification.
