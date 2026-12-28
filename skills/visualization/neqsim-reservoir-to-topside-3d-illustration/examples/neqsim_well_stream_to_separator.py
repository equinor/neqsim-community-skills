"""Solve a synthetic well stream with NeqSim and draw it from the reservoir to the separator.

The chain is reservoir, inflow, tubing, choke, flowline with riser, and inlet separator. The
reservoir pressure, the separator pressure and the rate are given. The choke outlet pressure is
solved so that the stream arrives at separator pressure.

    python neqsim_well_stream_to_separator.py [--out FOLDER] [--stored]

``--stored`` draws the results file in ``data`` and does not need NeqSim or Java. All inputs are
invented.
"""

from __future__ import annotations

import argparse
import json
import logging
import math
from importlib.metadata import version
from pathlib import Path

from reservoir_to_topside_3d import illustration_set, load_results, read_results
from reservoir_to_topside_3d.results import SCHEMA

HERE = Path(__file__).resolve().parent
SYSTEM_FILE = HERE / "data" / "gas_condensate_system.json"
RESULTS_FILE = HERE / "data" / "gas_condensate_results.json"
logger = logging.getLogger("well_stream")

RESERVOIR = {"pressure_bara": 380.0, "temperature_C": 120.0}
RATE_MSM3_D = 1.5
PRODUCTIVITY_MSM3_D_BAR2 = 5.0e-5
TUBING_DIAMETER_M = 0.1243
PIPE_DIAMETER_M = 0.254
FLOWLINE_M, RISER_M = 8000.0, 330.0
FLOWLINE_CELLS, RISER_CELLS = 20, 10
SEA_C = 5.0
SEPARATOR_BARA = 70.0
#: Mole fractions of the whole well stream, water included.
COMPOSITION = {
    "nitrogen": 0.6,
    "CO2": 2.5,
    "methane": 74.0,
    "ethane": 7.5,
    "propane": 4.0,
    "i-butane": 0.8,
    "n-butane": 1.6,
    "n-pentane": 1.3,
    "n-hexane": 1.2,
    "n-heptane": 1.8,
    "n-octane": 1.5,
    "nC10": 1.2,
    "water": 2.0,
}


def _state(stream) -> dict[str, float]:
    return {
        "pressure_bara": float(stream.getPressure("bara")),
        "temperature_C": float(stream.getTemperature("C")),
    }


def _component_flows(stream) -> dict[str, float]:
    """Moles per second of every component, summed over the phases."""
    fluid = stream.getFluid()
    total = float(fluid.getTotalNumberOfMoles())
    return {
        str(fluid.getComponent(i).getComponentName()): total
        * float(fluid.getComponent(i).getz())
        for i in range(fluid.getNumberOfComponents())
    }


