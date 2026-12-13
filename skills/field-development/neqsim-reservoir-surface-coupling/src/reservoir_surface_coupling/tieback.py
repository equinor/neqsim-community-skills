"""Screen a common wellhead tieback with a caller-supplied NeqSim JVM and PVT basis."""

import math
from itertools import product


def _positive(value, field):
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"Expected positive finite {field}")
    return float(value)


def _cooldown(pipe, threshold_c, ambient_c, minimum_c):
    pipe.setHydrateFormationTemperature(float(threshold_c), "C")
    if minimum_c <= threshold_c:
        return {"state": "already_reached", "hours": 0.0}
    if threshold_c <= ambient_c:
        return {"state": "unreachable", "hours": None}
    hours = pipe.calculateColdestSectionHydrateCooldownTime()
    return {"state": "finite", "hours": _positive(hours, "cooldown hours")}


def solve_tieback(
    java, factory, spec, *, rate_factor=1.0, water_cut=None, u_value=None
):
    """Use OIL/WCT/GOR recombination, two pressure stages and a produced-water pump."""
    factory.setRateBasis("OIL").setWaterRatioType("WCT").setGasRatioType("GOR")
    equipment = java.process.equipment
    train = java.process.processmodel.ProcessSystem()
    header = equipment.mixer.Mixer("Well header")
    basis = dict(spec)
    basis["rate_factor"] = _positive(rate_factor, "rate multiplier")
    basis["override_water_cut"] = water_cut
    u = _positive(spec["u_W_m2K"] if u_value is None else u_value, "overall U")
    basis["u_W_m2K"] = u
    hp = _positive(spec["hp_bara"], "HP pressure")
    lp = _positive(spec["lp_bara"], "LP pressure")
    if not spec["wells"] or not spec["wellhead_bara"] > hp > lp:
        raise ValueError("Require wells and descending wellhead, HP and LP pressures")
    if spec["injection_bara"] <= hp:
        raise ValueError("Water pump target must exceed HP separator pressure")
    for key in ("hydrate_C", "wax_C", "ambient_C", "wellhead_C"):
        if not math.isfinite(spec[key]) or spec[key] <= -273.15:
            raise ValueError(f"Invalid {key}")
    names = set()
    feeds = []
    for well in spec["wells"]:
        name = well["name"]
        cut = well["cut"] if water_cut is None else water_cut
        if (
            name in names
            or not 0 <= cut < 1
            or not math.isfinite(well["gor"])
            or well["gor"] < 0
        ):
            raise ValueError(
                "Use unique well names, fractional cuts below one and nonnegative GOR"
            )
        names.add(name)
        rate = _positive(well["oil_Sm3_d"] * rate_factor, "stock-tank oil rate")
        fluid = factory.createWellStream(rate, float(cut), float(well["gor"]), 0.0)
        feed = equipment.stream.Stream(name, fluid)
        feed.setPressure(float(spec["wellhead_bara"]), "bara")
        feed.setTemperature(float(spec["wellhead_C"]), "C")
        train.add(feed)
        header.addStream(feed)
        feeds.append(feed)
    train.add(header)
    pipe = equipment.pipeline.TwoFluidPipe("Tieback", header.getOutletStream())
    pipe.setLength(_positive(spec["length_m"], "length"))
    pipe.setDiameter(_positive(spec["diameter_m"], "diameter"))
    elevations = spec["face_elevations_m"]
    if len(elevations) < 3 or not all(map(math.isfinite, elevations)):
        raise ValueError("Supply at least three finite face elevations")
    pipe.setNumberOfSections(len(elevations) - 1)
    pipe.setCellFaceElevationProfile(elevations)
    pipe.setSurfaceTemperature(float(spec["ambient_C"]), "C")
    pipe.setHeatTransferCoefficient(u)
    train.add(pipe)
    train.run()
    if not pipe.isSteadyStateConverged() or pipe.isSteadyStatePressureFloorLimited():
        raise ValueError(
            "Tieback did not converge to an unrestricted hydraulic profile"
        )
    arrival = pipe.getOutletStream()
    pressure = _positive(arrival.getPressure("bara"), "arrival pressure")
    if pressure < hp:
        raise ValueError(
            f"Tieback arrival {pressure:.3f} bara below HP target {hp:.3f}"
        )

    def stage(tag, inlet, target):
        valve = equipment.valve.ThrottlingValve(tag + " choke", inlet)
        valve.setOutletPressure(target, "bara")
        valve.run()
        vessel = equipment.separator.ThreePhaseSeparator(tag, valve.getOutletStream())
        vessel.run()
        return vessel

    first = stage("HP", arrival, hp)
    second = stage("LP", first.getOilOutStream(), lp)
    compressor = equipment.compressor.Compressor(
        "Recompressor", second.getGasOutStream()
    )
    compressor.setOutletPressure(hp, "bara")
    pump = equipment.pump.Pump("Water injection", first.getWaterOutStream())
    pump.setOutletPressure(float(spec["injection_bara"]), "bara")
    for machine, key in [
        (compressor, "compressor_efficiency"),
        (pump, "pump_efficiency"),
    ]:
        if not 0 < spec[key] <= 1:
            raise ValueError(f"Invalid {key}")
        machine.setIsentropicEfficiency(float(spec[key]))
        if machine.getInletStream().getFlowRate("kg/hr") <= 0:
            raise ValueError(f"No feed to {key}")
        machine.run()
    temperatures = [float(t) - 273.15 for t in pipe.getTemperatureProfile()]
    pressures = [float(p) / 1e5 for p in pipe.getPressureProfile()]
    if not temperatures or len(temperatures) != len(pressures) or min(pressures) <= 0:
        raise ValueError("Invalid section profile")
    cold = min(temperatures)
    outlets = {
        "hp_gas": first.getGasOutStream(),
        "lp_gas": compressor.getOutletStream(),
        "oil": second.getOilOutStream(),
        "hp_water": pump.getOutletStream(),
        "lp_water": second.getWaterOutStream(),
    }
    rates = {key: stream.getFlowRate("kg/hr") for key, stream in outlets.items()}
    total = sum(feed.getFlowRate("kg/hr") for feed in feeds)
    residual = sum(rates.values()) - total
    if abs(residual) > max(1e-6, total * 1e-5):
        raise ValueError(f"Plant mass residual {residual:.6g} kg/hr")
    result = {
        "arrival_bara": pressure,
        "arrival_C": arrival.getTemperature("C"),
        "hydrate_margin_C": cold - spec["hydrate_C"],
        "wax_margin_C": cold - spec["wax_C"],
        "compressor_kW": compressor.getPower("kW"),
        "discharge_C": compressor.getOutletStream().getTemperature("C"),
        "pump_kW": pump.getPower("kW"),
        "mass_residual_kg_hr": residual,
    }
    if not all(
        map(
            math.isfinite,
            [*result.values(), *rates.values(), *temperatures, *pressures],
        )
    ):
        raise ValueError("Nonfinite process result")
    available = pump.getNPSHAvailable()
    required = spec.get("vendor_npshr_m")
    if required is not None:
        _positive(required, "vendor NPSHr")
    margin = (
        available - required
        if required is not None and math.isfinite(available)
        else None
    )
    return {
        **result,
        "npsh_available_m": available if math.isfinite(available) else None,
        "npsh_margin_m": margin,
        "suction_review": margin is None or margin <= 0,
        "converged": True,
        "basis": basis,
        "evidence": "screening, specified wellheads and constant onset temperatures",
        "outlets_kg_hr": rates,
        "section_C": temperatures,
        "section_bara": pressures,
        "cooldown": _cooldown(pipe, spec["hydrate_C"], spec["ambient_C"], cold),
        "hot_discharge": result["discharge_C"] > spec["discharge_limit_C"],
    }


def sweep(java, factory, spec, rate_factors, water_cuts, u_values):
    """Rebuild each independent case and keep errors with their original coordinates."""
    from jpype import JException as java_exception

    for factor, cut, u in product(rate_factors, water_cuts, u_values):
        args = {"rate_factor": factor, "water_cut": cut, "u_value": u}
        try:
            output = solve_tieback(java, factory, spec, **args)
        except (ValueError, RuntimeError, ArithmeticError, java_exception) as exc:
            yield {**args, "status": "failed", "error": str(exc)}
        else:
            yield {**args, "status": "evaluated", "output": output}
