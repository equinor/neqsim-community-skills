"""Reservoir-simulator <-> surface-network coupling loop.

A reservoir simulator (OPM Flow or Eclipse, driven by a reservoir workflow agent) and a NeqSim surface model
(wells, flowlines, network, host process) solve one production problem by exchanging two documents per iteration:

* ``surface_constraints.json`` (surface -> reservoir): per-year, per-well THP limit, lift gas (ALQ), oil-rate target
  and the VFP table the wells must use.
* ``reservoir_profile.json`` (reservoir -> surface): per-year rates, water cut, GOR, pressures and the active well
  control mode, simulated under those constraints.

The loop stops when two successive reservoir profiles agree. Downstream surface calculations read only the
converged profile through :func:`load_profile`, which has no fallback.
"""

from .contract import (
    CONSTRAINTS_SCHEMA,
    PROFILE_SCHEMA,
    validate_profile,
    validate_surface_constraints,
)
from .loop import CouplingLoop, ProfileMissingError, load_profile, relax_constraints

__all__ = [
    "CONSTRAINTS_SCHEMA",
    "PROFILE_SCHEMA",
    "CouplingLoop",
    "ProfileMissingError",
    "load_profile",
    "relax_constraints",
    "validate_profile",
    "validate_surface_constraints",
]
