"""Module partitioning, interface register and completeness gate."""

from __future__ import annotations

import math

#: Level-of-detail items asked of every new plant model. See SKILL.md.
CHECKLIST = (
    "design_basis",
    "module_partition",
    "sized_equipment",
    "layout_review",
    "equipment_internals",
    "process_piping",
    "utility_systems",
    "valves",
    "instruments",
    "safety_system",
    "relief_blowdown_flare",
    "drains_vents",
    "compressor_auxiliaries",
    "electrical_and_control_system",
    "structure_access_escape",
    "supports_vibration",
    "interface_register",
    "equipment_list",
    "cause_and_effect",
    "pfd_and_pid",
    "build_sequence",
    "results_and_utilisation",
    "review",
)

_DN = (25, 40, 50, 80, 100, 150, 200, 250, 300, 350, 400, 450, 500, 600, 700, 800, 900)


def _key(stream):
    """Object identity, which in Java is not the same as ``equals``."""
    try:
        import jpype

        if isinstance(stream, jpype.JObject):
            return int(jpype.JClass("java.lang.System").identityHashCode(stream))
    except ImportError:
        pass
    return id(stream)


def _areas(model):
    if hasattr(model, "getProcessSystemNames"):
        return [
            (str(n), list(model.get(n).getUnitOperations()))
            for n in model.getProcessSystemNames()
        ]
    return [("M1", list(model.getUnitOperations()))]


def _stream_data(stream, velocity_m_s):
    data = {
        "stream": str(stream.getName()),
        "mass_kg_h": float(stream.getFlowRate("kg/hr")),
        "temperature_C": float(stream.getTemperature("C")),
        "pressure_bara": float(stream.getPressure("bara")),
        "actual_m3_h": float(stream.getFlowRate("m3/hr")),
        "phases": int(stream.getFluid().getNumberOfPhases()),
        "suggested_dn": None,
    }
    if velocity_m_s and data["actual_m3_h"] > 0:
        kind = (
            "gas"
            if str(stream.getFluid().getPhase(0).getType()).upper() == "GAS"
            else "liquid"
        )
        velocity = velocity_m_s.get(kind)
        if velocity:
            bore_mm = 1000 * math.sqrt(
                4 * data["actual_m3_h"] / 3600 / (math.pi * velocity)
            )
            data["suggested_dn"] = next((d for d in _DN if d >= bore_mm), None)
    return data


def partition(model, module_of=None, velocity_m_s=None):
    """Split a solved NeqSim model into modules and list what crosses between them.

    Parameters
    ----------
    model : neqsim ProcessModel or ProcessSystem
        Each ``ProcessModel`` area is a module unless ``module_of`` says otherwise.
    module_of : dict, optional
        ``{equipment name: module name}`` overrides, for splitting by fire zone,
        ESD segment, lift weight or transport size.
    velocity_m_s : dict, optional
        ``{"gas": v, "liquid": v}`` screening velocities for a nominal size. The
        caller states them; no default is applied.

    Returns
    -------
    dict with ``modules``, ``interfaces``, ``battery_limits``, ``unconnected_units``
    and ``mass_balance_kg_h``.
    """
    module_of = dict(module_of or {})
    modules, producers, consumers, streams, unconnected = {}, {}, {}, {}, []
    names = set()
    for area, units in _areas(model):
        for unit in units:
            name = str(unit.getName())
            inlets = list(unit.getInletStreams())
            outlets = list(unit.getOutletStreams())
            if not inlets and not outlets:
                if unit.__class__.__name__.split(".")[-1] != "Stream":
                    unconnected.append(name)
                continue
            names.add(name)
            module = module_of.get(name, area)
            modules.setdefault(module, []).append(name)
            for stream in inlets:
                streams[_key(stream)] = stream
                consumers.setdefault(_key(stream), []).append((module, name))
            for stream in outlets:
                streams[_key(stream)] = stream
                producers[_key(stream)] = (module, name)
    unknown = sorted(set(module_of) - names)
    if unknown:
        raise ValueError(
            "module_of names no connected equipment: " + ", ".join(unknown)
        )

    interfaces, limits = [], []
    total_in = total_out = 0.0
    for key, stream in streams.items():
        source = producers.get(key)
        sinks = consumers.get(key, [])
        if source is None:
            data = _stream_data(stream, velocity_m_s)
            total_in += data["mass_kg_h"]
            limits.append(
                {
                    "direction": "in",
                    "module": sinks[0][0],
                    "equipment": sinks[0][1],
                    **data,
                }
            )
        elif not sinks:
            data = _stream_data(stream, velocity_m_s)
            total_out += data["mass_kg_h"]
            limits.append(
                {
                    "direction": "out",
                    "module": source[0],
                    "equipment": source[1],
                    **data,
                }
            )
        else:
            for module, name in sinks:
                if module != source[0]:
                    interfaces.append(
                        {
                            "id": f"IF-{len(interfaces) + 1:03d}",
                            "kind": "process",
                            "from_module": source[0],
                            "from_equipment": source[1],
                            "to_module": module,
                            "to_equipment": name,
                            **_stream_data(stream, velocity_m_s),
                        }
                    )
    return {
        "modules": modules,
        "interfaces": interfaces,
        "battery_limits": limits,
        "unconnected_units": unconnected,
        "mass_balance_kg_h": {
            "in": total_in,
            "out": total_out,
            "residual": total_in - total_out,
        },
    }


