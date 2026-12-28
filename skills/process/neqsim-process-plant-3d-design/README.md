# neqsim-process-plant-3d-design

Method for turning a NeqSim process model into a detailed, modular 3D concept
design, with a default level-of-detail checklist and helpers for module partitioning,
interface and lift-limit checks, and comparing routed layout alternatives.

```bash
python examples/two_module_plant.py   # needs neqsim
pytest tests
```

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
