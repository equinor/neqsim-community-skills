"""Screening wake-frequency check of thermowells (ASME PTC 19.3 TW-2016 style criterion fs / fn <= 0.4) and its sensitivity to pressure and flow."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

STROUHAL_DEFAULT = 0.22
LIMIT_DEFAULT = 0.4


@dataclass(frozen=True)
class ThermowellGeometry:
    """Hollow tapered (or straight) cantilever thermowell, lengths in metres."""

    unsupported_length_m: float
    root_diameter_m: float
    tip_diameter_m: float
    bore_diameter_m: float
    elastic_modulus_pa: float = 1.95e11
    density_kg_m3: float = 7800.0


@dataclass
class ThermowellResult:
    """Result of one wake-frequency screening."""

    natural_frequency_hz: float
    wake_frequency_hz: float
    ratio: float
    limit: float
    margin_velocity_pct: float
    velocity_at_limit_m_s: float
    status: str
    assumptions: list[str] = field(default_factory=list)


def natural_frequency_hz(geometry: ThermowellGeometry, elements: int = 80) -> float:
    """First bending natural frequency of the hollow tapered cantilever (Euler-Bernoulli, shank mass only).

    :param geometry: thermowell dimensions and material
    :param elements: number of beam elements
    :return: first natural frequency in Hz
    """
    g = geometry
    n = elements
    h = g.unsupported_length_m / n
    x = np.linspace(0.0, g.unsupported_length_m, n + 1)
    d = (
        g.root_diameter_m
        + (g.tip_diameter_m - g.root_diameter_m) * x / g.unsupported_length_m
    )
    inertia = np.pi * (d**4 - g.bore_diameter_m**4) / 64.0
    mass = g.density_kg_m3 * np.pi * (d**2 - g.bore_diameter_m**2) / 4.0
    size = 2 * (n + 1)
    k = np.zeros((size, size))
    m = np.zeros((size, size))
    for e in range(n):
        ei = g.elastic_modulus_pa * 0.5 * (inertia[e] + inertia[e + 1])
        mu = 0.5 * (mass[e] + mass[e + 1])
        ke = (
            ei
            / h**3
            * np.array(
                [
                    [12, 6 * h, -12, 6 * h],
                    [6 * h, 4 * h * h, -6 * h, 2 * h * h],
                    [-12, -6 * h, 12, -6 * h],
                    [6 * h, 2 * h * h, -6 * h, 4 * h * h],
                ]
            )
        )
        me = (
            mu
            * h
            / 420.0
            * np.array(
                [
                    [156, 22 * h, 54, -13 * h],
                    [22 * h, 4 * h * h, 13 * h, -3 * h * h],
                    [54, 13 * h, 156, -22 * h],
                    [-13 * h, -3 * h * h, -22 * h, 4 * h * h],
                ]
            )
        )
        sl = slice(2 * e, 2 * e + 4)
        k[sl, sl] += ke
        m[sl, sl] += me
    free = slice(2, size)
    w2 = np.linalg.eigvals(np.linalg.solve(m[free, free], k[free, free]))
    return float(np.sqrt(np.min(w2.real[w2.real > 0.0])) / (2.0 * np.pi))


def evaluate(
    geometry: ThermowellGeometry,
    velocity_m_s: float,
    strouhal: float = STROUHAL_DEFAULT,
    limit: float = LIMIT_DEFAULT,
    natural_frequency_override_hz: float | None = None,
) -> ThermowellResult:
    """Wake-frequency ratio fs / fn at a gas velocity.

    :param geometry: thermowell dimensions
    :param velocity_m_s: flowing velocity at the thermowell
    :param strouhal: Strouhal number (0.22 in the usual Reynolds range)
    :param limit: acceptance limit of the ratio (0.4)
    :param natural_frequency_override_hz: vendor natural frequency, used instead of the beam model
    :return: result with ratio, margin and status
    """
    fn = (
        natural_frequency_override_hz
        if natural_frequency_override_hz
        else natural_frequency_hz(geometry)
    )
    fs = strouhal * velocity_m_s / geometry.tip_diameter_m
    ratio = fs / fn
    v_limit = limit * fn * geometry.tip_diameter_m / strouhal
    status = (
        "exceeds"
        if ratio >= limit or math.isclose(ratio, limit, rel_tol=1e-12)
        else (
            "near limit"
            if ratio >= 0.95 * limit
            else "watch" if ratio >= 0.75 * limit else "ok"
        )
    )
    return ThermowellResult(
        fn,
        fs,
        ratio,
        limit,
        (v_limit / velocity_m_s - 1.0) * 100.0,
        v_limit,
        status,
        [
            "screening beam model, shank mass only, no flange or collar flexibility (about +-10 % in fn)",
            f"Strouhal number {strouhal:.2f}",
            "the vendor calculation governs",
        ],
    )


def velocity_factor(
    flow_factor: float,
    pressure_barg_now: float,
    pressure_barg_new: float,
    temperature_k_now: float = 300.0,
    temperature_k_new: float = 300.0,
    z_now: float = 1.0,
    z_new: float = 1.0,
) -> float:
    """Ratio of the gas velocity after a change to the velocity now: flow x (P now / P new) x (T new / T now) x (Z new / Z now), pressures in barg."""
    return (
        flow_factor
        * (pressure_barg_now + 1.01325)
        / (pressure_barg_new + 1.01325)
        * (temperature_k_new / temperature_k_now)
        * (z_new / z_now)
    )


def ratio_after_change(
    ratio_now: float,
    flow_factor: float,
    pressure_barg_now: float,
    pressure_barg_new: float,
    **kwargs: float,
) -> float:
    """Frequency ratio after a pressure or flow change; the ratio is proportional to the velocity at the thermowell."""
    return ratio_now * velocity_factor(
        flow_factor, pressure_barg_now, pressure_barg_new, **kwargs
    )


def lowest_pressure_barg(
    ratio_now: float,
    pressure_barg_now: float,
    flow_factor: float = 1.0,
    limit: float = LIMIT_DEFAULT,
) -> float:
    """Lowest pressure at the thermowell that keeps the ratio at the limit for a given flow factor."""
    v_max = limit / ratio_now
    return flow_factor * (pressure_barg_now + 1.01325) / v_max - 1.01325


def allowed_flow_factor(
    ratio_now: float,
    pressure_barg_now: float,
    pressure_barg_new: float,
    limit: float = LIMIT_DEFAULT,
) -> float:
    """Largest flow factor at the new pressure that keeps the ratio at the limit."""
    return (limit / ratio_now) / velocity_factor(
        1.0, pressure_barg_now, pressure_barg_new
    )
