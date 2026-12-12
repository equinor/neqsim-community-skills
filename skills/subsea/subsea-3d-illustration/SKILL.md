---
name: neqsim-subsea-3d-illustration
version: "0.1.0"
description: "Deterministic 3D illustrations of subsea production systems: field overviews, true-scale drill-centre views and annotated equipment close-ups rendered from a plain scene specification, with design-data panels, an interactive HTML viewer, glTF/OBJ export and a fail-closed picture quality report. USE WHEN: a task needs a good-looking, reproducible 3D picture of subsea equipment (Christmas trees, manifolds, templates, PLETs, jumpers, flowlines, risers, umbilicals, FPSO or platform) for a report, study or presentation, especially to show NeqSim design results on the equipment they belong to."
last_verified: "2026-12-12"
requires:
  python_packages: [numpy]
  java_packages: []
  env: []
  network: []
---

# Subsea 3D Illustration

Use this skill to turn a subsea layout or a NeqSim equipment design into finished 3D illustrations. A scene is described as plain data (equipment, positions, connecting lines); the skill builds representative 3D geometry, renders it with its own NumPy renderer, adds labels, a legend, a scale statement and an optional design-data panel, and checks the picture objectively. The same input always gives the same pixels, on any machine, with no GPU, no display and no network.

The pictures are illustrations. Equipment shapes are representative, not vendor geometry, and nothing here is an engineering drawing.

## When to Use

- A report, study or presentation needs a 3D picture of a subsea development or of one piece of subsea equipment.
- NeqSim has sized the equipment (`SubseaTree`, `SubseaManifold`, `SubseaJumper`, `PLET`, `FlexiblePipe`, `Umbilical` and their mechanical designs) and the numbers should be shown on a picture of that equipment.
- A plan-view layout from `neqsim-subsea-layout-geometry` or `neqsim-field-layout-import` should be shown in 3D.
- An agent must produce pictures it cannot look at: the quality report gives a PASS / WARN / FAIL verdict from the render buffers.
- A reviewer wants to turn the field around: export the interactive HTML viewer or a glTF model.

Do not use it for P&IDs, PFDs or dimensioned drawings, for georeferenced maps, or to prove clearances.

## Inputs

A scene specification (a `dict`, JSON-compatible):

- `title`, `water_depth_m` (required, metres).
- `equipment`: list of items with `name`, `type`, `x`, `y` (metres, x east, y north), optional `heading_deg`, `group` (items sharing a group form a drill centre), `label`, `facts` (design data for the close-up) and size parameters:

| `type` (aliases) | Size parameters (defaults) | Connection hubs |
| --- | --- | --- |
| `xmas_tree` (`tree`, `well`) | `height_m` 4.2, `footprint_m` 4.0, `tree_type` | `flowline`, `top` |
| `manifold` | `length_m` 12, `width_m` 8, `height_m` 5, `slots` 4, `header_diameter_m` 0.3, `foundation` (`suction_anchor`, `mudmat`, `gravity base`), `protection` | `slot1`..`slotN`, `export`, `export2`, `top` |
| `template` | `length_m` 26, `width_m` 20, `height_m` 11, `slots` 4, `wells` | `slotN`, `export`, `top` |
| `plet`, `plem` (`riser_base`, `tie_in`) | `length_m`, `width_m`, `height_m`, `pipe_diameter_m`, `hubs`, `valve` | `hub`, `hubN`, `pipe`, `top` |
| `booster` (`pump`) | `length_m`, `width_m`, `height_m`, `pumps` | `inlet`, `outlet`, `top` |
| `uta` (`umbilical_termination`) | `length_m`, `width_m`, `height_m` | `umbilical`, `lead`, `top` |
| `fpso` (`host`) | `length_m` 270, `beam_m` 48, `hull_depth_m`, `draft_m`, `mooring_lines` | `turret`, `top` |
| `platform` (`jacket`) | `length_m`, `width_m`, `deck_elevation_m` | `turret`, `top` |

