# neqsim-process-plant-3d-design

Method for turning a NeqSim process model into a detailed, modular 3D concept
design, with a default level-of-detail checklist and helpers for module partitioning,
interface and lift-limit checks, the required handoff to the core physical layout
study, and comparison of routed layout alternatives.

```bash
python examples/two_module_plant.py   # needs neqsim
pytest tests
```

The synthetic gas plant in the core layout-study demo provides assumed package
dimensions and a training-only project separation criterion. Use the installed
NeqSim layout command and the same selected Python runtime for the handoff:

```bash
neqsim layout-study --demo onshore --out ./layout-demo --no-cad --quiet > layout-summary.json
python examples/layout_review.py layout-summary.json ALT-01 > layout-review.json
```

Use the actual alternative ID in `layout-summary.json` if it differs. The report
contains the core coordinates, modeled geometry checks and source rules, plus
explicit unqualified principles. Repeat the layout and checks after editing a
plant. The synthetic example does not qualify a real plant or standards clause.

Concept and screening only. See [SKILL.md](SKILL.md).

## Reproduce a layout change

Run from this skill directory with `NEQSIM_DEVTOOLS` set to a trusted NeqSim
source checkout's `devtools` directory containing `layout_routing.py`.

```bash
PYTHONPATH="src:$NEQSIM_DEVTOOLS" python examples/move_compressor.py
```

The example uses the core routing engine on three synthetic boxes. Moving
K-101 by +3 m along plant Y frees space for a shorter bypass. It checks the
connected lines, bypass and restoration of the original layout. All lengths
are screening estimates.
