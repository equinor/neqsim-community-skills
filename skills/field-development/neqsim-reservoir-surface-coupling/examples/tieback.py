"""Synthetic three-well replay. Use a prepared NeqSim Python environment."""

import json

from neqsim import jneqsim as j
from reservoir_surface_coupling.tieback import solve_tieback, sweep


def fluid(z):
    """Create a synthetic SRK fluid for the screening case."""
    f = j.thermo.system.SystemSrkEos(340.0, 100.0)
    for k, v in z.items():
        f.addComponent(k, float(v))
    f.setMixingRule("classic")
    f.setMultiPhaseCheck(True)
    return f


g = {"methane": 0.9, "ethane": 0.1}
o = {"n-heptane": 0.35, "nC10": 0.65}
factory = (
    j.process.fielddevelopment.reservoir.RecombinationFluidFactory(
        fluid({**g, **o, "water": 1.0}), fluid(g), fluid(o)
    )
    .setRateBasis("OIL")
    .setWaterRatioType("WCT")
    .setGasRatioType("GOR")
)

spec = {
    "wells": [
        {"name": f"W{i}", "oil_Sm3_d": 800, "gor": 150, "cut": c}
        for i, c in enumerate([0.2, 0.4, 0.6])
    ],
    "length_m": 4100,
    "diameter_m": 0.25,
    "face_elevations_m": [-300.0] * 9 + [-150.0, 0.0],
    "wellhead_bara": 100,
    "wellhead_C": 80,
    "ambient_C": 4,
    "hydrate_C": 18,
    "wax_C": 32,
    "u_W_m2K": 5,
    "hp_bara": 35,
    "lp_bara": 5,
    "injection_bara": 100,
    "pump_efficiency": 0.75,
    "compressor_efficiency": 0.8,
    "discharge_limit_C": 160,
}
base = solve_tieback(j, factory, spec)
assert base["suction_review"] and base["hot_discharge"]
assert abs(base["mass_residual_kg_hr"]) < 1e-4
assert base["cooldown"]["state"] == "finite"
rows = list(sweep(j, factory, spec, [0.8, 1.0], [0.2, 0.6], [2.0, 10.0]))
assert len(rows) == 8 and all(row["status"] == "evaluated" for row in rows)
print(json.dumps({"base": base, "cases": rows}, allow_nan=False))
