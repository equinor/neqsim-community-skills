# NeqSim Reservoir to Topside 3D Illustration

One 3D picture of the whole production system: the reservoir with its layers and fluid contacts, the well, the subsea wellhead, the flowline and riser, and the inlet separator on the platform. Calculated pressures and temperatures are printed at five points, and the pipes are coloured by the solved profile.

![Whole system from the reservoir to the inlet separator](docs/system.png)

![Reservoir with gas, water, the gas-water contact and the well](docs/reservoir.png)

## Try it

From the repository root, with stored results (no NeqSim or Java needed):

```bash
uv run python skills/visualization/neqsim-reservoir-to-topside-3d-illustration/examples/neqsim_well_stream_to_separator.py --stored --out figures
```

Leave out `--stored` to solve the case with NeqSim first (needs `neqsim>=3.32.0` and Java). All inputs are invented.

For your own case, write a system file and a results file and run:

```bash
uv run python -m reservoir_to_topside_3d system.json results.json figures
```

## What you get

| File | Content |
| --- | --- |
| `01_system.png` | The whole chain |
| `02_reservoir.png` | Layers, fluids, contacts and the well through the reservoir |
| `03_wellhead.png`, `04_flowline.png`, `05_topside.png` | The parts one by one |
| `reservoir_to_topside.html` | Offline viewer to turn around, with a button for each view |
| `reservoir_to_topside.glb` | 3D model for PowerPoint, Blender and similar programs |
| `illustrations.json` | Captions, scale factors, printed values, results fingerprint and quality verdicts |

The pictures are illustrations. They are not to scale (each caption gives the factors), and they are not a geological model. See [SKILL.md](SKILL.md) for the inputs, method and limitations.

## Tests

```bash
uv run pytest skills/visualization/neqsim-reservoir-to-topside-3d-illustration
```
