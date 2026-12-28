"""Partition a synthetic two-area ProcessModel and print its interface register."""

import json

from process_plant_3d_design import partition


def build():
    """A lean synthetic gas: inlet separation in one area, compression in another."""
    from neqsim import jneqsim

    process = jneqsim.process
    fluid = jneqsim.thermo.system.SystemSrkEos(303.15, 60.0)
    for name, moles in [
        ("methane", 0.85),
        ("propane", 0.08),
        ("n-heptane", 0.05),
        ("water", 0.02),
    ]:
        fluid.addComponent(name, moles)
    fluid.setMixingRule(2)
    fluid.setMultiPhaseCheck(True)

    feed = process.equipment.stream.Stream("feed", fluid)
    feed.setFlowRate(100000.0, "kg/hr")
    separator = process.equipment.separator.ThreePhaseSeparator("V-101", feed)
    separation = process.processmodel.ProcessSystem()
    separation.add(feed)
    separation.add(separator)

    compressor = process.equipment.compressor.Compressor(
        "K-101", separator.getGasOutStream()
    )
    compressor.setOutletPressure(100.0)
    cooler = process.equipment.heatexchanger.Cooler(
        "E-102", compressor.getOutletStream()
    )
    cooler.setOutTemperature(303.15)
    compression = process.processmodel.ProcessSystem()
    compression.add(compressor)
    compression.add(cooler)

    model = process.processmodel.ProcessModel()
    model.add("Separation", separation)
    model.add("Compression", compression)
    model.run()
    return model


if __name__ == "__main__":
    plan = partition(build(), velocity_m_s={"gas": 15.0, "liquid": 3.0})
    print(json.dumps(plan, indent=2))
