"""Screening-level scale and corrosion indicators for produced water.

The saturation indices computed here use public solubility products and the Pitzer
activity model at 25 degC, up to an ionic strength of 6 mol/kg. They are intended to rank scaling tendency and
flag water-mixing incompatibility. For temperature-dependent screening,
use NeqSim MCP ``runFlowAssurance`` with ``analysis: "scalePrediction"`` at
the actual conditions.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .builder import (
    ProducedWater,
    ProducedWaterBuilder,
    _condition_errors,
    _temperature_plausibility_warning,
)
from .chemistry import SCALE_IONS, carbonate_alkalinity
from .pitzer import (
    LOG_KSP,
    MAX_IONIC_STRENGTH,
    BrineActivity,
    brine_activity,
    saturation_index,
)

#: Saturation-index risk band thresholds.
_MODERATE_SI = 0.0
_HIGH_SI = 0.5
_BASIS_TEMPERATURE_C = 25.0
_TEMPERATURE_HANDOFF = 'MCP runFlowAssurance with analysis: "scalePrediction"'


@dataclass(frozen=True)
class ScaleResult:
    """Screening result for a single scale mineral.

    Attributes:
        salt: Mineral name (e.g. ``BaSO4``).
        saturation_index: log10(IAP / Ksp); >0 indicates supersaturation.
        risk: One of ``low``, ``moderate``, ``high``, ``unknown``.
        note: Short explanation of the result.
    """

    salt: str
    saturation_index: float | None
    risk: str
    note: str


@dataclass(frozen=True)
class ScaleScreening:
    """Collection of scale results for a single water.

    Attributes:
        water_name: Label of the screened water.
        temperature_c: Input water temperature in degrees Celsius.
        basis_temperature_c: Temperature basis of the index and risk bands.
        results: Per-mineral :class:`ScaleResult` entries.
        warnings: Non-fatal screening warnings.
    """

    water_name: str
    temperature_c: float
    results: tuple[ScaleResult, ...]
    warnings: tuple[str, ...] = field(default_factory=tuple)
    basis_temperature_c: float = field(default=_BASIS_TEMPERATURE_C, init=False)


@dataclass(frozen=True)
class MixIncompatibility:
    """Worst-case scaling found while sweeping a two-water blend.

    Attributes:
        salt: Mineral name.
        worst_fraction_a: Volume fraction of water A giving the highest index.
        worst_saturation_index: Highest saturation index across the sweep.
        risk: Risk band at the worst point.
        profile: Tuple of (fraction_a, saturation_index) sample points.
        warnings: Screening warnings, each with the range of ``fraction_a`` it covers.
        basis_temperature_c: Temperature basis of the index and risk band.
    """

    salt: str
    worst_fraction_a: float
    worst_saturation_index: float | None
    risk: str
    profile: tuple[tuple[float, float | None], ...]
    warnings: tuple[str, ...] = field(default_factory=tuple)
    basis_temperature_c: float = field(default=_BASIS_TEMPERATURE_C, init=False)


def _risk_band(si: float | None) -> str:
    """Map a saturation index to a screening risk band.

    Args:
        si: Saturation index, or ``None`` when undetermined.

    Returns:
        Risk band string.
    """
    if si is None:
        return "unknown"
    if si >= _HIGH_SI:
        return "high"
    if si >= _MODERATE_SI:
        return "moderate"
    return "low"


class ScaleScreener:
    """Computes screening scale indices and corrosion flags."""

    def __init__(self) -> None:
        self._builder = ProducedWaterBuilder()

    def screen(self, water: ProducedWater) -> ScaleScreening:
        """Screen a produced water for common oilfield scales.

        Args:
            water: The produced water to screen.

        Returns:
            A :class:`ScaleScreening` summary.
        """
        warnings = list(water.warnings)
        errors = _condition_errors(water.temperature_c, water.pressure_bara)
        temperature_warning = _temperature_plausibility_warning(water.temperature_c)
        if temperature_warning and temperature_warning not in warnings:
            warnings.append(temperature_warning)
        if errors:
            # The public dataclass can be constructed directly, bypassing build().
            reason = " ".join(errors)
            warnings.append(
                "Saturation indices and risk bands are on the 25 degC basis; "
                "invalid input conditions, so screening is unavailable. " + reason
            )
            return ScaleScreening(
                water_name=water.name,
                temperature_c=water.temperature_c,
                results=tuple(
                    ScaleResult(salt, None, "unknown", reason) for salt in SCALE_IONS
                ),
                warnings=tuple(warnings),
            )
        if abs(water.temperature_c - _BASIS_TEMPERATURE_C) > 5.0:
            warnings.append(
                "Saturation indices and risk bands are on the 25 degC basis; "
                f"rerun with {_TEMPERATURE_HANDOFF} at the actual temperature "
                "and pressure for a separate screening comparison. Read its "
                "assumptions and quality gate."
            )
        if water.ionic_strength_mol_kg > MAX_IONIC_STRENGTH:
            reason = (
                f"Ionic strength {water.ionic_strength_mol_kg:.1f} mol/kg is above the "
                f"{MAX_IONIC_STRENGTH:g} mol/kg range of the activity model; "
                "use a qualified brine activity model for these conditions."
            )
            warnings.append(reason)
            results = [
                ScaleResult(salt, None, "unknown", reason) for salt in SCALE_IONS
            ]
        else:
            activity = brine_activity(water.molality)
            results = [
                self._sulfate_scale(salt, water, activity)
                for salt in ("BaSO4", "SrSO4", "CaSO4")
            ]
            results.append(self._calcite_scale(water, activity))

        return ScaleScreening(
            water_name=water.name,
            temperature_c=water.temperature_c,
            results=tuple(results),
            warnings=tuple(warnings),
        )

    def mixing_incompatibility(
        self,
        water_a: ProducedWater,
        water_b: ProducedWater,
        steps: int = 11,
    ) -> tuple[MixIncompatibility, ...]:
        """Sweep blend ratios and report worst-case sulfate/carbonate scaling.

        This is the classic seawater-injection incompatibility check: barium or
        strontium from formation water meeting sulfate from injected seawater.

        Args:
            water_a: First water (e.g. formation water).
            water_b: Second water (e.g. injection seawater).
            steps: Number of blend fractions to sample (>= 2).

        Returns:
            One :class:`MixIncompatibility` per screened mineral.

        Raises:
            ValueError: If ``steps`` is less than 2.
        """
        if steps < 2:
            raise ValueError("steps must be at least 2.")

        fractions = [i / (steps - 1) for i in range(steps)]
        profiles: dict[str, list[tuple[float, float | None]]] = {
            salt: [] for salt in SCALE_IONS
        }

        warned_at: dict[str, list[float]] = {}
        for fraction_a in fractions:
            blend = self._builder.mix(water_a, water_b, fraction_a)
            screening = self.screen(blend)
            for warning in screening.warnings:
                warned_at.setdefault(warning, []).append(fraction_a)
            by_salt = {r.salt: r.saturation_index for r in screening.results}
            for salt in SCALE_IONS:
                profiles[salt].append((fraction_a, by_salt.get(salt)))

        warnings = tuple(
            f"fraction_a {min(at):.2f} to {max(at):.2f}: {warning}"
            for warning, at in warned_at.items()
        )
        out: list[MixIncompatibility] = []
        for salt, profile in profiles.items():
            valued = [(f, si) for f, si in profile if si is not None]
            if valued:
                worst_f, worst_si = max(valued, key=lambda pair: pair[1])
                risk = _risk_band(worst_si)
            else:
                worst_f, worst_si, risk = 0.0, None, "unknown"
            out.append(
                MixIncompatibility(
                    salt=salt,
                    worst_fraction_a=worst_f,
                    worst_saturation_index=worst_si,
                    risk=risk,
                    profile=tuple(profile),
                    warnings=warnings,
                )
            )
        return tuple(out)

    def corrosion_flags(
        self,
        water: ProducedWater,
        co2_mol_percent: float | None = None,
        h2s_mol_percent: float | None = None,
    ) -> tuple[str, ...]:
        """Informational CO2/H2S corrosion flags (NORSOK M-001 oriented).

        Args:
            water: The produced water (used for pressure context).
            co2_mol_percent: CO2 content of the associated gas in mol%.
            h2s_mol_percent: H2S content of the associated gas in mol%.

        Returns:
            A tuple of human-readable, screening-level flag strings.
        """
        errors = _condition_errors(water.temperature_c, water.pressure_bara)
        if errors:
            return ("Corrosion screening skipped: " + " ".join(errors),)
        flags: list[str] = []
        if co2_mol_percent is not None and co2_mol_percent > 0.0:
            p_co2 = (co2_mol_percent / 100.0) * water.pressure_bara
            if p_co2 > 2.0:
                level = "high"
            elif p_co2 >= 0.5:
                level = "moderate"
            else:
                level = "low"
            flags.append(
                f"CO2 partial pressure ~{p_co2:.2f} bar: {level} sweet-corrosion "
                "tendency; apply NORSOK M-001 material selection."
            )
        if h2s_mol_percent is not None and h2s_mol_percent > 0.0:
            p_h2s = (h2s_mol_percent / 100.0) * water.pressure_bara
            sour = "sour" if p_h2s > 0.0003 else "trace"
            flags.append(
                f"H2S partial pressure ~{p_h2s:.4f} bar: {sour} service; assess "
                "against ISO 15156 / NACE MR0175 and NORSOK M-001."
            )
        if not flags:
            flags.append("No CO2/H2S data supplied; corrosion screening skipped.")
        return tuple(flags)

    @staticmethod
    def _sulfate_scale(
        salt: str, water: ProducedWater, activity: BrineActivity
    ) -> ScaleResult:
        """Compute the saturation index for a divalent sulfate scale.

        Args:
            salt: Mineral name (``BaSO4``, ``SrSO4`` or ``CaSO4``).
            water: The produced water.
            activity: Activity coefficients of the water.

        Returns:
            A :class:`ScaleResult`.
        """
        cation, anion = SCALE_IONS[salt]
        m_cat = water.molality.get(cation, 0.0)
        m_an = water.molality.get(anion, 0.0)
        if m_cat <= 0.0 or m_an <= 0.0:
            return ScaleResult(
                salt=salt,
                saturation_index=None,
                risk="unknown",
                note=f"Missing {cation} or {anion}; cannot evaluate {salt}.",
            )
        iap = activity.gamma[cation] * m_cat * activity.gamma[anion] * m_an
        if salt == "CaSO4":  # gypsum holds two water molecules
            iap *= activity.water_activity**2
        si = saturation_index(salt, iap)
        return ScaleResult(
            salt=salt,
            saturation_index=si,
            risk=_risk_band(si),
            note=f"SI=log10(IAP/Ksp), Pitzer model; log10 Ksp(25C)={LOG_KSP[salt]}.",
        )

    @staticmethod
    def _calcite_scale(water: ProducedWater, activity: BrineActivity) -> ScaleResult:
        """Compute the calcite saturation index from pH and bicarbonate.

        Args:
            water: The produced water.
            activity: Activity coefficients of the water.

        Returns:
            A :class:`ScaleResult`.
        """
        m_ca = water.molality.get("Ca++", 0.0)
        alkalinity = carbonate_alkalinity(water.molality)
        if m_ca <= 0.0 or alkalinity <= 0.0 or water.ph is None:
            return ScaleResult(
                salt="CaCO3",
                saturation_index=None,
                risk="unknown",
                note="Requires Ca++, HCO3- and pH; supply pH to evaluate calcite.",
            )
        hco3, _ = activity.carbonate(alkalinity, water.ph)
        if hco3 <= 0.0:
            return ScaleResult(
                salt="CaCO3",
                saturation_index=None,
                risk="unknown",
                note="The alkalinity is not consistent with the pH; check the analysis.",
            )
        iap = (
            activity.gamma["Ca++"] * m_ca * activity.carbonate_activity(hco3, water.ph)
        )
        si = saturation_index("CaCO3", iap)
        return ScaleResult(
            salt="CaCO3",
            saturation_index=si,
            risk=_risk_band(si),
            note=(
                "Calcite SI from pH and alkalinity (reported as bicarbonate), Pitzer "
                "model, 25 degC."
            ),
        )