def check_module_limits(modules, limits):
    """Compare module mass and envelope with limits the user supplied.

    ``modules`` is ``{name: {"mass_t": .., "length_m": .., ...}}`` and ``limits``
    ``{"mass_t": .., ...}``. A missing value is reported, never assumed to pass.
    """
    if not limits:
        raise ValueError("state the lift and transport limits; none are assumed")
    findings = []
    for name, values in modules.items():
        for quantity, limit in limits.items():
            value = values.get(quantity)
            if value is None or not math.isfinite(value):
                findings.append(
                    {"module": name, "quantity": quantity, "status": "NOT_EVALUATED"}
                )
            else:
                findings.append(
                    {
                        "module": name,
                        "quantity": quantity,
                        "value": value,
                        "limit": limit,
                        "status": "PASS" if value <= limit else "FAIL",
                    }
                )
    return findings


def check_interfaces(register, tolerance_mm=5.0):
    """Check that both sides of every module interface agree.

    Each entry needs an ``id`` and two dicts, ``from_side`` and ``to_side``, with
    ``position_mm`` (plant coordinates, xyz), ``size`` and ``rating``. Utility,
    cable and signal interfaces use the same form. Returns a list of problems.
    """
    problems, seen = [], set()
    for entry in register:
        ident = entry.get("id")
        if not ident or ident in seen:
            problems.append(f"{ident}: missing or repeated id")
        seen.add(ident)
        a, b = entry.get("from_side") or {}, entry.get("to_side") or {}
        for field in ("position_mm", "size", "rating"):
            if a.get(field) is None or b.get(field) is None:
                problems.append(f"{ident}: {field} missing on one side")
            elif field == "position_mm":
                gap = math.dist(a[field], b[field])
                if gap > tolerance_mm:
                    problems.append(f"{ident}: positions differ by {gap:.0f} mm")
            elif a[field] != b[field]:
                problems.append(f"{ident}: {field} differs ({a[field]}, {b[field]})")
    return problems


def completeness(status):
    """Gate a design on every checklist item having an answer.

    ``status`` maps each item to ``"done"``, ``"not_applicable: why"`` or
    ``"missing: why"``. Returns the items left unanswered and the missing ones;
    ``complete`` is true only if both lists are empty.
    """
    unknown = sorted(set(status) - set(CHECKLIST))
    if unknown:
        raise ValueError("unknown checklist items: " + ", ".join(unknown))
    unanswered, missing = [], []
    for item in CHECKLIST:
        value = str(status.get(item, "")).strip()
        head, _, reason = value.partition(":")
        if head == "done":
            continue
        if item == "layout_review" and head == "not_applicable":
            unanswered.append(item)
            continue
        if head in ("not_applicable", "missing") and reason.strip():
            if head == "missing":
                missing.append(item)
            continue
        unanswered.append(item)
    return {
        "unanswered": unanswered,
        "missing": missing,
        "complete": not unanswered and not missing,
    }
