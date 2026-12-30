"""Heat-and-mass-balance -> NeqSim equipment bridge (generic, no plant data).

Turns design-point records (one per equipment item: feed composition, T, P, flow and outlet conditions, as found in a
process simulator H&MB or an equipment summary table) into independent NeqSim unit operations in one ProcessSystem,
runs it, and generates the NeqSim EquipmentList in SIZED mode (no datasheet geometry). This is the "UniSim H&MB ->
NeqSim mechanical design, MEL and cost" workflow of the early-phase study.

Record format (dict):
    tag          equipment tag / unit name (kept as NeqSim unit name, so EquipmentList adopts it)
    kind         separator | separator3 | scrubber | compressor | pump | cooler | heater
    orientation  vertical | horizontal (vessels; default: scrubber vertical, others horizontal)
    feeds        list of {composition: {name: molfrac}, T_C, P_bara, mass_kgh}
    P_out_bara   outlet pressure (rotating, exchangers)
    T_out_C      outlet temperature (exchangers)
    eta          isentropic efficiency of compressors and pumps (0-1)
    n_units      number of identical parallel units represented (record is per unit)
    ref          free dict of reference values carried through to the output (UniSim power, duty ...)

Usage from a script that has started the JVM:
    tmpl = FluidTemplate(e300_path, component_names)
    process, units = build_process(records, tmpl)
    rows = equipment_rows(process, units, variant)
"""

import math

import jpype

JC = jpype.JClass


class FluidTemplate:
    """NeqSim fluid from an E300 file whose component order equals the simulator package order."""

    def __init__(self, e300_path=None, component_names=None, fluid=None):
        if fluid is None:
            fluid = JC("neqsim.thermo.util.readwrite.EclipseFluidReadWrite").read(
                str(e300_path)
            )
        self.base = fluid
        n = fluid.getNumberOfComponents()
        self.names = (
            list(component_names)
            if component_names
            else [
                str(fluid.getPhase(0).getComponent(i).getComponentName())
                for i in range(n)
            ]
        )
        if len(self.names) != n:
            raise ValueError(f"{len(self.names)} names for {n} components")

    def fluid(self, composition):
        """Clone of the template with a molar composition given as {name: fraction}."""
        z = [max(float(composition.get(n, 0.0) or 0.0), 0.0) for n in self.names]
        s = sum(z)
        if s <= 0:
            raise ValueError("composition has no known component")
        z = [max(x / s, 1e-12) for x in z]
        f = self.base.clone()
        f.setMolarComposition(jpype.JArray(jpype.JDouble)(z))
        return f


def _stream(tmpl, name, feed):
    s = JC("neqsim.process.equipment.stream.Stream")(
        name, tmpl.fluid(feed["composition"])
    )
    s.setFlowRate(float(feed["mass_kgh"]), "kg/hr")
    s.setTemperature(float(feed["T_C"]), "C")
    s.setPressure(float(feed["P_bara"]), "bara")
    return s


def build_process(records, tmpl, name="H&MB bridge"):
    """Build one ProcessSystem with an independent unit per record. Returns (process, {tag: unit})."""
    ps = JC("neqsim.process.processmodel.ProcessSystem")(name)
    units = {}
    for r in records:
        feeds = [f for f in r["feeds"] if f.get("mass_kgh") and f["mass_kgh"] > 0]
        if not feeds:
            continue
        streams = [
            _stream(tmpl, f"{r['tag']} feed {i + 1}", f) for i, f in enumerate(feeds)
        ]
        for s in streams:
            ps.add(s)
        inlet = streams[0]
        if len(streams) > 1:
            mixer = JC("neqsim.process.equipment.mixer.Mixer")(f"{r['tag']} feed mixer")
            for s in streams:
                mixer.addStream(s)
            ps.add(mixer)
            inlet = mixer.getOutletStream()
        kind = r["kind"]
        tag = r["tag"]
        if kind in ("separator", "scrubber"):
            u = JC("neqsim.process.equipment.separator.Separator")(tag, inlet)
        elif kind == "separator3":
            u = JC("neqsim.process.equipment.separator.ThreePhaseSeparator")(tag, inlet)
        elif kind == "compressor":
            u = JC("neqsim.process.equipment.compressor.Compressor")(tag, inlet)
            u.setOutletPressure(float(r["P_out_bara"]))
            u.setIsentropicEfficiency(float(r.get("eta") or 0.75))
        elif kind == "pump":
            u = JC("neqsim.process.equipment.pump.Pump")(tag, inlet)
            u.setOutletPressure(float(r["P_out_bara"]))
            u.setIsentropicEfficiency(float(r.get("eta") or 0.75))
        elif kind in ("cooler", "heater"):
            cls = "Cooler" if kind == "cooler" else "Heater"
            u = JC(f"neqsim.process.equipment.heatexchanger.{cls}")(tag, inlet)
            u.setOutTemperature(float(r["T_out_C"]), "C")
            if r.get("P_out_bara"):
                u.setOutPressure(float(r["P_out_bara"]), "bara")
        else:
            raise ValueError(kind)
        if kind in ("separator", "separator3", "scrubber"):
            u.setOrientation(
                r.get("orientation")
                or ("vertical" if kind == "scrubber" else "horizontal")
            )
        ps.add(u)
        units[tag] = u
    ps.run()
    return ps, units


