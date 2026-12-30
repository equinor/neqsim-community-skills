# Four-well tie-back from NeqSim to 3D

Run from the root of the community skills checkout with Python 3.11 or later and Java 17 or later.
The example uses the installed NeqSim Python package. It needs no NeqSim source checkout.
The renderer also works separately with a saved design and the plot extra.

```sh
skill=skills/subsea/neqsim-subsea-3d-illustration
python -m pip install -e "$skill[plot,neqsim]"
python "$skill/examples/subsea-equipment-design/design.py" --out output/tieback
python "$skill/examples/subsea-equipment-design/illustrate.py" --design output/tieback/design.json --out output/tieback/figures --width 1280
```

The synthetic SRK case gathers four 55 t/h wells at 180 bara and 85 °C through
trees, jumpers, a manifold and a PLET. A 4.2 km flowline and a flexible riser
connect to the host in 350 m water depth. The hydraulic model uses Beggs–Brill
for the flowline. The control umbilical is sized separately.

Run the manifold before attaching the export jumper. Its production stream
becomes available on the first run. For every mechanical design call
`calcDesign()` followed by `calculateCostEstimate()`. Check that the manifold
and riser top both carry 220 t/h. With NeqSim 3.31.0 the example gave 159.65 bara
at the riser top. The 260.9 MUSD subtotal covers the 13 listed items and
installation, excluding the rigid flowline. These are screening estimates.

Review `design.json` for inputs, geometry, equipment checks, costs and stream states.
The second script reads that exact file and writes `scene_spec.json`, six PNGs,
`illustrations.json`, an offline HTML viewer and a GLB model. Use `--pictures-only`
to omit the last two. Missing input must be corrected explicitly.
The overview exaggerates equipment sizes. The drill-centre view uses local metres.
Positions, routing, the FPSO and illustrative equipment details are assumed.
A passing picture check does not qualify the mechanical design, cost or clearances.
Review scale, legibility and each warning before sharing a picture.