- `lines`: list of items with `type` (`jumper`, `flowline`, `umbilical`, `riser`), `from` and `to` (`"Name.hub"`, `"Name"` or `[x, y]`), optional `name`, `service` (`production`, `gas`, `gas_lift`, `gas_injection`, `water_injection`, `umbilical`, `service`, `export`, `power`), `via` waypoints, `outer_diameter_m`, `label`; jumpers also take `style` (`rigid_m`, `inverted_u`, `flexible`) and `rise_m`; a flowline that ends at a host gets a riser (`riser`: `lazy_wave` or `catenary`).
- `seabed` (optional): `slope_x`, `slope_y`, `relief_m`, `wavelength_m`.
- `facts`, `group_facts` (optional): design data for the overview and for each group view.

All lengths are metres. Design-data values are printed as given, so pass them formatted with units.

## Outputs

- `Scene`: geometry, labels, hubs and the scale factors that were applied.
- `Illustration`: the rendered picture, the composed matplotlib figure, the saved PNG path, the caption and an `IllustrationReport`.
- `IllustrationReport`: `status` (`PASS`, `WARN`, `FAIL`), frame `coverage`, visible pixel count per item, `hidden` items, `off_frame_labels`, `overlapping_labels`, `unplaced_labels`, `hidden_callouts`, `facts_panel_hidden_fraction`, `messages`.
- `illustration_set(...)` writes `01_field_overview.png`, `02_<group>.png`, `03_<type>_<name>.png`, `field_3d.html`, `field_3d.glb` and `illustrations.json` (captions, scale factors, quality reports, overall status).
- Exports: binary glTF 2.0 (`export_glb`), Wavefront OBJ (`export_obj`), self-contained offline WebGL viewer (`export_html`).

## Engineering Method

**Geometry.** Each equipment type is assembled from primitives (boxes, tubes, lofts) in a local frame with named hubs and named component points. Sizes come from the specification, so a manifold that NeqSim sized as 25 x 12 x 6 m is drawn 25 x 12 x 6 m. Lines are swept tubes: rigid jumpers follow an M or inverted-U path between hubs, flowlines follow a smoothed seabed route through the waypoints, risers follow a lazy-wave or catenary shape to the host. The frame is x east, y north, z up, sea level at z = 0.

**Scale.** A field is kilometres wide and a tree is four metres wide, so a true-scale overview shows nothing. The overview therefore enlarges equipment, spreads each drill centre about its own centre and enlarges the host, with factors chosen automatically (`equipment_scale="auto"`) so that items do not overlap. The factors are stored on the scene and written into the caption ("Not to scale: subsea equipment enlarged up to x28; drill-centre spacing x17; host x3.5"). Group views and close-ups are built at true scale and say so. Positions of group centres and line routes are never distorted.

**Rendering.** A z-buffer rasteriser with perspective-correct interpolation, a key light with a two-cascade soft shadow map, ambient occlusion, depth/normal/object outlines and 2x supersampling. Two styles: `diorama` (a cut block of seabed and translucent water on a studio backdrop, for overviews) and `underwater` (distance haze inside the water column, for views near the seabed). `style="auto"` picks by camera position.

**Composition.** Labels are placed with leader lines by a greedy search that avoids other labels, equipment pixels and the design-data panel. Line services have fixed colours and a legend. Component call-outs are only drawn for components that are actually visible in the depth buffer. `best_camera` renders low-resolution probes from eight directions and keeps the one that shows the most components with the least foreground clutter.

**Quality check.** `check_illustration` works on the render buffers, not on a guess: every focus item must cover at least 40 pixels and have its label anchor in the frame (else FAIL), the scene must cover at least 3 % of the frame (else FAIL), equipment must cover a minimum share (else WARN), and label collisions, unplaced labels or a design-data panel that covers equipment give WARN.

## Python Usage Pattern

One call for the standard set:

