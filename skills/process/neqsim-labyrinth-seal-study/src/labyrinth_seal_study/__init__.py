"""Prepare a stationary NeqSim labyrinth study from one local XML case."""

import math
from pathlib import Path
from xml.etree import ElementTree as ET

_METHODS = {"NEUMANN", "KEARTON", "VERMES", "EGLI", "STODOLA"}
_LENGTHS = {
    "diameter_mm": "shaft_diameter",
    "clearance_mm": "radial_clearance",
    "pitch_mm": "tooth_pitch",
    "height_mm": "tooth_height",
    "tip_width_mm": "tip_width",
}
# Canonical names match NeqSim's src/main/resources/data/COMP.csv.
_NAMES = {
    name.lower(): name
    for name in (
        "methane",
        "ethane",
        "propane",
        "n-butane",
        "i-butane",
        "n-pentane",
        "i-pentane",
        "n-hexane",
        "nitrogen",
        "CO2",
        "water",
        "hydrogen",
    )
}
_NAMES.update(
    {"carbondioxide": "CO2", "isobutane": "i-butane", "isopentane": "i-pentane"}
)


def _fields(node, expected):
    """Reject duplicates, unknown controls, missing fields and mixed content."""
    names = [child.tag for child in node]
    if (
        node.attrib
        or (node.text or "").strip()
        or any((child.tail or "").strip() for child in node)
        or len(names) != len(expected)
        or set(names) != expected
    ):
        raise ValueError(
            f"Expected exactly one of each field in {node.tag}: {sorted(expected)}"
        )
    return {child.tag: child for child in node}


def _text(node):
    value = (node.text or "").strip()
    if node.attrib or len(node) or not value:
        raise ValueError(f"Expected a single value for {node.tag}")
    return value


def _number(value, label):
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"Non-finite {label}")
    return result


def _gas(node):
    gas = _fields(node, {"EquationOfState", "Components"})
    components = gas["Components"]
    if components.attrib or (components.text or "").strip():
        raise ValueError("Expected Component elements")
    amounts = {}
    for item in components:
        if (
            item.tag != "Component"
            or set(item.attrib) != {"name", "mole_percent"}
            or len(item)
            or (item.text or "").strip()
            or (item.tail or "").strip()
        ):
            raise ValueError("Expected Component with name and mole_percent")
        name = _NAMES.get(item.attrib["name"].strip().lower())
        if not name or name in amounts:
            raise ValueError(f"Unknown or duplicate component: {item.attrib['name']}")
        amount = _number(item.attrib["mole_percent"], name)
        if not 0 <= amount <= 100:
            raise ValueError(f"Invalid mole percent for {name}")
        amounts[name] = amount
    total = math.fsum(amounts.values())
    # Allow only the combined rounding error of six-decimal mole percentages.
    if abs(total - 100) > 1e-5:
        raise ValueError(f"Expected 100 mol%, got {total}")
    return (
        _text(gas["EquationOfState"]).upper(),
        total,
        {k: v / total for k, v in amounts.items()},
    )


def _orifice(node):
    if node is None:
        return None
    fields = _fields(node, {"pipe_diameter_mm", "orifice_diameter_mm", "tapping"})
    pipe = _number(_text(fields["pipe_diameter_mm"]), "pipe diameter")
    bore = _number(_text(fields["orifice_diameter_mm"]), "orifice diameter")
    tapping = _text(fields["tapping"])
    if not 0 < bore < pipe or tapping.lower() not in {"flange", "corner", "edge"}:
        raise ValueError("Invalid orifice diameters or tapping")
    return {"pipe_diameter_mm": pipe, "orifice_diameter_mm": bore, "tapping": tapping}


