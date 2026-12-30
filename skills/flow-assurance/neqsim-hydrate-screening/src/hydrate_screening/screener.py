from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from importlib.util import find_spec
from math import isfinite, log10

SOURCE_CORRELATION = "public-indicator"
SOURCE_NEQSIM = "neqsim-srk-cpa"
_MIN_PRESSURE_BARA = 20.0
_MAX_PRESSURE_BARA = 200.0
_WATER_MOLE_FRACTION = 0.10


@dataclass(frozen=True)
class HydrateScreeningResult:
    risk_level: str
    margin_indicator: float
    estimated_boundary: float
    water_present: bool
    neqsim_available: bool
    assumptions: tuple[str, ...]
    boundary_source: str = SOURCE_CORRELATION


class HydrateScreener:
    """Educational hydrate screening for natural gas."""

    def screen(
        self,
        *,
        pressure: float,
        temperature: float,
        water_present: bool,
        composition: Mapping[str, float] | None = None,
    ) -> HydrateScreeningResult:
        """Compare an operating point with the hydrate temperature.

        Args:
            pressure: pressure in bar absolute.
            temperature: temperature in C.
            water_present: whether free or condensed water can be present.
            composition: NeqSim component names and mole amounts. With NeqSim
                installed the hydrate temperature is then calculated for this gas.
        """
        self._require_positive("pressure", pressure)
        self._require_finite("temperature", temperature)

        neqsim_available = find_spec("neqsim") is not None
        if composition and neqsim_available:
            boundary = neqsim_hydrate_temperature(composition, pressure)
            source = SOURCE_NEQSIM
        else:
            boundary = self._estimated_boundary(pressure)
            source = SOURCE_CORRELATION
        margin_indicator = temperature - boundary
        in_range = (
            source == SOURCE_NEQSIM
            or _MIN_PRESSURE_BARA <= pressure <= _MAX_PRESSURE_BARA
        )

        return HydrateScreeningResult(
            risk_level=self._risk_level(margin_indicator, water_present, in_range),
            margin_indicator=round(margin_indicator, 2),
            estimated_boundary=round(boundary, 2),
            water_present=water_present,
            neqsim_available=neqsim_available,
            assumptions=self._assumptions(
                water_present, source, in_range, composition or {}
            ),
            boundary_source=source,
        )

    @staticmethod
    def _estimated_boundary(pressure: float) -> float:
        """Hydrate temperature (C) of a rich natural gas, 85 % methane."""
        return -10.4 + 16.0 * log10(pressure)

    @staticmethod
    def _risk_level(
        margin_indicator: float, water_present: bool, in_range: bool
    ) -> str:
        if not water_present:
            return "low"
        if margin_indicator < 2.0:
            return "high"
        if margin_indicator < 8.0:
            return "medium"
        return "low" if in_range else "unknown"

    @staticmethod
    def _assumptions(
        water_present: bool,
        source: str,
        in_range: bool,
        composition: Mapping[str, float],
    ) -> tuple[str, ...]:
        if source == SOURCE_NEQSIM:
            assumptions = [
                "Hydrate temperature from NeqSim SRK-CPA with free water and no inhibitor or salt.",
            ]
            if composition.get("H2S", 0.0) > 0.0:
                assumptions.append(
                    "The gas contains H2S: check the calculated hydrate temperature against "
                    "measured data."
                )
        else:
            assumptions = [
                "Educational screening only.",
                (
                    "Boundary is a fit to the SRK-CPA hydrate temperature of a rich natural "
                    "gas (85 % methane) from 20 to 200 bara."
                ),
                (
                    "Gas with H2S, or with more propane or butane than 4 to 5 %, can form "
                    "hydrate at a higher temperature."
                ),
                "Give a composition, with NeqSim installed, to calculate the real boundary.",
            ]
            if not in_range:
                assumptions.append(
                    "The pressure is outside 20 to 200 bara, so low risk cannot be concluded."
                )
        if not water_present:
            assumptions.append(
                "Water absent was provided by the caller; verify water basis before relying on low risk."
            )
        return tuple(assumptions)

    @staticmethod
    def _require_finite(name: str, value: float) -> None:
        if not isfinite(value):
            raise ValueError(f"{name} must be finite")

    @classmethod
    def _require_positive(cls, name: str, value: float) -> None:
        cls._require_finite(name, value)
        if value <= 0.0:
            raise ValueError(f"{name} must be positive")


def neqsim_hydrate_temperature(
    composition: Mapping[str, float], pressure: float
) -> float:
    """Hydrate temperature (C) of a gas with free water, from NeqSim SRK-CPA.

    Args:
        composition: NeqSim component names and mole amounts. Water is set to at least
            10 mol % so that a free water phase exists.
        pressure: pressure in bar absolute.
    """
    from neqsim import jneqsim

    dry = {k: float(v) for k, v in composition.items() if v > 0.0 and k != "water"}
    total = sum(dry.values())
    if total <= 0.0:
        raise ValueError("composition must contain at least one gas component")
    water = max(
        float(composition.get("water", 0.0)),
        total * _WATER_MOLE_FRACTION / (1.0 - _WATER_MOLE_FRACTION),
    )
    system = jneqsim.thermo.system.SystemSrkCPAstatoil(283.15, float(pressure))
    for name, amount in dry.items():
        system.addComponent(name, amount)
    system.addComponent("water", water)
    system.setMixingRule(10)
    system.setMultiPhaseCheck(True)
    system.setHydrateCheck(True)
    jneqsim.thermodynamicoperations.ThermodynamicOperations(
        system
    ).hydrateFormationTemperature()
    temperature = float(system.getTemperature()) - 273.15
    if not isfinite(temperature):
        raise RuntimeError("NeqSim did not find a hydrate temperature")
    return temperature