```python
from subsea_3d_illustration import illustration_set

spec = {
    "title": "Synthetic tie-back",
    "water_depth_m": 350.0,
    "equipment": [
        {"name": "FPSO", "type": "fpso", "x": 0.0, "y": 0.0, "heading_deg": 25.0},
        {
            "name": "Manifold M1",
            "type": "manifold",
            "x": 3200.0,
            "y": 900.0,
            "heading_deg": 200.0,
            "group": "DC1",
            "facts": {"Production header": "10 in, 18.2 mm wall", "Dry weight": "720 t"},
        },
        {
            "name": "Well A1",
            "type": "xmas_tree",
            "x": 3185.0,
            "y": 935.0,
            "heading_deg": -60.0,
            "group": "DC1",
        },
        {
            "name": "PLET",
            "type": "plet",
            "x": 3150.0,
            "y": 895.0,
            "heading_deg": 20.0,
            "group": "DC1",
        },
    ],
    "lines": [
        {"type": "jumper", "from": "Well A1.flowline", "to": "Manifold M1.slot2"},
        {"type": "jumper", "from": "Manifold M1.export", "to": "PLET.hub"},
        {
            "type": "flowline",
            "name": "Production flowline",
            "from": "PLET",
            "to": "FPSO",
            "via": [[2000.0, 700.0]],
            "label": "10 in production flowline",
        },
    ],
    "facts": {"Water depth": "350 m", "Design pressure": "310 bara"},
}

manifest = illustration_set(spec, "figures", facts_title="NeqSim design data")
print(manifest["status"])  # PASS, WARN or FAIL
for figure in manifest["figures"]:
    print(figure["file"], figure["quality"]["status"], figure["caption"])
```

Single pictures and exports:

```python
from subsea_3d_illustration import (
    RenderSettings,
    best_camera,
    build_subsea_scene,
    export_glb,
    export_html,
    illustrate,
)

overview = build_subsea_scene(spec, equipment_scale="auto")
picture = illustrate(
    overview, "overview", save_path="overview.png", settings=RenderSettings(width=1600, height=1000)
)
assert picture.report.status != "FAIL", picture.report.messages

detail = build_subsea_scene(spec, equipment_scale=1.0, only_group="DC1")
camera = best_camera(detail, ["Manifold M1"])
illustrate(
    detail,
    camera,
    focus=["Manifold M1"],
    labels="parts",
    legend=False,
    facts=spec["equipment"][1]["facts"],
    save_path="manifold.png",
)

export_html(overview, "field_3d.html")  # offline, drag to orbit
export_glb(overview, "field_3d.glb")  # Blender, PowerPoint, CAD viewers
```

From a plan-view layout (same node keys as `neqsim-subsea-layout-geometry`):

```python
from subsea_3d_illustration import build_subsea_scene, scene_from_layout

spec = scene_from_layout(nodes, host_name="HOST", flowlines=[("HOST", "MANIFOLD-1")])
scene = build_subsea_scene(spec, equipment_scale="auto")
```

From a NeqSim design: read the sizes from the equipment and its mechanical design and put them in the specification and in `facts`.

```python
tree.initMechanicalDesign()
design = tree.getMechanicalDesign()
design.calcDesign()
design.calculateCostEstimate()
entry = {
    "name": "XT A-1",
    "type": "xmas_tree",
    "x": 3185.0,
    "y": 935.0,
    "group": "DC1",
    "height_m": float(tree.getTreeHeight()),
    "footprint_m": float(tree.getTreeDiameter()),
    "facts": {
        "Production bore": f"{tree.getBoreSizeInches():g} in",
        "Bore wall thickness": f"{design.getBoreWallThickness():.1f} mm",
        "Installed cost": f"{design.getTotalCostUSD() / 1e6:.1f} MUSD",
    },
}
```

A complete worked example (NeqSim design, then the pictures) is `examples/subsea-equipment-design` in the NeqSim repository.

## Making a Good Illustration

1. **Decide what each picture must show** before rendering: the whole system (overview), how a drill centre is arranged (group view), or what one item consists of (close-up). One message per picture.
2. **Use `illustration_set`** unless there is a reason not to. It picks the scales, views and labels that the checks were tuned for.
3. **Put real sizes in the specification.** Defaults are generic; sizes from NeqSim or a datasheet make the picture truthful.
4. **Name things as the report names them.** Labels are the equipment names; use tags the reader will recognise.
5. **Keep the scale statement.** Never crop the caption strip off an overview: it says the picture is not to scale and by how much.
6. **Colour means service.** Do not recolour lines for looks; the legend depends on it.
7. **Read the manifest.** `FAIL` means the picture does not show what it claims: change the view, the focus or the layout and render again. `WARN` needs a look.
8. **Look at the picture** when you can, even on PASS. The checks catch hidden, tiny and off-frame items, not an awkward composition.
9. **Fix the input, not the PNG.** Never retouch a rendered picture; change the specification or the view and regenerate, so the result stays reproducible.
10. **Say what it is.** Captions keep "Illustration only - not an engineering drawing". Do not present these pictures as general arrangement drawings.

