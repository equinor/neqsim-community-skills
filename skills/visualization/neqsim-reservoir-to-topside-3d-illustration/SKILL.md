---
name: neqsim-reservoir-to-topside-3d-illustration
calculation_basis: "hybrid"
version: "0.1.0"
description: "Draw one joined 3D picture from reservoir layers and fluid contacts through the well, flowline and riser to the inlet separator, with solved NeqSim pressures and temperatures on it. USE WHEN: illustrating a reservoir, a deviated well or a complete production system from reservoir to topside with traceable results."
last_verified: "2026-12-25"
requires:
  python_packages: [numpy, matplotlib, contourpy]
  java_packages: []
  env: []
  network: []
---

# Reservoir to Topside 3D Illustration

Use this skill to show a whole production system in one 3D picture, from the reservoir to the inlet separator, with the calculated results placed where they belong. The reservoir and the system are described as plain data. The results come from a solved case and are checked before anything is drawn.

The pictures are illustrations. They are not a geological model, a reservoir simulation or an engineering drawing.

## When to Use

- A report or presentation needs to explain a well stream from reservoir to separator, with pressures and temperatures at each step.
- A simple reservoir (dome, tilted layers or flat layers) should be shown with its fluids, contacts and the well through it.
- A NeqSim well, choke and flowline calculation is solved and should be shown on the system it describes.
- An agent must produce pictures that it cannot look at: every view gets a PASS, WARN or FAIL verdict.

Use `neqsim-subsea-3d-illustration` for a subsea field with several wells and manifolds, `neqsim-engineering-3d-illustration` for a vessel or a process area, and `neqsim-reservoir-3d-visualisation` for a real simulation grid.

## Inputs

**System** (a `dict`, JSON-compatible). Lengths are metres and angles are degrees. Map positions are east and north. Depths are true vertical depth below sea level, positive downwards.

| Field | Meaning |
| --- | --- |
| `title`, `water_depth_m` | Heading, and depth of the seabed (required) |
| `reservoir.structure` | `anticline` (needs `relief_m`), `tilted` (needs `dip_deg`, `dip_azimuth_deg`) or `layer_cake` |
| `reservoir.center`, `length_m`, `width_m`, `long_axis_azimuth_deg` | Extent on the map |
| `reservoir.top_depth_m` | Depth of the reservoir top at `center` |
| `reservoir.layers` | From the top down: `name`, `thickness_m` and `kind` (`reservoir` or `barrier`) |
| `reservoir.contacts` | `gwc_m`, or `goc_m` and/or `owc_m`. Without contacts, give `fluid`: `gas`, `oil` or `water` |
| `well.x`, `well.y`, `well.survey` | Wellhead position and `[measured depth, inclination, azimuth]` rows, starting at 0 at the seabed |
| `well.casing_shoes`, `packer_md_m`, `perforations` | Optional completion items by measured depth |
| `flowline.via` | Optional route points |
| `host.x`, `host.y`, `host.separator` | Platform position. Optional `inside_diameter_m`, `tan_tan_length_m`, `liquid_level_m`, `interface_level_m` |
| `vertical_scale`, `flowline_scale` | `"auto"`, or your own factors (`{"water": 2, "overburden": 0.7, "reservoir": 2}`) |

**Results** (a `dict` or JSON file with `schema: "reservoir-to-topside-results/1"`):

| Field | Meaning |
| --- | --- |
| `converged` | Must be `true` |
| `balances` | `mass_relative_error` and `worst_component_relative_error`, both within 1e-4 |
| `nodes` | `pressure_bara` and `temperature_C` for `reservoir`, `bottom_hole`, `wellhead`, `after_choke` and `separator_inlet` |
| `profiles.well.points` | `md_m` from the wellhead down, with `pressure_bara`, `temperature_C` and optionally `liquid_holdup` |
| `profiles.flowline` | `riser_start_m` and `points` with `distance_m` from the choke to the separator |
| `case`, `source`, `synthetic` | Shown in the subtitle and the caption |

Complete examples are in `examples/data`.

## Outputs

- `illustration_set(...)` writes five views (`system`, `reservoir`, `wellhead`, `flowline`, `topside`) as PNG, an offline HTML viewer with a button for each view, a GLB model and `illustrations.json`.
- `illustrations.json` holds the captions, the scale factors, the printed values, the SHA-256 fingerprint of the results and a quality report for each view. `status` is the worst verdict.
- `illustrate_view(...)` returns one matplotlib figure with its quality report.

