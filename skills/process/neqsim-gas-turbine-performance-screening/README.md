# Gas Turbine Performance Screening

Educational gas-turbine performance screening skill for public examples and agent guidance.

This skill provides a simple Python `GasTurbinePerformanceModel` with placeholder indicators for site-rated shaft power, site heat rate, thermal efficiency, fuel heat input, exhaust mass flow, and exhaust temperature using open ISO 3977 / GL1029 style derate factors. It is intended for learning and workflow scaffolding only.

## Install

```bash
python -m pip install -e skills/process/neqsim-gas-turbine-performance-screening
```

## Run Example

```bash
python skills/process/neqsim-gas-turbine-performance-screening/examples/basic_gas_turbine_performance_screening.py
```

## Run Tests

```bash
python -m pytest skills/process/neqsim-gas-turbine-performance-screening/tests
```

## Exhaust energy balance

The specific flow and temperature inputs describe the ISO reference. A constant
exhaust heat capacity (default 1.10 kJ/kg/K) gives sensible heat above ambient.
The remaining reference fuel energy after shaft power and exhaust is treated as
other heat loss; inconsistent reference values are rejected. The loss fraction
is held constant at site conditions. The site exhaust flow uses fixed inlet
volume and ideal density scaling with temperature, altitude and inlet losses;
the exhaust temperature is obtained from the remaining energy. The result
reports exhaust sensible heat, other heat loss and residual in kW, and identifies
zero-output operation. These are energy-consistent screening estimates, not
OEM performance maps or HRSG design data.

For the reported 42 MW, 9900 kJ/kWh turbine, the original unallocated balance
ranged from -11.33 to +17.02 MW. The new model allocates the remaining losses
explicitly. Ideal inlet density predicts a 22% flow drop from -25 to +45 °C at
constant elevation and inlet loss; the reporter's suggested 10–15% drop would
require a different compressor map or operating assumption.

## Public Scope

The model contains no proprietary vendor performance maps, fuel data, or company specifications. For real calculations, use validated gas-turbine performance methods (ISO 3977, ISO 2314), validated NeqSim power-generation classes, and qualified package review.