VARIANTS = {
    # early-phase sizing from the H&MB, generic design-pressure rule
    "sized_generic": {"rule": "GENERIC", "factor": None},
    # same, NORSOK P-002 Table 1 design pressure (NCS)
    "sized_norsok": {"rule": "NORSOK_P002", "factor": None},
    # NORSOK + design flow factor on the H&MB rates (design case, not operating case)
    "sized_norsok_design": {"rule": "NORSOK_P002", "factor": 1.10},
}


def _num(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else x


def vessel_k_value(unit, inner_diameter_m):
    """Superficial gas load factor K = Vs sqrt(rho_g/(rho_l - rho_g)) at a vessel inner diameter."""
    try:
        fl = unit.getThermoSystem()
        if (
            not fl.hasPhaseType("gas")
            or inner_diameter_m is None
            or inner_diameter_m <= 0
        ):
            return None
        g = fl.getPhase(fl.getPhaseNumberOfPhase("gas"))
        q = g.getFlowRate("m3/sec")
        rg = g.getDensity("kg/m3")
        rl = None
        for t in ("oil", "aqueous"):
            if fl.hasPhaseType(t):
                d = fl.getPhase(fl.getPhaseNumberOfPhase(t)).getDensity("kg/m3")
                rl = d if rl is None else min(rl, d)
        if rl is None:
            rl = 1000.0
        vs = q / (math.pi * inner_diameter_m**2 / 4.0)
        return vs * math.sqrt(rg / (rl - rg))
    except Exception:  # noqa: BLE001
        return None


def equipment_rows(process, units, variant, plant="", records=None):
    """Generate the EquipmentList (SIZED) for a variant; return one dict per listed item."""
    EL = JC("neqsim.process.costestimation.equipmentlist.EquipmentList")
    cfg = VARIANTS[variant]
    el = EL(process).setPlantName(plant).setProjectName("Early-phase qualification")
    el.setVesselSizeBasis(EL.VesselSizeBasis.SIZED)
    el.setDesignPressureRule(getattr(EL.DesignPressureRule, cfg["rule"]))
    if cfg["factor"] and hasattr(el, "setDesignFlowFactor"):
        el.setDesignFlowFactor(float(cfg["factor"]))
    el.generate()
    recs = {r["tag"]: r for r in (records or [])}
    rows = []
    for i in el.getItems():
        name = str(i.getName())
        u = units.get(name)
        rec = recs.get(name, {})
        idm = _num(i.getInnerDiameterMm())
        row = {
            "variant": variant,
            "tag": name,
            "kind": rec.get("kind", ""),
            "category": str(i.getCategory().name()),
            "neqsim_tag": str(i.getTag()),
            "type_code": str(i.getTypeCode()),
            "orientation": str(i.getOrientation()),
            "equipment_type": str(i.getEquipmentType()),
            "op_P_barg": _num(i.getOperatingPressureBarg()),
            "op_T_max_C": _num(i.getOperatingTemperatureMaxC()),
            "design_P_barg": _num(i.getDesignPressureBarg()),
            "design_T_max_C": _num(i.getDesignTemperatureMaxC()),
            "design_T_min_C": _num(i.getDesignTemperatureMinC()),
            "material": str(i.getMaterial()),
            "ID_mm": idm,
            "TT_mm": _num(i.getLengthMm()),
            "wall_mm": _num(i.getWallThicknessMm()),
            "volume_m3": _num(i.getVolumeM3()),
            "power_kW": _num(i.getPowerKw()),
            "driver_kW": _num(i.getDriverRatingKw()),
            "driver": str(i.getDriver()),
            "duty_kW": _num(i.getDutyKw()),
            "area_m2": _num(i.getAreaM2()),
            "dry_weight_t": _num(i.getDryWeightTonnes()),
            "operating_weight_t": _num(i.getOperatingWeightTonnes()),
            "pec_usd": _num(i.getPurchasedCostEach()),
            "bmc_usd": _num(i.getBareModuleCostEach()),
            "k_value": (
                vessel_k_value(u, idm / 1000.0)
                if (u is not None and idm) and i.getCategory().name() == "VESSEL"
                else None
            ),
            "key_data": str(i.getKeyData()),
            "remarks": "; ".join(str(x) for x in i.getRemarks()),
            "holds": "; ".join(str(x) for x in i.getHolds()),
            "n_units": rec.get("n_units", 1),
        }
        for k, v in (rec.get("ref") or {}).items():
            row["ref_" + k] = v
        rows.append(row)
    return rows, el