## Engineering Method

**Reservoir.** The structure is a surface: a Gaussian dome, a plane or a flat layer. The other layer boundaries follow it with constant thickness. A fluid contact is one depth for the whole accumulation, so it is drawn flat and cuts through the layers. A contact below the depth where the dome opens is refused, because the trap could not hold it.

**Well.** The survey is turned into a path with the minimum curvature method of `neqsim-well-trajectory-anticollision`. Stations are added along the same arcs, so the well is smooth and still passes through every surveyed point. The perforations must lie inside the reservoir.

**Cut.** The ground is cut open along the well, so the well lies in the cut face at every depth, also when it turns. In front of the cut only the reservoir is left, with depth contours and thick white lines where the contacts meet its top.

**Scale.** The water, the overburden and the reservoir each get their own vertical factor, and a long flowline is shortened. The factors are round numbers and are printed in the caption. Within a zone the scale is constant.

**Results.** Labels are read from the results file. The well is coloured by measured depth. The flowline and the riser are each coloured by the share of their own calculated length, because the drawn lengths differ from the real ones. The method only draws results. Pressure, temperature and phase behaviour come from the model that solved the case.

**Quality check.** The render buffers show whether each labelled point is inside the picture and not hidden, whether the subject is clear of the caption and whether it fills the picture.

## Python Usage Pattern

```python
import json

from reservoir_to_topside_3d import illustration_set, load_results

with open("examples/data/gas_condensate_system.json", encoding="utf-8") as file:
    system = json.load(file)
results = load_results("examples/data/gas_condensate_results.json")

manifest = illustration_set(system, results, "figures", color_by="temperature_C")
assert manifest["status"] != "FAIL", manifest["figures"]
```

Pass `None` instead of results to draw the system alone. The caption then says that no calculated results are shown.

`examples/neqsim_well_stream_to_separator.py` solves the whole chain with NeqSim and draws it in one command. `--stored` uses the committed results instead and does not need Java.

## Validation Checklist

- [ ] The results come from a converged case with closed mass and component balances.
- [ ] The survey, the depths and the contacts use the same datum (sea level) and the survey starts at the seabed.
- [ ] The calculated tubing length and flowline length match the drawn well and route.
- [ ] `status` is not `FAIL`, and any `WARN` message is understood.
- [ ] The caption with the scale factors stays with the picture.
- [ ] Someone who knows the field has looked at the reservoir shape and the contacts.

## Common Mistakes

| Symptom | Cause | Fix |
| --- | --- | --- |
| "... is outside ...: the anticline opens there" | Contact deeper than the closure | Check the contact depth, or increase `relief_m` or `top_depth_m` |
| "The perforations ... are not inside the reservoir" | Depths from the rig floor mixed with depths from sea level | Convert all depths to one datum |
| "The profile and the node differ" | Profile and labels from different runs, or a profile listed from the bottom up | Export both from the same run, with `md_m` increasing |
| "The case did not converge" | A failed run was exported | Solve the case first. The check cannot be switched off |
| The well looks steeper or flatter than its survey | The zones have different vertical factors | Read the caption, or set `vertical_scale` yourself |

## Limitations

- One well, one flowline and one platform. Wells drilled from the platform, other hosts, faults, compartments, stacked reservoirs, multilateral wells and real simulation grids are not drawn yet.
- Layer thickness is constant and contacts are horizontal. There is no transition zone.
- The overburden layers, the platform, the wellhead and the casing are schematic. Pipe and equipment sizes are enlarged.
- The up-dip seal of a tilted reservoir is not described, so it is not drawn. The caption says so.
- The balance limit catches a broken case. It does not show that the model or its inputs are right.

## Related NeqSim Functionality

- `neqsim.process.equipment.reservoir.WellFlow` and `TubingPerformance` for the inflow and the well.
- `neqsim.process.equipment.valve.ThrottlingValve` for the choke.
- `neqsim.process.equipment.pipeline.TwoFluidPipe` for the flowline and the riser.
- `neqsim.process.equipment.separator.ThreePhaseSeparator` for the inlet separator.

## References

- Sawaryn, S. J., and Thorogood, J. L. (2005). A Compendium of Directional Calculations Based on the Minimum Curvature Method. SPE Drilling & Completion, 20(1), 24-36.
- `neqsim-subsea-3d-illustration`: meshes, renderer, labels and exports.
- `neqsim-engineering-3d-illustration`: separator geometry.
- `neqsim-well-trajectory-anticollision`: well path.
