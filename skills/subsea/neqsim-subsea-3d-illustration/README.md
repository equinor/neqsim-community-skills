# Subsea 3D Illustration

Deterministic 3D illustrations of subsea production systems for reports and presentations.

Describe the field as data (trees, manifolds, templates, PLETs, jumpers, flowlines, risers, umbilicals, an FPSO or platform) and get a labelled field overview, true-scale drill-centre views, annotated equipment close-ups with a design-data panel, an offline interactive viewer, a glTF model and a manifest with a PASS / WARN / FAIL quality verdict for every picture. Rendering is a NumPy software renderer: no GPU, no display, no network, same pixels every time.

![Field overview](docs/field_overview.png)

![Christmas tree close-up](docs/tree_close_up.png)

Both pictures were written by `examples/subsea_field_illustration_set.py` at 1200 x 750 pixels.

## Install

```bash
python -m pip install -e "skills/subsea/neqsim-subsea-3d-illustration[plot]"
```

NumPy is the only hard dependency. Matplotlib (the `plot` extra) is needed for labels, legends and captions.

## Run Examples

```bash
python skills/subsea/neqsim-subsea-3d-illustration/examples/subsea_field_illustration_set.py
python skills/subsea/neqsim-subsea-3d-illustration/examples/layout_to_3d.py
```

Both write their pictures to `skills/subsea/neqsim-subsea-3d-illustration/examples/output/`. A full-size picture takes about 10 to 20 seconds; pass `--draft` for a quick half-size run.

## Run Tests

```bash
python -m pytest skills/subsea/neqsim-subsea-3d-illustration/tests
```

## Public Scope

For jumpers, `rise_m` controls the crown height. The low run and sag use the
hub clearance above the seabed. Scene generation samples the centre line
against its terrain and names any jumper it cannot route above the seabed
within the chosen crown height.

Equipment shapes are generic and representative. The skill contains no vendor geometry, field layouts or company data; coordinates and sizes must be public or synthetic. The pictures are illustrations only: they are not engineering drawings and prove no clearances. Engineering numbers shown on them must come from validated NeqSim calculations and qualified review.

## NeqSim design example

[Size and illustrate a four-well tie-back](examples/subsea-equipment-design/README.md) using the installed NeqSim package.
