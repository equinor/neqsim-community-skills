"""Pure-Python conversion of a UniSim extraction (devtools/unisim_reader UniSimModel.to_dict()) into design-point
records for the NeqSim bridge (bridge.build_process). No JVM needed."""

import re

TAG = re.compile(r"^(\d{2})-?([A-Z]{2})(\d{3,4})")


def kind_of(op_type, tag):
    """Map a UniSim operation type and NORSOK-style tag to a bridge kind (None = not equipment)."""
    m = TAG.match(tag or "")
    code = m.group(2) if m else ""
    if op_type == "flashtank":
        return "scrubber" if code in ("VG", "VD") else "separator"
    return {
        "sep3op": "separator3",
        "compressor": "compressor",
        "pumpop": "pump",
        "coolerop": "coolerop",
        "heaterop": "heaterop",
        "heatexop": "heatexop",
    }.get(op_type)


def _walk(fs, path=""):
    p = path + "/" + fs["name"]
    yield fs, p
    for s in fs.get("sub_flowsheets", []):
        yield from _walk(s, p)


def records_from_unisim_dict(model, skip_flowsheets=(), tag_pattern=TAG):
    """Return (records, skipped, package) from an extracted UniSim model dict.

    Only operations whose name matches ``tag_pattern`` are kept. The fluid package is the one that covers most stream
    compositions. Feeds are the solved UniSim feed streams; outlet pressure/temperature come from the first product.
    """
    comps = [
        set(s["composition"])
        for fs, _ in _walk(model["flowsheet"])
        for s in fs["material_streams"]
        if s.get("composition")
    ]
    pkg = max(
        model["fluid_packages"],
        key=lambda p: sum(
            1 for c in comps if c <= {x["name"] for x in p["components"]}
        ),
    )
    names = {c["name"] for c in pkg["components"]}
    recs, skipped = [], []
    for fs, path in _walk(model["flowsheet"]):
        if path.startswith(tuple(skip_flowsheets)):
            continue
        st = {s["name"]: s for s in fs["material_streams"]}
        for o in fs["operations"]:
            t = o["type_name"].lower()
            tag = o["name"].strip()
            k = kind_of(t, tag)
            if k is None or not tag_pattern.match(tag):
                continue
            feeds_raw = [st.get(n) for n in o["feeds"]]
            prods = [st.get(n) for n in o["products"]]
            if t == "heatexop":
                feeds_raw, prods = feeds_raw[:1], prods[:1]
            feeds = [
                {
                    "composition": s["composition"],
                    "T_C": s["temperature_C"],
                    "P_bara": s["pressure_bara"],
                    "mass_kgh": s["mass_flow_kgh"],
                }
                for s in feeds_raw
                if s
                and s.get("composition")
                and s.get("mass_flow_kgh")
                and s.get("temperature_C") is not None
                and set(s["composition"]) <= names
            ]
            if not feeds:
                skipped.append(f"{tag}: no solved feed in package {pkg['name']}")
                continue
            pr = o.get("properties", {})
            rec = {
                "tag": tag,
                "kind": k,
                "feeds": feeds,
                "ref": {"unisim_type": t, "flowsheet": path},
            }
            p0 = prods[0] if prods and prods[0] else None
            if k in ("compressor", "pump"):
                if not p0 or p0.get("pressure_bara") is None:
                    skipped.append(f"{tag}: no outlet pressure")
                    continue
                rec["P_out_bara"] = p0["pressure_bara"]
                eff = pr.get("adiabatic_efficiency")
                rec["eta"] = eff / 100.0 if eff and eff > 1 else (eff or 0.75)
                rec["ref"]["unisim_power_kW"] = pr.get("power_kW")
            elif k in ("coolerop", "heaterop", "heatexop"):
                if not p0 or p0.get("temperature_C") is None:
                    skipped.append(f"{tag}: no outlet temperature")
                    continue
                rec["kind"] = (
                    "cooler" if p0["temperature_C"] < feeds[0]["T_C"] else "heater"
                )
                rec["T_out_C"] = p0["temperature_C"]
                rec["P_out_bara"] = p0["pressure_bara"]
                rec["ref"]["unisim_duty_kW"] = pr.get("duty_kW")
            recs.append(rec)
    return recs, skipped, pkg
