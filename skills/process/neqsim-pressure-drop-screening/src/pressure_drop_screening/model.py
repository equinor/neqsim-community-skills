from __future__ import annotations

from dataclasses import dataclass
from importlib.util import find_spec
from math import isfinite, log10, sqrt

# Above this length one inlet density no longer describes a gas line.
_LONG_LINE_M = 1000.0
# Fluids lighter than this are treated as gas unless the caller says otherwise.
_GAS_DENSITY_LIMIT_KG_M3 = 400.0
_LARGE_DROP_FRACTION = 0.10


@dataclass(frozen=True)
class PressureDropResult:
    reynolds_number: float
    friction_factor: float
    dp_per_100m_bar: float
    dp_total_bar: float | None
    guideline_ratio: float
    pressure_drop_warning: str
    neqsim_available: bool
    assumptions: tuple[str, ...]
    outlet_pressure_bara: float | None = None
    pressure_exhausted_length_m: float | None = None
    messages: tuple[str, ...] = ()


class PressureDropModel:
    """Educational single-phase line pressure-drop screening placeholder."""

    def __init__(
        self,
        watch_threshold: float = 0.8,
        high_threshold: float = 1.0,
    ) -> None:
        self._require_positive("watch_threshold", watch_threshold)
        self._require_positive("high_threshold", high_threshold)
        if watch_threshold >= high_threshold:
            raise ValueError("watch_threshold must be below high_threshold")
        self.watch_threshold = watch_threshold
        self.high_threshold = high_threshold

    def evaluate(
        self,
        *,
        fluid_velocity: float,
        mixture_density: float,
        viscosity: float,
        pipe_inner_diameter: float,
        length: float = 100.0,
        roughness: float = 4.6e-5,
        guideline_bar_per_100m: float = 0.5,
        inlet_pressure: float | None = None,
        required_arrival_pressure: float | None = None,
        compressible: bool | None = None,
    ) -> PressureDropResult:
        """Screen one straight line.

        Args:
            fluid_velocity: velocity at the inlet in m/s.
            mixture_density: density at the inlet in kg/m3.
            viscosity: dynamic viscosity in Pa.s.
            pipe_inner_diameter: inner diameter in m.
            length: line length in m.
            roughness: absolute roughness in m.
            guideline_bar_per_100m: plant-piping gradient limit, used for lines up
                to 1 km only.
            inlet_pressure: inlet pressure in bar absolute. Without it the result
                cannot be checked against the pressure that is available.
            required_arrival_pressure: lowest acceptable outlet pressure in bar
                absolute. Needs ``inlet_pressure``.
            compressible: ``True`` for gas, ``False`` for liquid. ``None`` decides
                from the density (gas below 400 kg/m3).
        """
        self._require_positive("fluid_velocity", fluid_velocity)
        self._require_positive("mixture_density", mixture_density)
        self._require_positive("viscosity", viscosity)
        self._require_positive("pipe_inner_diameter", pipe_inner_diameter)
        self._require_positive("length", length)
        self._require_positive("roughness", roughness)
        self._require_positive("guideline_bar_per_100m", guideline_bar_per_100m)
        if inlet_pressure is not None:
            self._require_positive("inlet_pressure", inlet_pressure)
        if required_arrival_pressure is not None:
            self._require_positive(
                "required_arrival_pressure", required_arrival_pressure
            )
            if inlet_pressure is None:
                raise ValueError("required_arrival_pressure needs inlet_pressure")

        reynolds = mixture_density * fluid_velocity * pipe_inner_diameter / viscosity
        friction_factor = self._friction_factor(
            reynolds, roughness / pipe_inner_diameter
        )

        dp_per_m_pa = (
            friction_factor
            * (1.0 / pipe_inner_diameter)
            * (mixture_density * fluid_velocity * fluid_velocity / 2.0)
        )
        dp_per_100m_bar = dp_per_m_pa * 100.0 / 1.0e5
        guideline_ratio = dp_per_100m_bar / guideline_bar_per_100m
        is_gas = (
            mixture_density < _GAS_DENSITY_LIMIT_KG_M3
            if compressible is None
            else compressible
        )
        dp_total_bar, outlet, exhausted_length = self._outlet_pressure(
            dp_per_m_pa / 1.0e5, length, inlet_pressure, is_gas
        )
        pressure_drop_warning, messages = self._assess(
            guideline_ratio=guideline_ratio,
            length=length,
            is_gas=is_gas,
            inlet_pressure=inlet_pressure,
            outlet=outlet,
            exhausted_length=exhausted_length,
            required_arrival_pressure=required_arrival_pressure,
        )

        return PressureDropResult(
            reynolds_number=round(reynolds, 1),
            friction_factor=round(friction_factor, 5),
            dp_per_100m_bar=round(dp_per_100m_bar, 4),
            dp_total_bar=None if dp_total_bar is None else round(dp_total_bar, 4),
            guideline_ratio=round(guideline_ratio, 4),
            pressure_drop_warning=pressure_drop_warning,
            neqsim_available=find_spec("neqsim") is not None,
            assumptions=(
                "Educational screening placeholder only.",
                "Reynolds number uses the standard Re = rho v D / mu form.",
                (
                    "Friction factor uses f = 64 / Re in laminar flow and the public Haaland "
                    "approximation of the Colebrook equation in turbulent flow."
                ),
                "Pressure gradient uses the Darcy-Weisbach form dP/L = f (1/D) (rho v^2 / 2).",
                (
                    "Guideline gradient reflects NORSOK P-002 and GPSA style limits for plant "
                    "piping; it does not decide the result for lines above 1 km."
                ),
                (
                    "Gas with a given inlet pressure uses the isothermal form with constant Z: "
                    "outlet^2 = inlet^2 - 2 inlet dP(inlet density)."
                ),
                "No two-phase, fittings, elevation, or acceleration losses are included.",
                "Move to validated NeqSim hydraulics (for example PipeBeggsAndBrills) and qualified review.",
            ),
            outlet_pressure_bara=None if outlet is None else round(outlet, 3),
            pressure_exhausted_length_m=(
                None if exhausted_length is None else round(exhausted_length, 1)
            ),
            messages=messages,
        )

    @staticmethod
    def _outlet_pressure(
        gradient_bar_per_m: float,
        length: float,
        inlet_pressure: float | None,
        is_gas: bool,
    ) -> tuple[float | None, float | None, float | None]:
        """Return total drop, outlet pressure and the length where pressure runs out."""
        dp_inlet = gradient_bar_per_m * length
        if inlet_pressure is None:
            return dp_inlet, None, None
        if is_gas:
            exhausted_length = inlet_pressure / (2.0 * gradient_bar_per_m)
            square = inlet_pressure**2 - 2.0 * inlet_pressure * dp_inlet
            outlet = sqrt(square) if square > 0.0 else 0.0
        else:
            exhausted_length = inlet_pressure / gradient_bar_per_m
            outlet = inlet_pressure - dp_inlet
        if outlet <= 0.0:
            return None, None, exhausted_length
        return inlet_pressure - outlet, outlet, None

    def _assess(
        self,
        *,
        guideline_ratio: float,
        length: float,
        is_gas: bool,
        inlet_pressure: float | None,
        outlet: float | None,
        exhausted_length: float | None,
        required_arrival_pressure: float | None,
    ) -> tuple[str, tuple[str, ...]]:
        long_line = length > _LONG_LINE_M
        if inlet_pressure is None:
            if long_line:
                return "inlet-pressure-needed", (
                    (
                        "Give inlet_pressure: above about 1 km the drop must be compared with "
                        "the available pressure, and one inlet density is not enough for a gas."
                    ),
                )
            return self._warning(guideline_ratio), ()
        if outlet is None:
            return "not-feasible", (
                (
                    f"The pressure is used up after about {exhausted_length / 1000.0:.1f} km "
                    f"of {length / 1000.0:.1f} km."
                ),
            )

        messages = []
        warning = "ok" if long_line else self._warning(guideline_ratio)
        if is_gas and inlet_pressure - outlet > _LARGE_DROP_FRACTION * inlet_pressure:
            messages.append(
                "The drop is above 10 % of the inlet pressure, so density and velocity "
                "change along the line. Confirm with NeqSim PipeBeggsAndBrills."
            )
            if warning == "ok":
                warning = "watch"
        if required_arrival_pressure is None:
            if long_line:
                messages.append(
                    "required_arrival_pressure is not given, so the outlet pressure is "
                    "not judged."
                )
        elif outlet < required_arrival_pressure:
            messages.append(
                f"Outlet {outlet:.1f} bara is below the required "
                f"{required_arrival_pressure:.1f} bara."
            )
            warning = "high"
        return warning, tuple(messages)

    def _friction_factor(self, reynolds: float, relative_roughness: float) -> float:
        if reynolds < 2000.0:
            return 64.0 / reynolds
        # Public Haaland explicit approximation of the Colebrook equation.
        term = (relative_roughness / 3.7) ** 1.11 + 6.9 / reynolds
        inv_sqrt_f = -1.8 * log10(term)
        return 1.0 / (inv_sqrt_f * inv_sqrt_f)

    def _warning(self, guideline_ratio: float) -> str:
        if guideline_ratio > self.high_threshold:
            return "high"
        if guideline_ratio > self.watch_threshold:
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