## Validation Checklist

- [ ] Every equipment item has finite `x`, `y` in metres and a unique name; `water_depth_m` is positive.
- [ ] Sizes in the specification come from the design (NeqSim or datasheet), not left at defaults without saying so.
- [ ] Every line end names an existing item and hub.
- [ ] The manifest status is `PASS`, or each `WARN` has been looked at and accepted.
- [ ] Overviews carry the "Not to scale" caption with the enlargement factors; close-ups say "true scale".
- [ ] Design-data values carry units and were copied from the calculation, not retyped from memory.
- [ ] The picture has been viewed at least once at full size.
- [ ] The report text does not describe the picture as a drawing or as vendor geometry.

## Common Mistakes

| Symptom | Cause | Fix |
| --- | --- | --- |
| Equipment is invisible specks in the overview | `equipment_scale=1.0` on a kilometre-wide field | Use `equipment_scale="auto"` for overviews; true scale only with `only_group` |
| `FAIL: Not visible: ...` | The item is behind another, outside the frame or too small | Use `best_camera`, change `azimuth_deg`, or give the item its own close-up |
| `ValueError: ... has no hub ...` | Wrong hub name in a line end | Use a hub from the table above; the message lists the available hubs |
| Jumpers cross through a structure | Tree placed on the wrong side of its manifold slot | Place each tree outside the slot it connects to, hub facing the manifold |
| Component call-outs missing | Component hidden from this direction (`hidden_callouts`) | Let `best_camera` choose, or try another azimuth |
| Design-data panel covers the equipment | Too many rows or a tight view | Keep to about eight rows, lower `zoom`, or split the data over two pictures |
| Labels overlap (`WARN`) | Many items in one view | Label a subset (`labels=[...]`) or make a group view |
| Render is slow | 1600 x 1000 with 2x supersampling takes about 10 to 20 s per picture | Use `RenderSettings(width=800, height=500)` for drafts |
| Unlabelled picture and a WARN | matplotlib is not installed | `pip install matplotlib` (the `plot` extra) |

## Limitations

- Representative shapes only: no vendor geometry, no internals beyond the main components, no piping isometrics.
- Not a clearance, installation or interference check, and not a GA drawing. Jumper and riser shapes are schematic curves, not the result of a static or dynamic analysis.
- Seabed relief is a smooth synthetic surface unless slopes are given; it is not bathymetry.
- Overviews are deliberately not to scale; only group views and close-ups are.
- A software renderer: no textures, reflections or caustics. For photo-real marketing images, export the glTF model to a rendering package.
- Text needs matplotlib; rendering, checking and export work with NumPy alone.

## Related NeqSim Functionality

The numbers belong to NeqSim; this skill only draws them.

- `neqsim.process.equipment.subsea.SubseaTree`, `SubseaManifold`, `SubseaJumper`, `PLET`, `PLEM`, `FlexiblePipe`, `Umbilical`, `SubseaBooster` - subsea equipment models with envelope sizes, bores and weights (`getTreeHeight()`, `getStructureLength()`, `getHorizontalSpan()`, `getOverallDiameterMm()` and so on).
- `neqsim.process.mechanicaldesign.subsea.*MechanicalDesign` - wall thickness, test pressure, foundation and cost (`calcDesign()`, `calculateCostEstimate()`, `getTotalCostUSD()`, `toJson()`).
- `neqsim.process.equipment.pipeline.PipeBeggsAndBrills` - flowline pressure and temperature to quote in the design-data panel.
- NeqSim example `examples/subsea-equipment-design` - sizes a four-well tie-back and illustrates it with this skill.
- NeqSim skills `neqsim-subsea-and-wells` and `neqsim-surf-report-drawings` - the engineering and 2D drawing counterparts.

## References

- NeqSim: https://github.com/equinor/neqsim
- NeqSim Community Skills: https://github.com/equinor/neqsim-community-skills
- Related community skills: `neqsim-subsea-layout-geometry` (plan-view map and step-out distances), `neqsim-field-layout-import`, `neqsim-pipe-route-profile`, `neqsim-bathymetry-profile-screening`
- Khronos glTF 2.0 specification (the `.glb` export format).
- ISO 13628 / API 17 series for the terminology of subsea production system components.
