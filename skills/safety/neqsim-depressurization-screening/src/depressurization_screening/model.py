from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from importlib.util import find_spec
from math import expm1, isfinite, log


@dataclass(frozen=True)
class DepressurizationResult:
    blowdown_time_indicator: float
    estimated_blowdown_time_min: float
    estimated_min_temperature_C: float
    low_temperature_flag: bool
    depressurization_warning: str
    neqsim_available: bool
    assumptions: tuple[str, ...]


class DepressurizationModel:
    """Screen a gas vessel with an initial choked flow or a specified average rate."""

    def __init__(
        self,
        target_time_minutes: float = 15.0,
        isentropic_exponent: float = 1.3,
    ) -> None:
        self._require_positive("target_time_minutes", target_time_minutes)
        self._require_finite("isentropic_exponent", isentropic_exponent)
        if isentropic_exponent <= 1.0:
            raise ValueError("isentropic_exponent must be greater than 1.0")
        self.target_time_minutes = target_time_minutes
        self.isentropic_exponent = isentropic_exponent

    def evaluate(
        self,
        *,
        initial_pressure: float,
        target_pressure: float,
        inventory: float,
        vent_mass_rate: float,
        relieving_temperature: float,
        mdmt: float = -20.0,
        rate_basis: str = "initial",
        composition: Mapping[str, float] | None = None,
    ) -> DepressurizationResult:
        self._require_positive("initial_pressure", initial_pressure)
        self._require_positive("target_pressure", target_pressure)
        self._require_positive("inventory", inventory)
        self._require_positive("vent_mass_rate", vent_mass_rate)
        self._require_finite("relieving_temperature", relieving_temperature)
        self._require_finite("mdmt", mdmt)
        if target_pressure >= initial_pressure:
            raise ValueError("target_pressure must be below initial_pressure")

        if relieving_temperature <= -273.15:
            raise ValueError("relieving_temperature must be above absolute zero")
        k = self.isentropic_exponent
        log_ratio = log(initial_pressure / target_pressure)
        minutes = 60.0 * inventory / vent_mass_rate
        if rate_basis == "initial":
            # Integrate the choked mass flux proportional to P / sqrt(T).
            time_min = minutes * 2.0 * expm1(log_ratio * (k - 1) / (2 * k)) / (k - 1)
            basis = "Initial rate through a fixed orifice, choked throughout."
        elif rate_basis == "average":
            # In the same rigid adiabatic vessel, m/m0 = (P/P0)**(1/k).
            time_min = minutes * -expm1(-log_ratio / k)
            basis = "Average rate over the full interval to target pressure."
        else:
            raise ValueError("rate_basis must be 'initial' or 'average'")
        indicator = time_min / self.target_time_minutes
        liquid = False
        if composition is None:
            end_c = (relieving_temperature + 273.15) * (
                target_pressure / initial_pressure
            ) ** ((k - 1) / k) - 273.15
            method = (
                "Ideal gas estimate. Methane and nitrogen were up to 30 C colder "
                "in the example cases. This is not a bound for other conditions."
            )
        else:
            end_c, liquid = self._flash_temperature(
                composition, relieving_temperature, initial_pressure, target_pressure
            )
            method = (
                "NeqSim SRK isentropic endpoint. Vessel wall temperature is unknown."
            )
        low = end_c <= mdmt
        warning = self._warning(indicator, low)
        if liquid:
            warning = "high"
            method += " Non-gas phase detected. Discard the gas-only time estimate."
        elif composition is None and end_c <= mdmt + 30.0 and warning == "ok":
            warning = "watch"

        return DepressurizationResult(
            blowdown_time_indicator=round(indicator, 4),
            estimated_blowdown_time_min=round(time_min, 2),
            estimated_min_temperature_C=round(end_c, 2),
            low_temperature_flag=low,
            depressurization_warning=warning,
            neqsim_available=find_spec("neqsim") is not None,
            assumptions=(
                "Educational screening only. Confirm with a transient vessel model.",
                basis,
                (
                    "Time assumes an insulated ideal gas with constant k. Liquid, "
                    "condensation and flashing invalidate this time estimate."
                ),
                method,
            ),
        )

    @staticmethod
    def _flash_temperature(
        composition: Mapping[str, float],
        start_c: float,
        start_bar: float,
        end_bar: float,
    ) -> tuple[float, bool]:
        """Return the SRK endpoint in C and flag non-gas states at either end."""
        if (
            not composition
            or any(
                not name.strip() or not isfinite(x) or x < 0
                for name, x in composition.items()
            )
            or abs(sum(composition.values()) - 1.0) > 1e-8
        ):
            raise ValueError("composition must contain mole fractions summing to one")
        from neqsim import jneqsim

        fluid = jneqsim.thermo.system.SystemSrkEos(start_c + 273.15, start_bar)
        for name, fraction in composition.items():
            if fraction > 0:
                fluid.addComponent(name, float(fraction))
        fluid.setMixingRule(2)
        ops = jneqsim.thermodynamicoperations.ThermodynamicOperations(fluid)
        ops.TPflash()
        fluid.init(3)
        gas_start = fluid.getNumberOfPhases() == 1 and fluid.hasPhaseType("gas")
        entropy = fluid.getEntropy()
        fluid.setPressure(end_bar)
        ops.PSflash(entropy)
        fluid.init(3)
        residual = fluid.getEntropy() - entropy
        temperature = fluid.getTemperature()
        if not (
            isfinite(temperature)
            and temperature > 0
            and isfinite(residual)
            and abs(residual) <= 1e-6 * max(1.0, abs(entropy))
        ):
            raise ValueError("NeqSim PS flash failed the endpoint or entropy check")
        gas_end = fluid.getNumberOfPhases() == 1 and fluid.hasPhaseType("gas")
        return temperature - 273.15, not (gas_start and gas_end)

    @staticmethod
    def _warning(blowdown_time_indicator: float, low_temperature_flag: bool) -> str:
        if blowdown_time_indicator > 1.0 or low_temperature_flag:
            return "high"
        if blowdown_time_indicator > 0.75:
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
