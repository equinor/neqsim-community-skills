from __future__ import annotations

from dataclasses import dataclass
from importlib.util import find_spec
from math import isfinite


@dataclass(frozen=True)
class WaterDewpointResult:
    """Screening estimate and its applicability status.

    When dehydration_warning is "requires-cpa", the ratio and boolean are provisional
    arithmetic comparisons only. Use a validated water-content model for the decision.
    """

    saturated_water_content_lb_mmscf: float
    water_spec_lb_mmscf: float
    spec_ratio: float
    dehydration_required: bool
    dehydration_warning: str
    neqsim_available: bool
    assumptions: tuple[str, ...]
    saturated_water_ppm_mol: float
    saturated_water_mg_sm3: float
    warnings: tuple[str, ...] = ()
    water_spec_mg_sm3: float | None = None
    water_spec_input_unit: str = "lb/MMscf"


class WaterDewpointModel:
    """Saturated water content of sweet natural gas from the Bukacek correlation."""

    # Standard-volume basis: 1e6 scf / 379.49 scf-per-lbmol (60 F, 14.696 psia)
    # multiplied by the molar mass of water (18.015 lb/lbmol): the water content of
    # pure steam, used to convert between lb/MMscf and mole fraction.
    _LB_WATER_PER_MMSCF_SATURATED = 1.0e6 / 379.49 * 18.015
    # Antoine constants for water vapour pressure (Stull), T in deg C, P in mmHg,
    # nominally valid for roughly 1-100 deg C.
    _ANTOINE_A = 8.07131
    _ANTOINE_B = 1730.63
    _ANTOINE_C = 233.426
    _MMHG_PER_PSIA = 51.7149
    # Bukacek: W = A * Psat / P + B, log10(B) = -3083.87 / (459.67 + T_F) + 6.69449.
    _BUKACEK_A = 47484.0
    _BUKACEK_B_SLOPE = -3083.87
    _BUKACEK_B_OFFSET = 6.69449
    # Skill decision guard, based on the lean-gas comparison in Colab issue 964.
    # The broader correlation range alone does not establish specification accuracy.
    _MAX_SPEC_SCREEN_PRESSURE_BARA = 150.0
    _MAX_SPEC_SCREEN_TEMPERATURE_C = 100.0
    _MAX_PRESSURE_BARA = 690.0
    _MAX_TEMPERATURE_C = 238.0
    _MIN_TEMPERATURE_K = 200.0
    _MAX_ACID_GAS_FRACTION = 0.05
    # mg water per Sm3 (15 C, 1.01325 bara) for 1 ppm(mol).
    _MG_SM3_PER_PPM = 18.015 / 23.645
    # Use precisely the same standard states as the existing output conversions.
    MG_SM3_PER_LB_MMSCF = 1e6 * _MG_SM3_PER_PPM / _LB_WATER_PER_MMSCF_SATURATED
    _DEFAULT_WATER_SPEC_LB_MMSCF = 7.0

    def __init__(self, watch_threshold: float = 0.8) -> None:
        if not 0.0 < watch_threshold <= 1.0:
            raise ValueError("watch_threshold must be in the interval (0, 1]")
        self.watch_threshold = watch_threshold

    def evaluate(
        self,
        *,
        pressure: float,
        temperature: float,
        water_spec: float | None = None,
        water_spec_unit: str = "lb/MMscf",
        acid_gas_fraction: float = 0.0,
    ) -> WaterDewpointResult:
        """Compare the saturated water content with a specification.

        Args:
            pressure: pressure in bar absolute.
            temperature: temperature in kelvin.
            water_spec: water specification, default 7 lb/MMscf (in either unit).
            water_spec_unit: "lb/MMscf" (legacy default) or "mg/Sm3".
                Standard states are 60 F and 14.696 psia for scf and
                15 C and 1.01325 bara for Sm3.
            acid_gas_fraction: mole fraction of CO2 plus H2S in the gas.
        """
        self._require_positive("pressure", pressure)
        self._require_positive("temperature", temperature)
        if water_spec_unit not in {"lb/MMscf", "mg/Sm3"}:
            raise ValueError("water_spec_unit must be lb/MMscf or mg/Sm3")
        if water_spec is None:
            water_spec = self._DEFAULT_WATER_SPEC_LB_MMSCF
        else:
            self._require_positive("water_spec", water_spec)
            if water_spec_unit == "mg/Sm3":
                water_spec /= self.MG_SM3_PER_LB_MMSCF
            self._require_positive("water_spec (lb/MMscf)", water_spec)
        if temperature < self._MIN_TEMPERATURE_K:
            raise ValueError(
                f"temperature must be in kelvin; {temperature:g} K is outside the method. "
                "Add 273.15 to a Celsius value."
            )
        self._require_finite("acid_gas_fraction", acid_gas_fraction)
        if not 0.0 <= acid_gas_fraction <= 1.0:
            raise ValueError("acid_gas_fraction must be between 0 and 1")

        # Convert SI inputs to the field units used by the correlation.
        pressure_psia = pressure * 14.5038
        temperature_c = temperature - 273.15

        # Water vapour pressure from the Antoine equation (mmHg -> psia).
        psat_mmhg = 10.0 ** (
            self._ANTOINE_A - self._ANTOINE_B / (self._ANTOINE_C + temperature_c)
        )
        psat_psia = psat_mmhg / self._MMHG_PER_PSIA

        rankine = temperature * 1.8
        real_gas_term = 10.0 ** (
            self._BUKACEK_B_SLOPE / rankine + self._BUKACEK_B_OFFSET
        )
        saturated = min(
            self._BUKACEK_A * psat_psia / pressure_psia + real_gas_term,
            self._LB_WATER_PER_MMSCF_SATURATED,
        )
        ppm = saturated / self._LB_WATER_PER_MMSCF_SATURATED * 1.0e6
        warnings = self._range_warnings(pressure, temperature_c, acid_gas_fraction)
        if (
            water_spec_unit == "lb/MMscf"
            and water_spec > 4 * self._DEFAULT_WATER_SPEC_LB_MMSCF
        ):
            warnings += (
                (
                    f"Confirm water specification units: {water_spec:g} lb/MMscf is "
                    f"{water_spec * self.MG_SM3_PER_LB_MMSCF:.2f} mg/Sm3. "
                    "This exceeds four times the screening default; it is not a contract limit."
                ),
            )

        spec_ratio = saturated / water_spec
        dehydration_required = saturated > water_spec
        warning = self._warning(spec_ratio, dehydration_required)
        if (
            pressure > self._MAX_SPEC_SCREEN_PRESSURE_BARA
            or temperature_c > self._MAX_SPEC_SCREEN_TEMPERATURE_C
        ):
            warning = "requires-cpa"
        elif warnings and warning == "ok":
            # Outside its range the correlation cannot clear a gas.
            warning = "watch"

        return WaterDewpointResult(
            saturated_water_content_lb_mmscf=round(saturated, 4),
            water_spec_lb_mmscf=round(water_spec, 4),
            water_spec_mg_sm3=round(water_spec * self.MG_SM3_PER_LB_MMSCF, 4),
            water_spec_input_unit=water_spec_unit,
            spec_ratio=round(spec_ratio, 4),
            dehydration_required=dehydration_required,
            dehydration_warning=warning,
            neqsim_available=find_spec("neqsim") is not None,
            assumptions=(
                "Educational screening placeholder only.",
                "Saturated water content uses the Bukacek correlation: W = 47484 Psat / P + B.",
                "Water vapour pressure from the Antoine equation (about 1-100 deg C).",
                "Lean-gas comparisons are case-specific; dense gas may have more water than estimated.",
                "No acid-gas, salinity, or hydrate-suppression corrections are included.",
                "Move to validated NeqSim CPA water content and DehydrationTemplate, with qualified review.",
            ),
            saturated_water_ppm_mol=round(ppm, 2),
            saturated_water_mg_sm3=round(ppm * self._MG_SM3_PER_PPM, 2),
            warnings=warnings,
        )

    def _range_warnings(
        self, pressure: float, temperature_c: float, acid_gas_fraction: float
    ) -> tuple[str, ...]:
        warnings = []
        if temperature_c < 0.0:
            warnings.append(
                "Below 0 C the correlation describes supercooled water, not ice or hydrate."
            )
        if temperature_c > self._MAX_SPEC_SCREEN_TEMPERATURE_C:
            warnings.append(
                "Above 100 C the vapour-pressure fit is extrapolated. Use a validated "
                "NeqSim CPA water content before deciding the specification."
            )
        if pressure > self._MAX_SPEC_SCREEN_PRESSURE_BARA:
            warnings.append(
                "Above 150 bara Bukacek can underestimate saturated water content; "
                "the reported lean-gas shortfall grows at higher pressure. Use a "
                "validated NeqSim CPA water content before deciding the specification."
            )
        if temperature_c > self._MAX_TEMPERATURE_C:
            warnings.append("Above the temperature range of the correlation (238 C).")
        if pressure > self._MAX_PRESSURE_BARA or pressure < 1.0:
            warnings.append(
                "Outside the pressure range of the correlation (1-690 bara)."
            )
        if acid_gas_fraction > self._MAX_ACID_GAS_FRACTION:
            warnings.append(
                "CO2 and H2S raise the water content above the sweet-gas value. Use NeqSim CPA."
            )
        return tuple(warnings)

    def _warning(self, spec_ratio: float, dehydration_required: bool) -> str:
        if dehydration_required:
            return "dehydration-required"
        if spec_ratio >= self.watch_threshold:
            return "watch"
        return "ok"

    @staticmethod
    def _require_finite(name: str, value: float) -> None:
        if not isfinite(value):
            raise ValueError(f"{name} must be finite")

    @classmethod
    def _require_positive(cls, name: str, value: float) -> None:
        cls._require_finite(name, value)
        if value <= 0.0:
            raise ValueError(f"{name} must be positive")
