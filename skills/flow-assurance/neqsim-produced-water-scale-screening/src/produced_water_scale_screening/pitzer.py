"""Pitzer ion-interaction model for brines at 25 degC.

Equations follow Harvie, Moller and Weare (1984), Geochim. Cosmochim. Acta 48,
723-751, with Pitzer's explicit J(x) for unsymmetrical mixing. The parameters are the
25 degC values of the public-domain USGS PHREEQC database ``pitzer.dat``. Ion pairing of
calcium and magnesium with sulfate is part of the parameters, so no extra correction is
needed. Magnesium carbonate is an explicit species, as in that database. Single-ion
values use the MacInnes scale, so that a measured pH can be used directly.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import exp, log, log10, sqrt

from .chemistry import ION_CHARGE

#: Highest ionic strength (mol/kg) the parameters are used for.
MAX_IONIC_STRENGTH: float = 6.0

_A_PHI = 0.3915
_B = 1.2
_WATER_MOL_PER_KG = 55.508

#: Cation, anion: (beta0, beta1, beta2, Cphi).
_BINARY: dict[tuple[str, str], tuple[float, float, float, float]] = {
    ("Na+", "Cl-"): (0.07534, 0.2769, 0.0, 0.00148),
    ("K+", "Cl-"): (0.04808, 0.2168, 0.0, -0.000788),
    ("Ca++", "Cl-"): (0.3159, 1.614, -1.13, 0.00014),
    ("Mg++", "Cl-"): (0.351, 1.65, 0.0, 0.00651),
    ("Ba++", "Cl-"): (0.5268, 0.687, 0.0, -0.143),
    ("Sr++", "Cl-"): (0.2858, 1.667, 0.0, -0.0013),
    ("Fe++", "Cl-"): (0.335925, 1.53225, 0.0, -0.00860725),
    ("Na+", "SO4--"): (0.0273, 0.956, 0.0, 0.003418),
    ("K+", "SO4--"): (0.0317, 0.756, 0.0, 0.00818),
    ("Ca++", "SO4--"): (0.0, 3.546, -59.3, 0.114),
    ("Mg++", "SO4--"): (0.2135, 3.367, -32.45, 0.02875),
    ("Sr++", "SO4--"): (0.2, 3.1973, -54.24, 0.0),
    ("Fe++", "SO4--"): (0.2568, 3.063, -42.0, 0.0209),
    ("Na+", "HCO3-"): (-0.018, 0.0, 8.22, 0.0),
    ("K+", "HCO3-"): (0.0296, 0.25, 0.0, -0.008),
    ("Ca++", "HCO3-"): (0.4, 2.977, 0.0, 0.0),
    ("Mg++", "HCO3-"): (0.329, 0.6072, 0.0, 0.0),
    ("Sr++", "HCO3-"): (0.12, 0.0, 0.0, 0.0),
    ("Na+", "CO3--"): (0.0399, 1.389, 0.0, 0.0044),
    ("K+", "CO3--"): (0.1488, 1.43, 0.0, -0.0015),
}

_THETA: dict[frozenset[str], float] = {
    frozenset(pair): value
    for pair, value in {
        ("Ba++", "Na+"): 0.07,
        ("Ca++", "K+"): -0.00535,
        ("Ca++", "Mg++"): 0.007,
        ("Ca++", "Na+"): 0.0922,
        ("K+", "Na+"): -0.012,
        ("Mg++", "Na+"): 0.07,
        ("Sr++", "Na+"): 0.051,
        ("Cl-", "CO3--"): -0.02,
        ("Cl-", "HCO3-"): 0.03,
        ("Cl-", "SO4--"): 0.03,
        ("CO3--", "SO4--"): 0.02,
        ("HCO3-", "CO3--"): -0.04,
        ("HCO3-", "SO4--"): 0.01,
    }.items()
}

_PSI: dict[frozenset[str], float] = {
    frozenset(triple): value
    for triple, value in {
        ("Ca++", "K+", "Cl-"): -0.025,
        ("Ca++", "Mg++", "Cl-"): -0.012,
        ("Ca++", "Na+", "Cl-"): -0.0148,
        ("Ca++", "Cl-", "SO4--"): -0.122,
        ("Ca++", "K+", "SO4--"): -0.0365,
        ("Ca++", "Mg++", "SO4--"): 0.024,
        ("Ca++", "Na+", "SO4--"): -0.055,
        ("Cl-", "CO3--", "K+"): 0.004,
        ("Cl-", "CO3--", "Na+"): 0.0085,
        ("Cl-", "HCO3-", "Mg++"): -0.096,
        ("K+", "Mg++", "Cl-"): -0.022,
        ("K+", "Na+", "Cl-"): -0.0015,
        ("Cl-", "SO4--", "K+"): -0.001,
        ("Mg++", "Na+", "Cl-"): -0.012,
        ("Cl-", "SO4--", "Mg++"): -0.008,
        ("Na+", "Sr++", "Cl-"): -0.0021,
        ("CO3--", "HCO3-", "K+"): 0.012,
        ("CO3--", "HCO3-", "Na+"): 0.002,
        ("K+", "Na+", "CO3--"): 0.003,
        ("CO3--", "SO4--", "K+"): -0.009,
        ("CO3--", "SO4--", "Na+"): -0.005,
        ("K+", "Na+", "HCO3-"): -0.003,
        ("HCO3-", "SO4--", "Mg++"): -0.161,
        ("HCO3-", "SO4--", "Na+"): -0.005,
        ("K+", "Mg++", "SO4--"): -0.048,
        ("K+", "Na+", "SO4--"): -0.010,
        ("Mg++", "Na+", "SO4--"): -0.015,
    }.items()
}

#: Interaction of dissolved CO2 with ions.
_LAMBDA_CO2: dict[str, float] = {
    "Na+": 0.085,
    "K+": 0.051,
    "Ca++": 0.183,
    "Mg++": 0.183,
    "Cl-": -0.005,
    "SO4--": 0.075,
}

#: log10 solubility products at 25 degC that belong to this parameter set.
LOG_KSP: dict[str, float] = {
    "BaSO4": -9.844,  # barite
    "SrSO4": -6.658,  # celestite
    "CaSO4": -4.601,  # gypsum, CaSO4.2H2O
    "CaCO3": -8.501,  # calcite
}

# log10 K at 25 degC.
_LOG_K1 = 10.3393 - 16.6767  # CO2 + H2O = HCO3- + H+
_LOG_K2 = -10.3393  # HCO3- = CO3-- + H+
_LOG_KW = -13.998
_LOG_K_MGCO3 = 2.928  # Mg++ + CO3-- = MgCO3


@dataclass(frozen=True)
class BrineActivity:
    """Activity coefficients and water activity of one brine."""

    gamma: dict[str, float]
    gamma_co2: float
    water_activity: float
    molality: dict[str, float]

    def carbonate(self, alkalinity: float, ph: float) -> tuple[float, float]:
        """Return bicarbonate molality and total dissolved carbon (mol/kg).

        Args:
            alkalinity: carbonate alkalinity in mol/kg, as a laboratory reports it in
                the bicarbonate value.
            ph: ``-log10`` of the hydrogen-ion activity.
        """
        h = 10.0**-ph
        gamma_1 = self.gamma["HCO3-"]
        co3_per_hco3 = 10.0**_LOG_K2 / h * gamma_1 / self.gamma["CO3--"]
        co3_per_hco3 *= 1.0 + (
            10.0**_LOG_K_MGCO3
            * self.gamma["Mg++"]
            * self.molality.get("Mg++", 0.0)
            * self.gamma["CO3--"]
        )
        co2_per_hco3 = h / 10.0**_LOG_K1 * gamma_1 / self.gamma_co2
        co2_per_hco3 /= self.water_activity
        net_acid = h - 10.0**_LOG_KW / h
        hco3 = max(alkalinity + net_acid, 0.0) / (1.0 + 2.0 * co3_per_hco3)
        return hco3, hco3 * (1.0 + co3_per_hco3 + co2_per_hco3)

    def carbonate_activity(self, hco3: float, ph: float) -> float:
        """Activity of CO3-- from bicarbonate molality and pH."""
        return 10.0 ** (_LOG_K2 + ph) * self.gamma["HCO3-"] * hco3

    def ph_from_carbon(self, alkalinity: float, total_carbon: float) -> float:
        """pH that gives ``total_carbon`` at ``alkalinity`` in a closed system."""
        low, high = 0.0, 14.0
        for _ in range(60):
            middle = 0.5 * (low + high)
            if self.carbonate(alkalinity, middle)[1] > total_carbon:
                low = middle
            else:
                high = middle
        return 0.5 * (low + high)


def _g(x: float) -> float:
    return 2.0 * (1.0 - (1.0 + x) * exp(-x)) / (x * x) if x > 1.0e-6 else 1.0


def _g_prime(x: float) -> float:
    if x < 1.0e-6:
        return 0.0
    return -2.0 * (1.0 - (1.0 + x + 0.5 * x * x) * exp(-x)) / (x * x)


def _j(x: float) -> float:
    return x / (4.0 + 4.581 * x**-0.7237 * exp(-0.0120 * x**0.528))


def _j_prime(x: float) -> float:
    step = 1.0e-4 * x
    return (_j(x + step) - _j(x - step)) / (2.0 * step)


def _e_theta(z1: int, z2: int, strength: float) -> tuple[float, float]:
    """Unsymmetrical mixing term and its derivative with ionic strength."""
    z1, z2 = abs(z1), abs(z2)
    if z1 == z2:
        return 0.0, 0.0
    scale = 6.0 * _A_PHI * sqrt(strength)
    x12, x11, x22 = (scale * z for z in (z1 * z2, z1 * z1, z2 * z2))
    value = z1 * z2 / (4.0 * strength) * (_j(x12) - 0.5 * _j(x11) - 0.5 * _j(x22))
    derivative = -value / strength + z1 * z2 / (8.0 * strength**2) * (
        x12 * _j_prime(x12) - 0.5 * x11 * _j_prime(x11) - 0.5 * x22 * _j_prime(x22)
    )
    return value, derivative


def brine_activity(molality: dict[str, float]) -> BrineActivity:
    """Activity coefficients of all supported ions in a brine at 25 degC.

    Args:
        molality: ion molality in mol/kg. Ions that are absent get the coefficient at
            infinite dilution in this brine.
    """
    present = {ion: m for ion, m in molality.items() if m > 0.0 and ion in ION_CHARGE}
    strength = 0.5 * sum(m * ION_CHARGE[ion] ** 2 for ion, m in present.items())
    if strength <= 0.0:
        return BrineActivity(dict.fromkeys(ION_CHARGE, 1.0), 1.0, 1.0, present)
    root = sqrt(strength)
    cations = {ion: m for ion, m in present.items() if ION_CHARGE[ion] > 0}
    anions = {ion: m for ion, m in present.items() if ION_CHARGE[ion] < 0}
    charge_sum = sum(m * abs(ION_CHARGE[ion]) for ion, m in present.items())

    def binary(cation: str, anion: str) -> tuple[float, float, float, float]:
        """Return B, I * B', Bphi and C."""
        b0, b1, b2, c_phi = _BINARY.get((cation, anion), (0.0, 0.0, 0.0, 0.0))
        z_product = ION_CHARGE[cation] * -ION_CHARGE[anion]
        x1, x2 = (1.4 if z_product == 4 else 2.0) * root, 12.0 * root
        return (
            b0 + b1 * _g(x1) + b2 * _g(x2),
            b1 * _g_prime(x1) + b2 * _g_prime(x2),
            b0 + b1 * exp(-x1) + b2 * exp(-x2),
            c_phi / (2.0 * sqrt(z_product)),
        )

    def psi(*ions: str) -> float:
        return _PSI.get(frozenset(ions), 0.0)

    def pairs(group: dict[str, float]) -> list[tuple[str, str]]:
        names = sorted(group)
        return [(a, b) for i, a in enumerate(names) for b in names[i + 1 :]]

    debye = root / (1.0 + _B * root)
    f_term = -_A_PHI * (debye + 2.0 / _B * log(1.0 + _B * root))
    osmotic = -_A_PHI * strength * debye
    c_term = 0.0
    for cation, m_c in cations.items():
        for anion, m_a in anions.items():
            _, b_prime, b_phi, c = binary(cation, anion)
            f_term += m_c * m_a * b_prime / strength
            c_term += m_c * m_a * c
            osmotic += m_c * m_a * (b_phi + charge_sum * c)
    for group, others in ((cations, anions), (anions, cations)):
        for a, b in pairs(group):
            e_value, e_slope = _e_theta(ION_CHARGE[a], ION_CHARGE[b], strength)
            product = group[a] * group[b]
            f_term += product * e_slope
            osmotic += product * (
                _THETA.get(frozenset((a, b)), 0.0)
                + e_value
                + strength * e_slope
                + sum(m * psi(a, b, other) for other, m in others.items())
            )

    gamma = {}
    for ion, z in ION_CHARGE.items():
        like, opposite = (cations, anions) if z > 0 else (anions, cations)
        ln_gamma = z * z * f_term + abs(z) * c_term
        for other, m in opposite.items():
            b_value, _, _, c = binary(ion, other) if z > 0 else binary(other, ion)
            ln_gamma += m * (2.0 * b_value + charge_sum * c)
        for same, m in like.items():
            if same == ion:
                continue
            theta = _THETA.get(frozenset((ion, same)), 0.0)
            theta += _e_theta(z, ION_CHARGE[same], strength)[0]
            ln_gamma += m * 2.0 * theta
            ln_gamma += m * sum(n * psi(ion, same, o) for o, n in opposite.items())
        for a, b in pairs(opposite):
            ln_gamma += opposite[a] * opposite[b] * psi(a, b, ion)
        gamma[ion] = exp(ln_gamma)

    # MacInnes scale: gamma(Cl-) equals the mean coefficient of KCl at this strength.
    b0, b1, _, c_phi = _BINARY[("K+", "Cl-")]
    x = 2.0 * root
    kcl_f = -_A_PHI * (debye + 2.0 / _B * log(1.0 + _B * root))
    kcl_f += strength * b1 * _g_prime(x)
    ln_kcl = kcl_f + strength * (2.0 * (b0 + b1 * _g(x))) + 1.5 * strength**2 * c_phi
    shift = ln_kcl - log(gamma["Cl-"])
    for ion, z in ION_CHARGE.items():
        gamma[ion] *= exp(-z * shift)

    total = sum(present.values())
    osmotic_coefficient = 1.0 + 2.0 * osmotic / total
    return BrineActivity(
        gamma=gamma,
        gamma_co2=exp(
            2.0 * sum(m * _LAMBDA_CO2.get(i, 0.0) for i, m in present.items())
        ),
        water_activity=exp(-osmotic_coefficient * total / _WATER_MOL_PER_KG),
        molality=present,
    )


def saturation_index(salt: str, ion_activity_product: float) -> float:
    """``log10(IAP / Ksp)`` of a mineral in :data:`LOG_KSP`."""
    return log10(ion_activity_product) - LOG_KSP[salt]
