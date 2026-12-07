"""ANP (Brazil) natural-gas specification screening engine.

The limits live in ``data/anp_natural_gas_specification.json``. The engine is a
deterministic band/min/max check with margins, lever suggestions for failing
parameters and an ideal-gas helper for converting per-volume values between
reference conditions. It computes no gas property: supply gross calorific
value, Wobbe index and dew points from a validated NeqSim calculation.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from functools import lru_cache
from importlib import resources
from typing import Any

SCHEMA = "anp_natural_gas_specification.v1"
DATA_RESOURCE = "anp_natural_gas_specification.json"

_RECORD = "record"
_EPS = 1.0e-12


@lru_cache(maxsize=1)
def load_data() -> dict[str, Any]:
    """Return the bundled specification data (cached, treat as read-only)."""
    text = (
        resources.files("anp_natural_gas_specification")
        .joinpath("data")
        .joinpath(DATA_RESOURCE)
        .read_text(encoding="utf-8")
    )
    return json.loads(text)


def convert_volumetric_basis(
    value: float,
    from_temperature_c: float,
    to_temperature_c: float,
    from_pressure_kpa: float = 101.325,
    to_pressure_kpa: float = 101.325,
) -> float:
    """Convert a per-volume quantity between reference conditions (ideal gas).

    Applies to gross calorific value, Wobbe index and mg/m3 or ug/m3 contents.
    A per-volume value is inversely proportional to the molar volume, so
    ``x2 = x1 * (T1 / P1) / (T2 / P2)``. Compressibility differences between
    the two states are neglected.

    Args:
        value: Quantity per unit volume at the source reference state.
        from_temperature_c: Source reference temperature in degrees Celsius.
        to_temperature_c: Target reference temperature in degrees Celsius.
        from_pressure_kpa: Source reference pressure in kPa.
        to_pressure_kpa: Target reference pressure in kPa.

    Returns:
        The quantity per unit volume at the target reference state.

    Raises:
        ValueError: If a temperature is at or below absolute zero or a pressure
            is not positive.
    """
    t1 = from_temperature_c + 273.15
    t2 = to_temperature_c + 273.15
    if t1 <= 0.0 or t2 <= 0.0:
        raise ValueError("temperatures must be above absolute zero")
    if from_pressure_kpa <= 0.0 or to_pressure_kpa <= 0.0:
        raise ValueError("pressures must be positive")
    return value * (t1 / from_pressure_kpa) / (t2 / to_pressure_kpa)


class AnpGasSpecification:
    """Look up and screen against the ANP natural-gas specification."""

    def __init__(self, edition: str | None = None) -> None:
        """Create a specification view.

        Args:
            edition: Edition key from ``list_editions()``; defaults to the
                bundled default (RANP 982/2025 as confirmed by ANP's news item).

        Raises:
            ValueError: If the edition is unknown.
        """
        self._data = load_data()
        self.edition = edition or self._data["default_edition"]
        if self.edition not in self._data["editions"]:
            raise ValueError(
                f"unknown edition {self.edition!r}; choose one of "
                f"{sorted(self._data['editions'])}"
            )

    def list_editions(self) -> dict[str, Any]:
        """Return the available editions with their verification status."""
        return dict(self._data["editions"])

    def list_regions(self) -> dict[str, Any]:
        """Return the three ANP regional columns (N, NE, CO_SE_S)."""
        return dict(self._data["regions"])

    def _region(self, region: str) -> str:
        key = region.strip().upper().replace("-", "_").replace(" ", "_")
        aliases = {
            "NORTE": "N",
            "NORTH": "N",
            "NORDESTE": "NE",
            "NORTHEAST": "NE",
            "SUDESTE": "CO_SE_S",
            "SOUTHEAST": "CO_SE_S",
            "SUL": "CO_SE_S",
            "SOUTH": "CO_SE_S",
            "CENTRO_OESTE": "CO_SE_S",
            "CENTRAL_WEST": "CO_SE_S",
            "CO_SE_S": "CO_SE_S",
            "CO/SE/S": "CO_SE_S",
            "CSS": "CO_SE_S",
        }
        key = aliases.get(key, key)
        if key not in self._data["regions"]:
            raise ValueError(
                f"unknown region {region!r}; use N, NE or CO_SE_S "
                "(Norte, Nordeste, Centro-Oeste/Sudeste/Sul)"
            )
        return key

    def _limit(self, parameter: Mapping[str, Any], region: str) -> Any:
        override = parameter.get("edition_limits", {}).get(self.edition)
        if override and region in override:
            return override[region]
        return parameter["limits"][region]

    def get_specification(self, region: str) -> dict[str, Any]:
        """Return every limit that applies to a region in this edition.

        Args:
            region: ``N``, ``NE``, ``CO_SE_S`` or a Portuguese/English name.

        Returns:
            Mapping with the region, edition, reference conditions, limits per
            parameter (unit, kind, limit, methods, note) and general requirements.
        """
        key = self._region(region)
        limits: dict[str, Any] = {}
        for name, parameter in self._data["parameters"].items():
            limits[name] = {
                "label": parameter["label"],
                "unit": parameter["unit"],
                "kind": parameter["kind"],
                "limit": self._limit(parameter, key),
                "methods": parameter.get("methods", ""),
                "note": parameter.get("note", ""),
            }
        return {
            "schema": SCHEMA,
            "region": key,
            "region_name": self._data["regions"][key]["name"],
            "edition": self.edition,
            "edition_info": self._data["editions"][self.edition],
            "reference_conditions": self._data["reference_conditions"],
            "limits": limits,
            "general_requirements": list(self._data["general_requirements"]),
        }

    def screen(
        self, region: str, measured: Mapping[str, float | None]
    ) -> dict[str, Any]:
        """Screen a gas-quality snapshot against the regional limits.

        Args:
            region: ``N``, ``NE``, ``CO_SE_S`` or a Portuguese/English name.
            measured: Parameter key to value, in the unit given by
                ``get_specification``. ``inerts`` is derived from ``n2`` and
                ``co2`` when absent. ``None`` marks a missing value.

        Returns:
            Result with ``summary`` (overall status ``COMPLIANT``,
            ``NON_COMPLIANT`` or ``NEEDS_DATA``), per-parameter ``results``
            (``PASS``, ``FAIL``, ``NO_DATA``, ``RECORD_ONLY``), ``advice`` for
            the failing parameters, the ``source`` chain and ``limitations``.
            A positive ``margin`` is the distance to the nearest limit on the
            compliant side.
        """
        key = self._region(region)
        values = dict(measured)
        derived: list[str] = []
        if (
            values.get("inerts") is None
            and values.get("n2") is not None
            and values.get("co2") is not None
        ):
            values["inerts"] = float(values["n2"]) + float(values["co2"])
            derived.append("inerts = n2 + co2")

        results: list[dict[str, Any]] = []
        for name, parameter in self._data["parameters"].items():
            limit = self._limit(parameter, key)
            value = values.get(name)
            entry: dict[str, Any] = {
                "parameter": name,
                "label": parameter["label"],
                "unit": parameter["unit"],
                "limit": limit,
                "value": value,
            }
            if value is not None and not math.isfinite(float(value)):
                raise ValueError(f"measured value for {name!r} is not finite")
            if limit == _RECORD:
                entry["status"] = "RECORD_ONLY" if value is not None else "NO_DATA"
                entry["margin"] = None
            elif value is None:
                entry["status"] = "NO_DATA"
                entry["margin"] = None
            else:
                entry.update(self._check(parameter["kind"], float(value), limit))
            results.append(entry)

        failed = [r for r in results if r["status"] == "FAIL"]
        missing = [
            r["parameter"]
            for r in results
            if r["status"] == "NO_DATA" and r["limit"] != _RECORD
        ]
        unrecorded = [
            r["parameter"]
            for r in results
            if r["status"] == "NO_DATA" and r["limit"] == _RECORD
        ]
        if failed:
            overall = "NON_COMPLIANT"
        elif missing:
            overall = "NEEDS_DATA"
        else:
            overall = "COMPLIANT"

        edition = self._data["editions"][self.edition]
        return {
            "schema": SCHEMA,
            "region": key,
            "edition": self.edition,
            "summary": {
                "overall_status": overall,
                "failed": [r["parameter"] for r in failed],
                "missing": missing,
                "record_not_supplied": unrecorded,
                "derived": derived,
                "annex_verified": edition["annex_verified"],
            },
            "results": results,
            "advice": self.advise(results),
            "source": {
                "instruments": self._data["instrument_chain"],
                "reference_conditions": self._data["reference_conditions"],
            },
            "limitations": self._limitations(edition["annex_verified"]),
        }

    @staticmethod
    def _check(kind: str, value: float, limit: Any) -> dict[str, Any]:
        if kind == "band":
            low, high = float(limit[0]), float(limit[1])
            margin = min(value - low, high - value)
            direction = None if margin >= -_EPS else ("low" if value < low else "high")
        elif kind == "max":
            margin = float(limit) - value
            direction = None if margin >= -_EPS else "high"
        elif kind == "min":
            margin = value - float(limit)
            direction = None if margin >= -_EPS else "low"
        else:
            raise ValueError(f"unsupported limit kind {kind!r}")
        return {
            "status": "PASS" if direction is None else "FAIL",
            "margin": margin,
            "direction": direction,
        }

    def advise(self, results: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """List process levers for every failing parameter.

        Args:
            results: The ``results`` list returned by ``screen``.

        Returns:
            One item per failing parameter with the direction of the exceedance,
            the shortfall or excess, and candidate levers to test with a
            validated NeqSim process model before acting.
        """
        advice: list[dict[str, Any]] = []
        for entry in results:
            if entry["status"] != "FAIL":
                continue
            levers = (
                self._data["levers"]
                .get(entry["parameter"], {})
                .get(entry["direction"], [])
            )
            advice.append(
                {
                    "parameter": entry["parameter"],
                    "direction": entry["direction"],
                    "exceedance": -entry["margin"],
                    "unit": entry["unit"],
                    "levers": list(levers),
                }
            )
        return advice

    @staticmethod
    def _limitations(annex_verified: bool) -> list[str]:
        notes = [
            "Screening only; not a certificate of conformity or a commercial delivery guarantee.",
            (
                "Values must be on the ANP reference basis (293.15 K, 101.325 kPa, dry); "
                "use convert_volumetric_basis for gas reported at 15 C or 0 C."
            ),
            "Water dew point must be referred to 1 atm and the hydrocarbon dew point to 4.5 MPa.",
            (
                "Special authorisations and bilateral agreements for different "
                "specifications are not modelled."
            ),
        ]
        if not annex_verified:
            notes.append(
                "The 982/2025 annex was not retrieved: limits not mentioned in ANP's news item "
                "are carried over from the 2008 annex. Verify against the published resolution "
                "before relying on a verdict."
            )
        return notes
