from __future__ import annotations

from dataclasses import dataclass
from importlib.util import find_spec
from math import acos, isfinite, pi, sin, sqrt

VERTICAL = "vertical"
HORIZONTAL = "horizontal"
_DEFAULT_LEVEL_FRACTION = {VERTICAL: 0.3, HORIZONTAL: 0.5}


@dataclass(frozen=True)
class SeparatorResult:
    gas_load_indicator: float | None
    residence_time_indicator: float | None
    capacity_warning: str
    neqsim_available: bool
    assumptions: tuple[str, ...]
    required_diameter_m: float
    max_gas_velocity_m_s: float
    gas_velocity_m_s: float | None
    residence_time_minutes: float | None
    liquid_level_fraction: float
    messages: tuple[str, ...] = ()


class SeparatorModel:
    """Educational Souders-Brown separator screening."""

    def __init__(
        self,
        liquid_holdup_volume: float | None = None,
        target_residence_time_minutes: float = 5.0,
    ) -> None:
        """Set the liquid basis.

        Args:
            liquid_holdup_volume: known liquid volume in m3. ``None`` calculates it
                from the vessel size and the liquid level.
            target_residence_time_minutes: wanted liquid residence time.
        """
        if liquid_holdup_volume is not None:
            self._require_positive("liquid_holdup_volume", liquid_holdup_volume)
        self._require_positive(
            "target_residence_time_minutes", target_residence_time_minutes
        )
        self.liquid_holdup_volume = liquid_holdup_volume
        self.target_residence_time_minutes = target_residence_time_minutes

    def evaluate(
        self,
        *,
        gas_flow: float,
        liquid_flow: float,
        pressure: float,
        temperature: float,
        gas_density: float,
        liquid_density: float,
        inner_diameter: float | None = None,
        length: float | None = None,
        orientation: str = VERTICAL,
        liquid_level_fraction: float | None = None,
        k_factor: float = 0.107,
    ) -> SeparatorResult:
        """Screen one separator.

        Args:
            gas_flow: gas flow at operating conditions in m3/h.
            liquid_flow: liquid flow at operating conditions in m3/h.
            pressure: operating pressure in bar (recorded, not used).
            temperature: operating temperature in C (recorded, not used).
            gas_density: gas density in kg/m3.
            liquid_density: liquid density in kg/m3.
            inner_diameter: vessel inner diameter in m. Without it only the needed
                diameter is returned.
            length: tangent-to-tangent length or height in m, for the liquid volume.
            orientation: ``"vertical"`` or ``"horizontal"``.
            liquid_level_fraction: liquid height over vessel height (vertical) or
                over diameter (horizontal). Default 0.3 and 0.5.
            k_factor: Souders-Brown K in m/s. The default suits a vertical vessel
                with a mesh pad.
        """
        self._require_non_negative("gas_flow", gas_flow)
        self._require_non_negative("liquid_flow", liquid_flow)
        self._require_positive("pressure", pressure)
        self._require_finite("temperature", temperature)
        self._require_positive("gas_density", gas_density)
        self._require_positive("liquid_density", liquid_density)
        if liquid_density <= gas_density:
            raise ValueError("liquid_density must be higher than gas_density")
        self._require_positive("k_factor", k_factor)
        for name, value in (("inner_diameter", inner_diameter), ("length", length)):
            if value is not None:
                self._require_positive(name, value)
        if orientation not in _DEFAULT_LEVEL_FRACTION:
            raise ValueError("orientation must be 'vertical' or 'horizontal'")
        level = (
            _DEFAULT_LEVEL_FRACTION[orientation]
            if liquid_level_fraction is None
            else liquid_level_fraction
        )
        self._require_finite("liquid_level_fraction", level)
        if not 0.0 <= level < 1.0:
            raise ValueError("liquid_level_fraction must be in the interval [0, 1)")

        liquid_share = (
            self._liquid_area_share(level) if orientation == HORIZONTAL else 0
        )
        gas_share = 1.0 - liquid_share
        gas_m3_s = gas_flow / 3600.0
        v_max = k_factor * sqrt((liquid_density - gas_density) / gas_density)
        required_diameter = sqrt(4.0 * gas_m3_s / (pi * v_max * gas_share))

        messages = []
        gas_velocity = gas_load = None
        if inner_diameter is None:
            messages.append(
                "Vessel size not given: no utilization. A vessel of at least "
                f"{required_diameter:.2f} m inner diameter is needed for the gas."
            )
        else:
            gas_velocity = gas_m3_s / (pi * inner_diameter**2 / 4.0 * gas_share)
            gas_load = gas_velocity / v_max

        volume = self.liquid_holdup_volume
        if volume is None and inner_diameter is not None and length is not None:
            share = level if orientation == VERTICAL else liquid_share
            volume = pi * inner_diameter**2 / 4.0 * length * share
        residence = residence_ratio = None
        if liquid_flow == 0.0:
            residence = residence_ratio = float("inf")
        elif volume is not None:
            residence = volume / liquid_flow * 60.0
            residence_ratio = residence / self.target_residence_time_minutes
        elif inner_diameter is not None:
            messages.append("Vessel length not given: liquid residence time unknown.")

        return SeparatorResult(
            gas_load_indicator=self._round(gas_load),
            residence_time_indicator=self._round(residence_ratio),
            capacity_warning=self._capacity_warning(gas_load, residence_ratio),
            neqsim_available=find_spec("neqsim") is not None,
            assumptions=(
                "Educational screening only.",
                (
                    "Gas load is the gas velocity divided by the Souders-Brown limit "
                    f"K * sqrt((rho_l - rho_g) / rho_g) with K = {k_factor:g} m/s."
                ),
                (
                    f"Liquid level fraction is {level:g}; a horizontal vessel uses the "
                    "area above the liquid for gas."
                ),
                "Vessel heads, internals, foam, slugs and droplet size are not included.",
                "Move to validated NeqSim models for real separator calculations.",
            ),
            required_diameter_m=round(required_diameter, 3),
            max_gas_velocity_m_s=round(v_max, 4),
            gas_velocity_m_s=self._round(gas_velocity),
            residence_time_minutes=self._round(residence),
            liquid_level_fraction=level,
            messages=tuple(messages),
        )

    @staticmethod
    def _liquid_area_share(level: float) -> float:
        """Share of a circular cross section below the liquid level."""
        angle = 2.0 * acos(1.0 - 2.0 * level)
        return (angle - sin(angle)) / (2.0 * pi)

    @staticmethod
    def _capacity_warning(gas_load: float | None, residence_ratio: float | None) -> str:
        """Worst known indicator; ``ok`` only when both are known."""
        if (gas_load is not None and gas_load > 1.0) or (
            residence_ratio is not None and residence_ratio < 0.75
        ):
            return "high"
        if gas_load is None or residence_ratio is None:
            return "not-evaluated"
        if gas_load > 0.8 or residence_ratio < 1.0:
            return "watch"
        return "ok"

    @staticmethod
    def _round(value: float | None) -> float | None:
        return None if value is None else round(value, 4)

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
    def _require_non_negative(cls, name: str, value: float) -> None:
        cls._require_finite(name, value)
        if value < 0.0:
            raise ValueError(f"{name} must be non-negative")
