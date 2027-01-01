"""Pass an existing NeqSim Java fluid to the Foundation 13 property exporter."""

import math
from pathlib import Path

_KEYS = {"rho", "hs", "Cp", "Cv", "mu", "kappa"}


def _errors(values):
    """Retain the native relative errors and absolute enthalpy error in J/kg."""
    result = {str(key): float(value) for key, value in values.items()}
    if set(result) != _KEYS or any(
        not math.isfinite(v) or v < 0 for v in result.values()
    ):
        raise ValueError("Invalid or incomplete NeqSim table error summary")
    return result


def _java_types():
    """Require a caller-owned JVM. Do not initialize or replace an existing runtime."""
    try:
        import jpype
    except ImportError as exc:
        raise RuntimeError("Load a JPype-backed NeqSim runtime first") from exc
    if not jpype.isJVMStarted():
        raise RuntimeError("Start the NeqSim JVM before exporting tables")
    try:
        exporter = jpype.JClass(
            "neqsim.thermodynamicoperations.propertygenerator.OpenFoamPropertyTable"
        )
    except TypeError as exc:
        raise RuntimeError(
            "This NeqSim runtime lacks OpenFoamPropertyTable. "
            "Use a build containing equinor/neqsim#6890."
        ) from exc
    return exporter, jpype.JClass("java.nio.file.Path")


def export_property_tables(
    fluid,
    case_dir: str | Path,
    *,
    pressure_pa: tuple[float, float, int],
    temperature_k: tuple[float, float, int],
    phase: str | None = None,
    frozen_split: bool = False,
) -> dict[str, dict[str, float]]:
    """Write Foundation 13 material dictionaries using an existing Java SystemInterface.

    Each axis is (lower bound, upper bound, node count). Pressure is absolute.
    Leave phase unset for a single fluid. Supply one case phase name per independent
    stream or set frozen_split to extract all phases at the reference feed state.
    Returns cell-centre error summaries keyed by dictionary filename. Only hs is
    absolute (J/kg). This does not create a mesh, select a solver or run CFD.
    """
    if phase is not None and (not phase or frozen_split):
        raise ValueError("Use a nonempty phase name or frozen_split, never both")
    exporter, java_path = _java_types()
    grid = exporter(*pressure_pa, *temperature_k)
    directory = Path(case_dir).resolve() / "constant"
    target = java_path.of(str(directory))
    if frozen_split:
        results = grid.writeFrozenPhases(fluid, target)
    elif phase is not None:
        results = {phase: grid.writePhase(fluid, target, phase)}
    else:
        results = {"": grid.writeSingle(fluid, target)}
    if not results:
        raise ValueError("No fluid phases were exported")
    summaries = {}
    for name, errors in results.items():
        filename = f"physicalProperties.{name}" if name else "physicalProperties"
        path = directory / filename
        if not path.is_file() or path.stat().st_size == 0:
            raise FileNotFoundError(f"Expected NeqSim dictionary {path}")
        summaries[filename] = _errors(errors)
    return summaries
