from __future__ import annotations

from collections.abc import Mapping, Sequence
from csv import DictReader
from csv import Error as CsvError
from dataclasses import dataclass
from functools import lru_cache
from importlib.metadata import PackageNotFoundError, distribution
from importlib.util import find_spec
from io import TextIOWrapper
from math import isfinite
from zipfile import BadZipFile, ZipFile

FLAG_ALIASES = {
    "water": {"water", "h2o"},
    "CO2": {"co2", "carbon dioxide"},
    "H2S": {"h2s", "hydrogen sulfide", "hydrogen sulphide"},
}


@dataclass(frozen=True)
class FluidQualityResult:
    total_fraction: float
    total_within_tolerance: bool
    negative_components: tuple[str, ...]
    missing_components: tuple[str, ...]
    flagged_components: dict[str, float]
    warnings: tuple[str, ...]
    is_usable: bool
    neqsim_available: bool
    component_catalog_basis: str | None = None
    unknown_components: tuple[str, ...] = ()


@lru_cache(maxsize=1)
def _installed_component_catalog() -> tuple[str, frozenset[str]] | None:
    """Read the installed wheel's static component names without starting Java."""
    try:
        installed = distribution("neqsim")
        catalogs: list[frozenset[str]] = []
        for member in installed.files or ():
            if member.parts[:2] != ("neqsim", "lib") or member.suffix != ".jar":
                continue
            with ZipFile(installed.locate_file(member)) as archive:
                if "data/COMP.csv" not in archive.namelist():
                    continue
                with TextIOWrapper(
                    archive.open("data/COMP.csv"), encoding="utf-8-sig", newline=""
                ) as stream:
                    rows = DictReader(stream)
                    if "NAME" not in (rows.fieldnames or ()):
                        return None
                    names = frozenset(
                        row["NAME"].strip() for row in rows if row.get("NAME")
                    )
                    if not names:
                        return None
                    catalogs.append(names)
        # Do not guess which catalog applies if the installed JARs disagree.
        if not catalogs or any(catalog != catalogs[0] for catalog in catalogs):
            return None
        return f"NeqSim {installed.version} packaged COMP.csv", catalogs[0]
    except (PackageNotFoundError, OSError, BadZipFile, UnicodeError, CsvError):
        return None


class FluidQualityChecker:
    """Check public compositions for positive fractions of required components."""

    def __init__(
        self,
        required_components: Sequence[str] = ("methane",),
        tolerance: float = 1.0e-6,
    ) -> None:
        if tolerance <= 0.0 or not isfinite(tolerance):
            raise ValueError("tolerance must be a positive finite number")
        self.required_components = tuple(required_components)
        self.tolerance = tolerance

    def check(self, composition: Mapping[str, float]) -> FluidQualityResult:
        if not composition:
            raise ValueError("composition must contain at least one component")

        normalized: dict[str, float] = {}
        spellings: dict[str, str] = {}
        for name, value in composition.items():
            if isinstance(value, bool) or not isfinite(value):
                raise ValueError(f"fraction for {name} must be a finite number")
            key = self._component_key(name)
            if key in spellings:
                raise ValueError(
                    f"{spellings[key]!r} and {name!r} name the same component; "
                    "supply it once with the total fraction"
                )
            normalized[key] = value
            spellings[key] = name

        total_fraction = sum(normalized.values())
        total_within_tolerance = abs(total_fraction - 1.0) <= self.tolerance
        negative_components = tuple(
            original_name for original_name, value in composition.items() if value < 0.0
        )
        missing_components = tuple(
            component
            for component in self.required_components
            if normalized.get(self._component_key(component), 0.0) <= 0.0
        )
        flagged_components = self._flagged_components(normalized)
        warnings = self._warnings(
            total_fraction,
            total_within_tolerance,
            negative_components,
            missing_components,
            flagged_components,
        )

        neqsim_available = find_spec("neqsim") is not None
        catalog = _installed_component_catalog() if neqsim_available else None
        unknown_components: tuple[str, ...] = ()
        catalog_basis = None
        if catalog is not None:
            catalog_basis, catalog_names = catalog
            known = {self._component_key(name) for name in catalog_names}
            unknown_components = tuple(
                original for key, original in spellings.items() if key not in known
            )
            if unknown_components:
                warnings += (
                    "not in installed NeqSim component catalog: "
                    + ", ".join(unknown_components)
                    + "; verify spelling, aliases or user-defined/plus fractions",
                )
        elif neqsim_available:
            warnings += ("installed NeqSim component catalog could not be checked",)

        return FluidQualityResult(
            total_fraction=round(total_fraction, 10),
            total_within_tolerance=total_within_tolerance,
            negative_components=negative_components,
            missing_components=missing_components,
            flagged_components=flagged_components,
            warnings=warnings,
            is_usable=not negative_components
            and not missing_components
            and total_within_tolerance,
            neqsim_available=neqsim_available,
            component_catalog_basis=catalog_basis,
            unknown_components=unknown_components,
        )

    @staticmethod
    def _normalize_name(name: str) -> str:
        return " ".join(
            name.strip().lower().replace("_", " ").replace("-", " ").split()
        )

    @classmethod
    def _component_key(cls, name: str) -> str:
        key = cls._normalize_name(name)
        for display_name, aliases in FLAG_ALIASES.items():
            if key in aliases:
                return display_name.lower()
        return key

    @staticmethod
    def _flagged_components(normalized: Mapping[str, float]) -> dict[str, float]:
        flags: dict[str, float] = {}
        for display_name in FLAG_ALIASES:
            value = normalized.get(display_name.lower(), 0.0)
            if value > 0.0:
                flags[display_name] = round(value, 10)
        return flags

    @staticmethod
    def _warnings(
        total_fraction: float,
        total_within_tolerance: bool,
        negative_components: tuple[str, ...],
        missing_components: tuple[str, ...],
        flagged_components: Mapping[str, float],
    ) -> tuple[str, ...]:
        warnings: list[str] = []
        if not total_within_tolerance:
            warnings.append(f"composition sum is {total_fraction:.8f}, expected 1.0")
        if negative_components:
            warnings.append("negative fractions: " + ", ".join(negative_components))
        if missing_components:
            warnings.append(
                "missing required components: " + ", ".join(missing_components)
            )
        for component in flagged_components:
            warnings.append(
                f"{component} present; check whether this matters for the simulation basis"
            )
        return tuple(warnings)
