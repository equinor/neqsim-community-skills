"""Screen an offshore export-gas snapshot against the ANP specification."""

from anp_natural_gas_specification import AnpGasSpecification, convert_volumetric_basis

# Calorific value and Wobbe from a NeqSim ISO 6976 run at 15 C / 15 C.
gcv_15c = 41200.0
wobbe_15c = 52100.0

measured = {
    "gcv_kj_m3": convert_volumetric_basis(gcv_15c, 15.0, 20.0),
    "wobbe_kj_m3": convert_volumetric_basis(wobbe_15c, 15.0, 20.0),
    "methane": 87.0,
    "ethane": 8.5,
    "propane": 2.6,
    "c4_plus": 0.9,
    "oxygen": 0.05,
    "n2": 1.0,
    "co2": 3.4,
    "h2s_mg_m3": 1.0,
    "total_sulfur_mg_m3": 4.0,
    "water_dewpoint_c": -47.0,
    "hc_dewpoint_c": -2.0,
    "mercury_ug_m3": 0.1,
}

result = AnpGasSpecification().screen("Sudeste", measured)
print(result["summary"]["overall_status"], result["summary"]["failed"])
for item in result["advice"]:
    print(
        item["parameter"], item["direction"], f"{item['exceedance']:.2f} {item['unit']}"
    )
    for lever in item["levers"]:
        print("  -", lever)
