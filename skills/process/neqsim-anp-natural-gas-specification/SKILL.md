---
name: neqsim-anp-natural-gas-specification
calculation_basis: "screening"
version: "0.1.0"
description: "Screen natural gas against the Brazilian ANP gas specification (RANP 16/2008 annex, revised by RANP 982/2025) per region: Wobbe, calorific value, composition, inerts, CO2, O2, H2S, sulfur, water and hydrocarbon dew point, mercury. USE WHEN: asked whether Brazilian export or sales gas is off-spec, what ANP requires, which parameter fails by how much, which process lever to test, or how to convert 15 C values to the ANP 20 C basis."
last_verified: "2026-12-07"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
tags: [process, gas-quality, specification, anp, brazil, off-spec, wobbe, dew-point]
min_neqsim_version: "3.7.0"
---

# ANP Natural Gas Specification (Brazil)

Deterministic screening of a gas-quality snapshot against the ANP specification
for natural gas sold or transported in Brazil, with margins to each limit and
process levers for every failing parameter. It is the specification layer of an
off-spec gas advisor; the gas properties themselves come from NeqSim.

## When to Use

- "Is this export gas on spec in Brazil, and what does ANP require?"
- Find which parameter is off-spec and by how much, per region.
- Turn a failure into candidate levers (dehydration, dew-point control, CO2 removal, blending) to test in a NeqSim process model.
- Convert values reported at 15 C (Gassco/European basis) to the ANP basis of 20 C.
- Explain the regulatory chain: RANP 16/2008, its amendments and RANP 982/2025.

Load `neqsim-anp-regulatory-framework` for ANP rules outside the gas specification
(measurement, flaring, offshore safety, decommissioning).

## Inputs

- `region`: `N` (Norte), `NE` (Nordeste) or `CO_SE_S` (Centro-Oeste, Sudeste, Sul); Portuguese and English names are accepted. The Campos, Santos and Espirito Santo basins deliver into the Southeast column.
- `measured`: mapping of parameter key to value in the specification unit: `gcv_kj_m3`, `wobbe_kj_m3`, `methane_number`, `methane`, `ethane`, `propane`, `c4_plus`, `oxygen`, `inerts` (or `n2` with `co2`), `co2`, `total_sulfur_mg_m3`, `h2s_mg_m3`, `water_dewpoint_c`, `hc_dewpoint_c`, `mercury_ug_m3`.
- Optional `edition`: `ranp_982_2025_press_confirmed` (default) or `ranp_16_2008_as_amended_to_2020`.

## Outputs

- `summary.overall_status`: `COMPLIANT`, `NON_COMPLIANT` or `NEEDS_DATA`; failed, missing and record-only lists; `annex_verified` flag.
- `results`: per parameter `PASS`, `FAIL`, `NO_DATA` or `RECORD_ONLY` with limit, value, margin (positive is inside the limit) and failure direction.
- `advice`: per failing parameter, the exceedance and candidate process levers.
- `source` and `limitations`: instrument chain, reference conditions and screening caveats.

## Engineering Method

Min, max and band checks on the regional column of the ANP annex. Reference basis for calorific value, Wobbe index and every other limit except the dew points: 293.15 K, 101.325 kPa, dry. Water dew point refers to 1 atm, hydrocarbon dew point to 4.5 MPa. Wobbe index is gross calorific value divided by the square root of relative density.

Annex limits per column (North / Northeast / Centro-Oeste, Sudeste, Sul):

| Parameter | North | Northeast | CO / SE / S |
| --- | --- | --- | --- |
| Gross calorific value, kJ/m3 | 34 000-38 400 | 35 000-43 000 | 35 000-43 000 |
| Wobbe index, kJ/m3 | 40 500-45 000 | 46 500-53 500 | 46 500-53 500 |
| Methane number, min | record | 65 | 65 |
| Methane, mol% min | 68.0 | 85.0 | 85.0 |
| Ethane, mol% max | 12.0 | 12.0 | 12.0 |
| Propane, mol% max | 3.0 | 6.0 | 6.0 |
| Butanes and heavier, mol% max | 1.5 | 3.0 | 3.0 |
| Oxygen, mol% max | 0.8 (0.5 from RANP 982/2025) | 0.5 | 0.5 |
| Inerts N2+CO2, mol% max | 18.0 | 8.0 | 6.0 |
| CO2, mol% max | 3.0 | 3.0 | 3.0 |
| Total sulfur, mg/m3 max | 70 | 70 | 70 |
| H2S, mg/m3 max | 10 | 13 | 10 |
| Water dew point at 1 atm, C max | -39 | -39 | -45 |
| Hydrocarbon dew point at 4.5 MPa, C max | 15 | 15 | 0 |
| Mercury | record | record | record |