class WellStream:
    """The NeqSim units of the chain."""

    def __init__(self, survey_md: float, vertical_m: float):
        import jpype
        from neqsim import jneqsim

        self.java = jpype.JClass
        self.neqsim = jneqsim
        self.md, self.vertical = survey_md, vertical_m

    def _new(self, name: str, *arguments):
        return self.java("neqsim.process.equipment." + name)(*arguments)

    def upstream(self):
        """Reservoir stream, inflow and tubing. They do not depend on the choke."""
        fluid = self.neqsim.thermo.system.SystemSrkEos(
            273.15 + RESERVOIR["temperature_C"], RESERVOIR["pressure_bara"]
        )
        for name, amount in COMPOSITION.items():
            fluid.addComponent(name, amount)
        fluid.setMixingRule(2)
        fluid.setMultiPhaseCheck(True)
        self.feed = self._new("stream.Stream", "Reservoir", fluid)
        self.feed.setFlowRate(RATE_MSM3_D, "MSm3/day")
        self.feed.run()
        self.inflow = self._new("reservoir.WellFlow", "Inflow")
        self.inflow.setInletStream(self.feed)
        self.inflow.setWellProductionIndex(PRODUCTIVITY_MSM3_D_BAR2)
        self.inflow.solveFlowFromOutletPressure(False)
        self.inflow.run()
        self.tubing = self._new(
            "reservoir.TubingPerformance", "Tubing", self.inflow.getOutletStream()
        )
        models = type(self.tubing)
        self.tubing.setTubingLength(self.md, "m")
        self.tubing.setTubingDiameter(TUBING_DIAMETER_M, "m")
        self.tubing.setWallRoughness(2.5e-5, "m")
        self.tubing.setInclination(math.degrees(math.asin(self.vertical / self.md)))
        self.tubing.setNumberOfSegments(30)
        self.tubing.setPressureDropCorrelation(models.PressureDropCorrelation.GRAY)
        self.tubing.setTemperatureModel(models.TemperatureModel.RAMEY)
        self.tubing.setBottomHoleTemperature(RESERVOIR["temperature_C"], "C")
        # In the RAMEY model this is the ground temperature at the seabed.
        self.tubing.setWellheadTemperature(SEA_C, "C")
        self.tubing.setGeothermalGradient(
            (RESERVOIR["temperature_C"] - SEA_C) / self.md, "K/m"
        )
        self.tubing.setOverallHeatTransferCoefficient(10.0)
        self.tubing.run()

    def downstream(self, choke_outlet_bara: float) -> float:
        """Run choke and pipe, and return the arrival pressure in bara."""
        self.choke = self._new(
            "valve.ThrottlingValve", "Choke", self.tubing.getOutletStream()
        )
        self.choke.setOutletPressure(float(choke_outlet_bara), "bara")
        self.choke.run()
        pipe = self._new(
            "pipeline.TwoFluidPipe", "Flowline and riser", self.choke.getOutletStream()
        )
        rise = RISER_M / RISER_CELLS
        pipe.setLength(FLOWLINE_M + RISER_M)
        pipe.setDiameter(PIPE_DIAMETER_M)
        pipe.setRoughness(4.5e-5)
        pipe.setNumberOfSections(FLOWLINE_CELLS + RISER_CELLS)
        pipe.setSectionLengths(
            [FLOWLINE_M / FLOWLINE_CELLS] * FLOWLINE_CELLS + [rise] * RISER_CELLS
        )
        pipe.setCellFaceElevationProfile(
            [-RISER_M] * (FLOWLINE_CELLS + 1)
            + [-RISER_M + rise * (k + 1) for k in range(RISER_CELLS)]
        )
        pipe.setSurfaceTemperature(SEA_C, "C")
        pipe.setHeatTransferCoefficient(5.0)
        pipe.run()
        if not pipe.isSteadyStateConverged():
            raise RuntimeError("The flowline did not converge")
        self.pipe = pipe
        return _state(pipe.getOutletStream())["pressure_bara"]

    def solve(self) -> None:
        """Find the choke outlet pressure that gives separator pressure on arrival."""
        self.upstream()
        outlet = SEPARATOR_BARA + 15.0
        for _ in range(20):
            miss = self.downstream(outlet) - SEPARATOR_BARA
            if abs(miss) < 0.01:
                return
            # The pipe loss changes little with pressure, so the miss is nearly the correction.
            outlet -= miss
        raise RuntimeError("The choke pressure did not converge")

    def results(self) -> dict:
        """The solved case in the format that the illustration reads."""
        separator = self._new(
            "separator.ThreePhaseSeparator",
            "Inlet separator",
            self.pipe.getOutletStream(),
        )
        separator.run()
        products = [
            separator.getGasOutStream(),
            separator.getOilOutStream(),
            separator.getWaterOutStream(),
        ]
        rates = [float(stream.getFlowRate("kg/sec")) for stream in products]
        feed_rate = float(self.feed.getFlowRate("kg/sec"))
        feed = _component_flows(self.feed)
        product = [_component_flows(stream) for stream in products]
        worst = max(
            abs(sum(p.get(name, 0.0) for p in product) - moles) / moles
            for name, moles in feed.items()
        )
        nodes = {
            "reservoir": _state(self.feed),
            "bottom_hole": _state(self.inflow.getOutletStream()),
            "wellhead": _state(self.tubing.getOutletStream()),
            "after_choke": _state(self.choke.getOutletStream()),
            "separator_inlet": _state(self.pipe.getOutletStream()),
        }
        # The tubing profile is listed from the bottom, the picture counts from the wellhead.
        depth = [float(v) for v in self.tubing.getDepthProfile()]
        well = [
            {
                "md_m": md,
                "pressure_bara": float(pressure),
                "temperature_C": float(temperature) - 273.15,
            }
            for md, pressure, temperature in zip(
                depth,
                self.tubing.getPressureProfile(),
                self.tubing.getTemperatureProfile(),
            )
        ]
        # The pipe reports the middle of each cell. The end points are the streams.
        line = [{"distance_m": 0.0, **nodes["after_choke"]}]
        start = 0.0
        for cell, (pressure, temperature) in enumerate(
            zip(self.pipe.getPressureProfile(), self.pipe.getTemperatureProfile())
        ):
            length = (
                FLOWLINE_M / FLOWLINE_CELLS
                if cell < FLOWLINE_CELLS
                else RISER_M / RISER_CELLS
            )
            line.append(
                {
                    "distance_m": start + 0.5 * length,
                    "pressure_bara": float(pressure) / 1.0e5,
                    "temperature_C": float(temperature) - 273.15,
                }
            )
            start += length
        line.append({"distance_m": start, **nodes["separator_inlet"]})
        return {
            "schema": SCHEMA,
            "case": f"{RATE_MSM3_D:g} MSm³/d",
            "source": f"NeqSim {version('neqsim')}",
            "synthetic": True,
            "converged": True,
            "balances": {
                "mass_relative_error": sum(rates) / feed_rate - 1.0,
                "worst_component_relative_error": worst,
            },
            "nodes": nodes,
            "profiles": {
                "well": {"points": sorted(well, key=lambda point: point["md_m"])},
                "flowline": {"riser_start_m": FLOWLINE_M, "points": line},
            },
            "separator": dict(
                zip(("gas_kg_s", "condensate_kg_s", "water_kg_s"), rates)
            ),
        }


def main() -> int:
    """Solve or read the case, then write the illustration set."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("figures"))
    parser.add_argument("--stored", action="store_true", help="do not run NeqSim")
    options = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    spec = json.loads(SYSTEM_FILE.read_text(encoding="utf-8"))
    if options.stored:
        results = load_results(RESULTS_FILE)
        logger.info("Stored results from %s", results.source)
    else:
        from reservoir_to_topside_3d import well_from_spec

        well = well_from_spec(spec["well"], spec["water_depth_m"])
        vertical = float(well.path[-1, 2] - well.path[0, 2])
        try:
            stream = WellStream(well.total_depth_md, vertical)
        except ImportError as problem:
            parser.exit(
                2, f"{problem}. Install neqsim, or use --stored for stored results.\n"
            )
        stream.solve()
        document = stream.results()
        results = read_results(document)
        options.out.mkdir(parents=True, exist_ok=True)
        (options.out / "results.json").write_text(
            json.dumps(document, indent=1, ensure_ascii=False), encoding="utf-8"
        )
    for node in results.nodes:
        logger.info("%-16s %s", node, results.label(node))
    manifest = illustration_set(spec, results, options.out)
    logger.info("Quality: %s, files in %s", manifest["status"], options.out)
    return 1 if manifest["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
