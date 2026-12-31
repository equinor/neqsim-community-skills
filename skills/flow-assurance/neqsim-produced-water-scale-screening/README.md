# produced-water-scale-screening

Public, deterministic produced-water (brine) builder and screening-level scale
evaluation for NeqSim community examples.

This skill turns an ion analysis (or a preset / a single TDS value) into a
normalized produced-water description, performs a charge-balance check, and
emits a **NeqSim-ready ion mapping** that can be fed straight into
`neqsim.thermo.util.ProducedWaterFluidBuilder.createFromIons` to build a real
electrolyte-CPA fluid. It also computes **screening-level** scale saturation
indices (BaSO4, SrSO4, CaSO4, CaCO3), a two-water mixing-incompatibility sweep,
and informational CO2/H2S corrosion flags.

> **Screening only.** The saturation indices use public 25 degC solubility
> products and the Pitzer activity model. Report the risk bands with
> `basis_temperature_c` (25 °C), even when the input water is hotter.
> These indices rank scaling tendency and water-mixing incompatibility.
> Inhibitor sizing and operating limits require a qualified study.
>
> The builder rejects non-finite temperature/pressure, temperature at or below
> absolute zero, and non-positive absolute pressure. Temperatures outside
> -5 to 250 °C receive a plausibility warning (not a liquid-phase boundary
> or a validated model temperature range). Verify the actual liquid state;
> the indices remain composition-only estimates at 25 °C. If a directly
> constructed water has invalid conditions, scale results are unknown and
> corrosion screening is skipped.

Silica is not included in the Python screening or mixing sweep. NeqSim 3.30.0
offers an activity-based silica saturation calculation using independently
qualified H4SiO4 and water activities. See `SKILL.md` for the handoff and its
temperature, pressure and precipitation limitations.

## Install / test

```bash
python -m pip install -e .[test]
pytest -q
```

## Quick start

```python
from produced_water_scale_screening import ProducedWaterBuilder, ScaleScreener

builder = ProducedWaterBuilder()
formation = builder.build(preset="formation_water_high_ba", ph=6.5)
seawater = builder.build(preset="seawater", ph=8.1)

# NeqSim builder input (mole fractions of water + ions):
print(formation.neqsim_components)

# Worst-case scale during seawater injection (Ba/Sr meeting SO4):
for item in ScaleScreener().mixing_incompatibility(formation, seawater):
    print(item.salt, item.worst_saturation_index, item.risk)
```

Run the full demo:

```bash
python examples/scale_screening_demo.py
```

## Hot-water comparison

For temperature-dependent screening, call MCP `runFlowAssurance` with a JSON
`flowAssuranceJson` payload. Set `analysis` to `scalePrediction` and give the
water chemistry as top-level fields. For example, the synthetic brine in
[Colab #944](https://github.com/EvenSol/NeqSim-Colab/issues/944) uses:

```json
{
  "analysis": "scalePrediction",
  "temperature_C": 95.0,
  "pressure_bara": 200.0,
  "calcium_mgL": 2100.0,
  "barium_mgL": 62.0,
  "strontium_mgL": 310.0,
  "iron_mgL": 9.0,
  "magnesium_mgL": 380.0,
  "sodium_mgL": 24500.0,
  "bicarbonate_mgL": 1850.0,
  "sulphate_mgL": 95.0,
  "TDS_mgL": 71000.0,
  "pH": 6.3,
  "CO2PartialPressure_bara": 2.0
}
```

Read the tool's assumptions and quality gate. For this brine, the reported
95 °C MCP indices are about 1.33 for calcite and 0.84 for barite, compared
with 0.86 and 1.50 respectively from the fixed 25 °C Python screen. The size
and direction of those differences depend on the sample and the two activity
models. The comparison supplies no correction factor for another water and
does not qualify coupled precipitation at process conditions.

For the Python builder's ion mapping, keep charge notation such as `Ca++`,
`SO4--` and `HCO3-`. Unrecognized keys are ignored with a warning.

## Contents

| File | Purpose |
| ---- | ------- |
| `src/produced_water_scale_screening/chemistry.py` | Ion data, ionic strength, charge balance |
| `src/produced_water_scale_screening/builder.py` | `ProducedWaterBuilder`, presets, mixing, NeqSim mapping |
| `src/produced_water_scale_screening/scale.py` | `ScaleScreener` — saturation indices, mixing sweep, corrosion flags |
| `examples/scale_screening_demo.py` | End-to-end demo |
| `tests/` | Pytest suite |

See `SKILL.md` for the full method, inputs/outputs, and limitations.