def read_case(path: str | Path, *, reference_bara: float = 1.01325) -> dict:
    """Convert a UTF-8 SealSystemConfiguration into a JSON-compatible handoff.

    Invalid inputs raise ValueError. Any entry in blockers prevents use of the
    stationary Java model. No EOS substitution, simulation or file writes.
    """
    with Path(path).open("rb") as source:
        data = source.read(65537)
    if len(data) > 65536 or b"\x00" in data or b"<!DOCTYPE" in data:
        raise ValueError("Expected UTF-8 XML up to 64 KiB without a DTD")
    try:
        root = ET.fromstring(data.decode("utf-8-sig"))
    except ET.ParseError as exc:
        raise ValueError("Malformed XML") from exc
    if root.tag != "SealSystemConfiguration":
        raise ValueError("Expected SealSystemConfiguration")
    sections = {"GasComposition", "ProcessConditions", "LabyrinthGeometry"}
    if root.find("Orifice") is not None:
        sections.add("Orifice")
    nodes = _fields(root, sections)
    eos, total, fractions = _gas(nodes["GasComposition"])

    conditions = _fields(
        nodes["ProcessConditions"],
        {"inlet_pressure_barg", "outlet_pressure_barg", "inlet_temperature_c"},
    )
    values = {name: _number(_text(node), name) for name, node in conditions.items()}
    ref = _number(reference_bara, "reference_bara")
    inlet = values["inlet_pressure_barg"] + ref
    outlet = values["outlet_pressure_barg"] + ref
    kelvin = values["inlet_temperature_c"] + 273.15
    if ref <= 0 or not 0 < outlet < inlet < math.inf or kelvin <= 0:
        raise ValueError(
            "Require positive reference, inlet > outlet > 0 bara and T > 0 K"
        )

    fields = _fields(
        nodes["LabyrinthGeometry"],
        set(_LENGTHS)
        | {
            "num_teeth",
            "method",
            "rpm",
            "teeth_on",
            "inlet_swirl_ratio",
            "surface_roughness_um",
            "include_windage",
        },
    )
    geom = {key: _text(element) for key, element in fields.items()}
    lengths = {key: _number(geom[tag], tag) / 1000 for tag, key in _LENGTHS.items()}
    teeth = int(geom["num_teeth"])
    if (
        min(lengths.values()) <= 0
        or lengths["tip_width"] >= lengths["tooth_pitch"]
        or not 1 <= teeth <= 1000
    ):
        raise ValueError("Require positive lengths, tip width < pitch and 1–1000 teeth")
    method = geom["method"].upper()
    if method not in _METHODS:
        raise ValueError("Unknown labyrinth method")
    rpm = _number(geom["rpm"], "rpm")
    swirl = _number(geom["inlet_swirl_ratio"], "swirl ratio")
    roughness = _number(geom["surface_roughness_um"], "roughness") * 1e-6
    side = geom["teeth_on"].lower()
    windage = geom["include_windage"].lower()
    if (
        rpm < 0
        or roughness < 0
        or side not in {"stator", "rotor"}
        or windage not in {"true", "false"}
    ):
        raise ValueError("Invalid rotational inputs")

    blockers = []
    if eos not in {"PR", "SRK"}:
        blockers.append(f"Unmapped EOS {eos}. Preserve the requested model.")
    if side != "stator" or rpm or swirl or windage == "true":
        blockers.append(
            "Stationary stator model cannot represent the requested rotation, swirl, windage or tooth location."
        )
    return {
        "reference_bara": ref,
        "inlet_bara": inlet,
        "outlet_bara": outlet,
        "inlet_k": kelvin,
        "eos": eos,
        "source_mol_percent_total": total,
        "mole_fractions": fractions,
        "geometry_m": lengths,
        "num_teeth": teeth,
        "method": method,
        "rotation": {
            "rpm": rpm,
            "inlet_swirl_ratio": swirl,
            "surface_roughness_m": roughness,
            "teeth_on": side,
            "include_windage": windage == "true",
        },
        "orifice": _orifice(nodes.get("Orifice")),
        "blockers": blockers,
    }