Edition status: the 2008 annex (as amended to RANP 828/2020) was transcribed from the consolidated text. RANP 982/2025 (21 May 2025) revises it; its full annex could not be retrieved, so the default edition applies only the changes ANP confirmed in its news item (North oxygen 0.5 mol%, mandatory mercury analysis, daily on-line sampling, special-specification sales to industrial and power consumers, hydrocarbon authorisations). `annex_verified: false` marks this in every result.

## Python Usage Pattern

```python
from anp_natural_gas_specification import AnpGasSpecification, convert_volumetric_basis

spec = AnpGasSpecification()
measured = {
    "gcv_kj_m3": convert_volumetric_basis(41200.0, 15.0, 20.0),  # NeqSim ISO 6976 at 15/15 C
    "wobbe_kj_m3": convert_volumetric_basis(52100.0, 15.0, 20.0),
    "methane": 87.0, "ethane": 8.5, "propane": 2.6, "c4_plus": 0.9,
    "oxygen": 0.05, "n2": 1.0, "co2": 3.4,
    "h2s_mg_m3": 1.0, "total_sulfur_mg_m3": 4.0,
    "water_dewpoint_c": -47.0, "hc_dewpoint_c": -2.0, "mercury_ug_m3": 0.1,
}
result = spec.screen("Sudeste", measured)
result["summary"]["overall_status"]      # NON_COMPLIANT (CO2 3.4 mol% > 3.0)
result["advice"]                          # levers per failing parameter
spec.get_specification("N")               # every North limit with methods and notes
```

## Feeding the Screen from NeqSim

Calculate with the checkout or package NeqSim, never by hand:

- Gross calorific value, relative density and Wobbe: `neqsim.standards.gasquality.Standard_ISO6976` (use the 20 C reference or convert with `convert_volumetric_basis`; combustion-temperature effects on the molar value are not modelled by the converter).
- Water dew point at 1 atm: `Standard_ISO18453` or a CPA water-dew-point flash, then check the result is not NaN or -273.15 K for dry gas.
- Hydrocarbon dew point at 4.5 MPa: phase envelope on the cricondentherm branch (`BestPracticeHydrocarbonDewPoint`).
- For what-if levers (TEG rate, chiller temperature, blending), re-run the process model and re-screen with the same region.

## Validation Checklist

- [ ] Region matches the delivery point (ANP columns are regional, not per field).
- [ ] Values are on the ANP basis (20 C, dry) and in the specification units; dew points referred to 1 atm and 4.5 MPa.
- [ ] `annex_verified` is reported and the limits are checked against the current RANP 982/2025 annex before any decision.
- [ ] Footnote conditions (Urucu gas for vehicles, special authorisations, agreements under art. 2) are treated as review flags, not allowances.
- [ ] Levers are tested in a NeqSim process model; an interacting limit (for example dew point after deeper NGL extraction) is re-screened.

## Common Mistakes

| Symptom | Cause | Fix |
| --- | --- | --- |
| Gas passes by 1.7 % on calorific value in Brazil but fails in Norway | 15 C versus 20 C volume basis | Convert with `convert_volumetric_basis` |
| Water dew point looks compliant at line pressure | Measured at 69 bara, not 1 atm | Convert with ISO 18453 before comparing |
| Hydrocarbon dew point judged at the cricondentherm | The limit is at 4.5 MPa | Read the dew curve at 4.5 MPa |
| North treated with the old oxygen limit | RANP 982/2025 changed it | Use the default edition |
| Methane number shown as FAIL in the North | North is record-only | Keep `RECORD_ONLY` |

## Limitations

- Screening only; no compliance certificate, no replacement for the current published RANP annex and no legal advice.
- The RANP 982/2025 annex text was not retrievable; unconfirmed limits are carried from 2008 (`annex_verified: false`).
- Transition deadlines, special authorisations and bilateral agreements are not modelled.
- No gas property is computed; the ideal-gas basis converter ignores compressibility differences.

## References

- Resolucao ANP 16/2008 (Regulamento Tecnico ANP 2/2008), consolidated: https://www.normasbrasil.com.br/norma/resolucao-16-2008_108978.html
- ANP, "Gas natural: ANP aprova revisao das especificacoes e controles de qualidade" (2025-05-15): https://www.gov.br/anp/pt-br/canais_atendimento/imprensa/noticias-comunicados/gas-natural-anp-aprova-revisao-das-especificacoes-e-controles-de-qualidade
- Resolucao ANP 982/2025 (DOU 2025-05-22): https://www.in.gov.br/en/web/dou/-/resolucao-anp-n-982-de-21-de-maio-de-2025-631036433
- NeqSim: https://github.com/equinor/neqsim
