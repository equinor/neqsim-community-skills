from __future__ import annotations

from dataclasses import dataclass
from importlib.util import find_spec
from math import ceil, isfinite, log

_UNIVERSAL_GAS_CONSTANT = 8.314  # J/(mol K)
# Colder than LNG boil-off gas (about 113 K); a lower number is a Celsius value.
_MIN_SUCTION_TEMPERATURE_K = 100.0


@dataclass(frozen=True)
class CompressorPowerResult:
    pressure_ratio: float
    polytropic_head_kj_kg: float
    discharge_temperature_k: float
    gas_power_kw: float
    power_margin_ratio: float | None
    compressor_warning: str
    neqsim_available: bool
    assumptions: tuple[str, ...]
    discharge_temperature_warning: str = "not-assessed"
    stage_ratio_warning: str = "not-assessed"
    minimum_stages_by_ratio: int | None = None
    screening_temperature_limit_k: float | None = None
    screening_stage_ratio_limit: float | None = None


class CompressorPowerModel:
    """Educational polytropic-head compressor power screening placeholder."""

    def __init__(
        self,
        watch_threshold: float = 1.1,
        *,
        screening_temperature_limit_k: float = 423.15,
        screening_stage_ratio_limit: float = 3.5,
    ) -> None:
        self._require_positive("watch_threshold", watch_threshold)
        self.watch_threshold = watch_threshold
        self._require_positive(
            "screening_temperature_limit_k", screening_temperature_limit_k
        )
        if screening_temperature_limit_k < _MIN_SUCTION_TEMPERATURE_K:
            raise ValueError("screening_temperature_limit_k must be in kelvin")
        self._require_finite("screening_stage_ratio_limit", screening_stage_ratio_limit)
        if screening_stage_ratio_limit <= 1.0:
            raise ValueError("screening_stage_ratio_limit must be greater than 1")
        self.screening_temperature_limit_k = screening_temperature_limit_k
        self.screening_stage_ratio_limit = screening_stage_ratio_limit

    def evaluate(
        self,
        *,
        suction_pressure: float,
        discharge_pressure: float,
        suction_temperature: float,
        mass_flow: float,
        molecular_weight: float,
        specific_heat_ratio: float = 1.3,
        compressibility: float = 1.0,
        polytropic_efficiency: float = 0.78,
        rated_power: float | None = None,
    ) -> CompressorPowerResult:
        self._require_positive("suction_pressure", suction_pressure)
        self._require_positive("discharge_pressure", discharge_pressure)
        if discharge_pressure <= suction_pressure:
            raise ValueError("discharge_pressure must be greater than suction_pressure")
        self._require_positive("suction_temperature", suction_temperature)
        if suction_temperature < _MIN_SUCTION_TEMPERATURE_K:
            raise ValueError(
                f"suction_temperature must be in kelvin; {suction_temperature:g} K is "
                "colder than any gas compressor suction. Add 273.15 to a Celsius value."
            )
        self._require_positive("mass_flow", mass_flow)
        self._require_positive("molecular_weight", molecular_weight)
        self._require_finite("specific_heat_ratio", specific_heat_ratio)
        if specific_heat_ratio <= 1.0:
            raise ValueError("specific_heat_ratio must be greater than 1")
        self._require_positive("compressibility", compressibility)
        self._require_fraction("polytropic_efficiency", polytropic_efficiency)
        if rated_power is not None:
            self._require_positive("rated_power", rated_power)

        k = specific_heat_ratio
        pressure_ratio = discharge_pressure / suction_pressure
        exponent = (k - 1.0) / (k * polytropic_efficiency)
        # Specific gas constant in J/(kg K): R_universal / (M in kg/mol).
        specific_r = _UNIVERSAL_GAS_CONSTANT / (molecular_weight / 1000.0)

        head_j_kg = (
            compressibility
            * specific_r
            * suction_temperature
            * (1.0 / exponent)
            * (pressure_ratio**exponent - 1.0)
        )
        discharge_temperature = suction_temperature * pressure_ratio**exponent
        gas_power_kw = mass_flow * head_j_kg / polytropic_efficiency / 1000.0

        if rated_power is not None:
            power_margin_ratio: float | None = rated_power / gas_power_kw
        else:
            power_margin_ratio = None
        warning = self._warning(power_margin_ratio)
        thermal_warning = (
            "above-screening-limit"
            if discharge_temperature > self.screening_temperature_limit_k
            else "within-screening-limit"
        )
        ratio_warning = (
            "above-screening-limit"
            if pressure_ratio > self.screening_stage_ratio_limit
            else "within-screening-limit"
        )
        stages = max(
            1, ceil(log(pressure_ratio) / log(self.screening_stage_ratio_limit))
        )

        return CompressorPowerResult(
            pressure_ratio=round(pressure_ratio, 4),
            polytropic_head_kj_kg=round(head_j_kg / 1000.0, 4),
            discharge_temperature_k=round(discharge_temperature, 3),
            gas_power_kw=round(gas_power_kw, 3),
            power_margin_ratio=(
                None if power_margin_ratio is None else round(power_margin_ratio, 4)
            ),
            compressor_warning=warning,
            discharge_temperature_warning=thermal_warning,
            stage_ratio_warning=ratio_warning,
            minimum_stages_by_ratio=stages,
            screening_temperature_limit_k=self.screening_temperature_limit_k,
            screening_stage_ratio_limit=self.screening_stage_ratio_limit,
            neqsim_available=find_spec("neqsim") is not None,
            assumptions=(
                "Educational screening placeholder only.",
                (
                    f"Illustrative/user-configured flags: discharge {self.screening_temperature_limit_k:g} K, "
                    f"stage pressure ratio {self.screening_stage_ratio_limit:g}. "
                    "These are not vendor or code limits; the stage count is ratio-only, not a design."
                ),
                "Single stage with constant k and Z and an ideal-gas head form.",
                "Polytropic head uses Hp = Z R T1 (n / (n - 1)) [(P2 / P1)^((n-1)/n) - 1].",
                "No intercooling, mechanical losses, surge, or vendor curves are included.",
                "Move to validated NeqSim Compressor with real-gas properties and qualified review.",
            ),
        )

    def _warning(self, power_margin_ratio: float | None) -> str:
        if power_margin_ratio is None:
            return "no-rating"
        if power_margin_ratio < 1.0:
            return "over-rated"
        if power_margin_ratio < self.watch_threshold:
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

    @classmethod
    def _require_fraction(cls, name: str, value: float) -> None:
        cls._require_finite(name, value)
        if value <= 0.0 or value > 1.0:
            raise ValueError(f"{name} must be in the interval (0, 1]")
