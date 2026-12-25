"""Pure-Python reader, writer, and water handler for Eclipse E300 fluid files.

This module documents and implements the Eclipse 300 (E300) compositional EOS
keyword format used by PVTsim Nova and read by NeqSim's
``neqsim.thermo.util.readwrite.EclipseFluidReadWrite``.

It contains no proprietary fluid data. The water parameterization constants
match the public PVTsim water calibration that NeqSim already applies in
``EclipseFluidReadWrite.addWaterToFluid`` (volume shift 0.084004, parachor 10.0,
binary interaction parameter 0.5 against all other components).

The pure-Python path lets a skill or agent inspect, edit, and write E300 files
without a running Java/NeqSim environment. The companion ``neqsim_bridge`` module
loads such files into rigorous NeqSim fluids when NeqSim is available.
"""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass, field

_STANDARD_TEMP_C = 15.0

# Factors from FIELD units (degR, psia, ft3/lb-mole) to METRIC (K, bara, m3/kg-mole).
_FIELD_FACTORS = {
    "TCRIT": 1.0 / 1.8,
    "TBOIL": 1.0 / 1.8,
    "PCRIT": 0.0689475729,
    "VCRIT": 0.028316846592 / 0.45359237,
}
_UNSUPPORTED_UNITS = ("LAB", "PVT-M")
_KEYWORD = re.compile(r"[A-Z][A-Z0-9_+-]*$")
_REPEAT = re.compile(r"(\d+)\*(\S+)$")
# Kept keywords whose numbers have no unit, so they are the same in FIELD and METRIC.
_UNITLESS_KEYWORDS = ("LBCCOEF",)

# Per-component vector keywords that hold one numeric value per component.
_VECTOR_KEYWORDS = (
    "TCRIT",
    "PCRIT",
    "ACF",
    "OMEGAA",
    "OMEGAB",
    "MW",
    "TBOIL",
    "VCRIT",
    "ZCRIT",
    "SSHIFT",
    "PARACHOR",
    "ZI",
    "SSHIFTS",
)

# Constants of the equations of state for a component without tuning.
_EOS_OMEGA = {
    "PR": (0.457235529, 0.0777960739),
    "SRK": (0.42748, 0.08664),
}

# Water parameters of the public PVTsim water calibration (osebergfluid_water.e300).
# OMEGAA there is the Soave-Redlich-Kwong constant. In a Peng-Robinson deck it gives a
# 50 to 75 % too high water vapour pressure, so ``add_water`` uses the constants of the
# deck's equation of state unless ``pvtsim_omegaa`` is set.
WATER_E300_PARAMETERS = {
    "CNAME": "H2O",
    "TCRIT": 647.096,
    "PCRIT": 220.6,
    "ACF": 0.34400001168251,
    "OMEGAA": 0.427480012178421,
    "OMEGAB": 0.07780,
    "MW": 18.0153408050537,
    "TBOIL": 373.15,
    "VCRIT": 0.0559999880707264,
    "ZCRIT": 0.29159,
    "SSHIFT": 0.084004,
    "PARACHOR": 10.0,
    "ZI": 0.0,
    "SSHIFTS": 0.126143,
    # Binary interaction parameter between water and every other component.
    "BIC": 0.5,
}


@dataclass
class E300Fluid:
    """In-memory representation of an Eclipse E300 compositional fluid file.

    Vector attributes hold one value per component, in component order.
    ``bic`` (reservoir) and ``bics`` (surface) are full symmetric binary interaction
    parameter matrices. All values are in METRIC units, also after reading a FIELD deck.
    """

    names: list[str] = field(default_factory=list)
    eos: str = "PR"
    eos_correction: str | None = None
    reservoir_temp_c: float = 100.0
    standard_temp_c: float = _STANDARD_TEMP_C
    standard_pressure_bara: float = 1.01325
    tcrit: list[float] = field(default_factory=list)
    pcrit: list[float] = field(default_factory=list)
    acf: list[float] = field(default_factory=list)
    omegaa: list[float] = field(default_factory=list)
    omegab: list[float] = field(default_factory=list)
    mw: list[float] = field(default_factory=list)
    tboil: list[float] = field(default_factory=list)
    vcrit: list[float] = field(default_factory=list)
    zcrit: list[float] = field(default_factory=list)
    sshift: list[float] = field(default_factory=list)
    parachor: list[float] = field(default_factory=list)
    zi: list[float] = field(default_factory=list)
    sshifts: list[float] = field(default_factory=list)
    bic: list[list[float]] = field(default_factory=list)
    bics: list[list[float]] = field(default_factory=list)
    pedersen: bool = False
    # Keywords that this module does not interpret, kept and written back unchanged.
    # A keyword without a value block has an empty list.
    extra: dict[str, list[str]] = field(default_factory=dict)

    @property
    def ncomps(self) -> int:
        """Number of components in the fluid."""
        return len(self.names)

    def has_water(self) -> bool:
        """Return True when a water component (H2O) is already present."""
        return any(_is_water_name(name) for name in self.names)

    def _vector(self, keyword: str) -> list[float]:
        return getattr(self, keyword.lower())

    def validate(self) -> list[str]:
        """Return a list of structural problems, empty when the fluid is valid."""
        problems: list[str] = []
        n = self.ncomps
        if n == 0:
            problems.append("fluid has no components")
        for keyword in _VECTOR_KEYWORDS:
            values = self._vector(keyword)
            if values and len(values) != n:
                problems.append(f"{keyword} has {len(values)} values but expected {n}")
        for keyword, matrix in (("BIC", self.bic), ("BICS", self.bics)):
            if matrix and (len(matrix) != n or any(len(row) != n for row in matrix)):
                problems.append(
                    f"{keyword} matrix is not square with one row per component"
                )
        return problems


def _is_water_name(name: str) -> bool:
    normalized = name.strip().lower().replace(" ", "").replace("_", "").replace("-", "")
    return normalized in {"h2o", "water"}


def _strip_comment(line: str) -> str:
    return line.split("--", 1)[0]


def parse_e300(text: str) -> E300Fluid:
    """Parse Eclipse E300 file content into an :class:`E300Fluid`.

    FIELD decks are converted to METRIC. Keywords that are not interpreted are kept in
    ``extra``; a warning is issued for everything that cannot be carried over.

    Args:
        text: Full text content of an E300 file.

    Returns:
        Parsed :class:`E300Fluid`.

    Raises:
        ValueError: If the unit system is not supported, two unit systems are declared,
            or a value is not a number.
    """
    fluid = E300Fluid()
    lines = text.splitlines()
    units: str | None = None
    matrices: dict[str, list[float]] = {}
    given: set[str] = set()
    i = 0

    while i < len(lines):
        keyword = _strip_comment(lines[i]).replace("/", " ").strip()
        i += 1
        if keyword == "":
            continue
        if keyword in _UNSUPPORTED_UNITS:
            raise ValueError(
                f"E300 unit system {keyword} is not supported; export the deck in METRIC "
                "or FIELD units"
            )
        if keyword in ("METRIC", "FIELD"):
            if units not in (None, keyword):
                raise ValueError("The deck declares both METRIC and FIELD units")
            units = keyword
            continue
        if keyword == "PEDERSEN":
            fluid.pedersen = True
            continue
        if keyword in ("PRCORR", "PRLKCORR"):
            fluid.eos_correction = keyword
            continue
        if not _KEYWORD.match(keyword):
            warnings.warn(
                f"E300 line not understood and ignored: {keyword}", stacklevel=2
            )
            continue
        if keyword not in _KNOWN_BLOCKS and not _has_value_block(lines, i):
            fluid.extra[keyword] = []
            continue

        tokens, i = _read_tokens(lines, i)
        given.add(keyword)
        if keyword == "EOS":
            if tokens:
                fluid.eos = tokens[0]
        elif keyword == "RTEMP":
            if tokens:
                fluid.reservoir_temp_c = _numbers(keyword, tokens)[0]
        elif keyword == "STCOND":
            if len(tokens) >= 2:
                values = _numbers(keyword, tokens)
                fluid.standard_temp_c = values[0]
                fluid.standard_pressure_bara = values[1]
        elif keyword == "CNAMES":
            fluid.names = [token.strip("'\"") for token in tokens]
        elif keyword in _VECTOR_KEYWORDS:
            setattr(fluid, keyword.lower(), _numbers(keyword, tokens))
        elif keyword in ("BIC", "BICS"):
            matrices[keyword] = _numbers(keyword, tokens)
        elif keyword != "NCOMPS":
            fluid.extra[keyword] = tokens

    if "BIC" in matrices:
        fluid.bic = _build_bic_matrix(matrices["BIC"], fluid.ncomps)
    if "BICS" in matrices:
        fluid.bics = _build_bic_matrix(matrices["BICS"], fluid.ncomps)
    if units == "FIELD":
        _field_to_metric(fluid, given)
    return fluid


_KNOWN_BLOCKS = (
    *_VECTOR_KEYWORDS,
    "EOS",
    "NCOMPS",
    "RTEMP",
    "STCOND",
    "CNAMES",
    "BIC",
    "BICS",
)


def _has_value_block(lines: list[str], start: int) -> bool:
    """Whether the next line with content holds values rather than another keyword."""
    for line in lines[start:]:
        content = _strip_comment(line).strip()
        if content:
            return not _KEYWORD.match(content)
    return False


def _numbers(keyword: str, tokens: list[str]) -> list[float]:
    """Convert tokens to numbers and expand Eclipse repeat counts such as ``2*0.5``."""
    values: list[float] = []
    for token in tokens:
        repeat = _REPEAT.match(token)
        count, number = (int(repeat[1]), repeat[2]) if repeat else (1, token)
        try:
            values.extend([float(number.replace("D", "E").replace("d", "e"))] * count)
        except ValueError:
            raise ValueError(
                f"{keyword} holds {token!r}, which is not a number"
            ) from None
    return values


def _field_to_metric(fluid: E300Fluid, given: set[str]) -> None:
    """Convert the ``given`` keywords of a FIELD deck to METRIC units in place."""
    for keyword, factor in _FIELD_FACTORS.items():
        setattr(
            fluid, keyword.lower(), [value * factor for value in fluid._vector(keyword)]
        )
    if "RTEMP" in given:
        fluid.reservoir_temp_c = (fluid.reservoir_temp_c - 32.0) / 1.8
    if "STCOND" in given:
        fluid.standard_temp_c = (fluid.standard_temp_c - 32.0) / 1.8
        fluid.standard_pressure_bara *= _FIELD_FACTORS["PCRIT"]
    for keyword in [
        k for k, v in fluid.extra.items() if v and k not in _UNITLESS_KEYWORDS
    ]:
        del fluid.extra[keyword]
        warnings.warn(
            f"{keyword} was left out: its FIELD values cannot be converted to METRIC",
            stacklevel=3,
        )


def _read_tokens(lines: list[str], start: int) -> tuple[list[str], int]:
    """Read whitespace-separated tokens until a ``/`` terminator or blank line.

    Args:
        lines: All file lines.
        start: Index to begin reading from.

    Returns:
        Tuple of (token list, next line index). The ``/`` terminator is removed.
    """
    tokens: list[str] = []
    i = start
    while i < len(lines):
        content = _strip_comment(lines[i])
        i += 1
        if content.strip() == "" and not tokens:
            # Allow a leading comment-only line before the value block.
            if lines[i - 1].strip().startswith("--"):
                continue
            break
        values, terminator, _ = content.partition("/")
        tokens.extend(values.split())
        if terminator:
            break
    return tokens, i


def _build_bic_matrix(values: list[float], n: int) -> list[list[float]]:
    """Build a symmetric BIC matrix from lower-triangular values.

    The E300 BIC block lists, for component ``r`` (1-based, r = 1..n-1), the
    ``r`` interaction values against components ``0..r-1``.

    Args:
        values: Flat lower-triangular value list.
        n: Number of components.

    Returns:
        Symmetric ``n x n`` matrix with a zero diagonal.
    """
    matrix = [[0.0 for _ in range(n)] for _ in range(n)]
    if n <= 1:
        return matrix
    idx = 0
    for r in range(1, n):
        for c in range(r):
            if idx < len(values):
                matrix[r][c] = values[idx]
                matrix[c][r] = values[idx]
                idx += 1
    return matrix


def add_water(
    fluid: E300Fluid, water_kij: float = 0.5, *, pvtsim_omegaa: bool = False
) -> E300Fluid:
    """Add a water component (H2O) to an :class:`E300Fluid` in place.

    Water is appended as the last component with the public PVTsim water
    parameters (see :data:`WATER_E300_PARAMETERS`), zero mole fraction, and a
    binary interaction parameter of ``water_kij`` against every other component.
    ``OMEGAA`` and ``OMEGAB`` are the constants of the equation of state in the deck.

    Args:
        fluid: Fluid to modify.
        water_kij: Binary interaction parameter between water and all other
            components (PVTsim default 0.5).
        pvtsim_omegaa: Write the values of a PVTsim ``*_water.e300`` file (0.42748 and
            0.07780) instead. In NeqSim and Eclipse this raises the water vapour
            pressure of a Peng-Robinson fluid by 50 to 75 %.

    Returns:
        The same fluid instance, now containing water.
    """
    if fluid.has_water():
        return fluid

    params = dict(WATER_E300_PARAMETERS)
    if not pvtsim_omegaa:
        if fluid.eos not in _EOS_OMEGA:
            raise ValueError(f"Water constants are not known for EOS {fluid.eos}")
        params["OMEGAA"], params["OMEGAB"] = _EOS_OMEGA[fluid.eos]
    per_component = [k for k, v in fluid.extra.items() if len(v) == fluid.ncomps > 1]
    if per_component:
        warnings.warn(
            f"{', '.join(per_component)} may hold one value per component and got no "
            "value for water; check it before use",
            stacklevel=2,
        )
    fluid.names.append(params["CNAME"])

    _append_if_present(fluid.tcrit, params["TCRIT"], fluid.ncomps)
    _append_if_present(fluid.pcrit, params["PCRIT"], fluid.ncomps)
    _append_if_present(fluid.acf, params["ACF"], fluid.ncomps)
    _append_if_present(fluid.omegaa, params["OMEGAA"], fluid.ncomps)
    _append_if_present(fluid.omegab, params["OMEGAB"], fluid.ncomps)
    _append_if_present(fluid.mw, params["MW"], fluid.ncomps)
    _append_if_present(fluid.tboil, params["TBOIL"], fluid.ncomps)
    _append_if_present(fluid.vcrit, params["VCRIT"], fluid.ncomps)
    _append_if_present(fluid.zcrit, params["ZCRIT"], fluid.ncomps)
    _append_if_present(fluid.sshift, params["SSHIFT"], fluid.ncomps)
    _append_if_present(fluid.parachor, params["PARACHOR"], fluid.ncomps)
    _append_if_present(fluid.zi, params["ZI"], fluid.ncomps)
    _append_if_present(fluid.sshifts, params["SSHIFTS"], fluid.ncomps)

    n = fluid.ncomps
    if not fluid.bic:
        fluid.bic = [[0.0] * (n - 1) for _ in range(n - 1)]
    for matrix in (fluid.bic, fluid.bics):
        if matrix:
            for row in matrix:
                row.append(water_kij)
            matrix.append([water_kij] * (n - 1) + [0.0])
    return fluid


def _append_if_present(vector: list[float], value: float, target_len: int) -> None:
    """Append ``value`` to ``vector`` only when the vector was populated.

    Args:
        vector: Per-component vector that may or may not have been read.
        value: Water value to append.
        target_len: Component count after the water name was appended.
    """
    if vector and len(vector) == target_len - 1:
        vector.append(value)


def serialize_e300(fluid: E300Fluid) -> str:
    """Serialize an :class:`E300Fluid` back to E300 keyword text.

    The output uses one component value per line and one BIC row per line, which
    is a valid E300 layout that NeqSim's ``EclipseFluidReadWrite`` reads back.

    Args:
        fluid: Fluid to serialize.

    Returns:
        E300 file content as a string.
    """
    out: list[str] = []
    out.append("-- Eclipse 300 Compositional EOS File")
    out.append("-- Generated by neqsim-e300-fluid-io")
    out.append("-- Units")
    out.append("METRIC")
    out.append("-- Number of components:")
    out.append("NCOMPS")
    out.append(f"{fluid.ncomps} /")
    out.append("-- Equation of state")
    out.append("EOS")
    out.append(f"{fluid.eos} /")
    if fluid.eos_correction:
        out.append(fluid.eos_correction)
    out.append("-- Reservoir temperature (C)")
    out.append("RTEMP")
    out.append(f"    {_format(fluid.reservoir_temp_c)} /")
    out.append("-- Standard Conditions (C and bara)")
    out.append("STCOND")
    out.append(
        f"   {_format(fluid.standard_temp_c)}    "
        f"{_format(fluid.standard_pressure_bara)}  /"
    )
    out.append("-- Component names")
    out.append("CNAMES")
    out.extend(fluid.names)
    out.append("/")

    _write_vector(out, "-- Tc (K)", "TCRIT", fluid.tcrit)
    _write_vector(out, "-- Pc (Bar)", "PCRIT", fluid.pcrit)
    _write_vector(out, "-- Omega", "ACF", fluid.acf)
    _write_vector(out, "-- OmegaA", "OMEGAA", fluid.omegaa)
    _write_vector(out, "-- OmegaB", "OMEGAB", fluid.omegab)
    _write_vector(out, "-- Molecular weights", "MW", fluid.mw)
    _write_vector(out, "-- Boiling points (K)", "TBOIL", fluid.tboil)
    _write_vector(out, "-- Critical volumes (m3/kg-mole)", "VCRIT", fluid.vcrit)
    _write_vector(out, "-- Critical Z-factors", "ZCRIT", fluid.zcrit)
    _write_vector(out, "-- Volume translation/co-volume", "SSHIFT", fluid.sshift)
    _write_vector(out, "-- Parachors (dyn/cm)", "PARACHOR", fluid.parachor)
    _write_vector(out, "-- Overall composition", "ZI", fluid.zi)
    _write_matrix(out, "-- Binary interaction coefficients", "BIC", fluid.bic)

    if fluid.pedersen:
        out.append("-- Viscosity correlation")
        out.append("PEDERSEN")

    _write_vector(
        out,
        "-- Volume translation/co-volume at surface conditions",
        "SSHIFTS",
        fluid.sshifts,
    )
    _write_matrix(
        out,
        "-- Binary interaction coefficients at surface conditions",
        "BICS",
        fluid.bics,
    )
    for keyword, tokens in fluid.extra.items():
        out.append(keyword)
        if tokens:
            out.append("   " + " ".join(tokens) + " /")

    return "\n".join(out) + "\n"


def _format(value: float) -> str:
    return f"{value:.10g}"


def _write_vector(
    out: list[str], comment: str, keyword: str, values: list[float]
) -> None:
    if not values:
        return
    out.append(comment)
    out.append(keyword)
    out.extend("   " + _format(value) for value in values)
    out.append("/")


def _write_matrix(
    out: list[str], comment: str, keyword: str, matrix: list[list[float]]
) -> None:
    if not matrix:
        return
    out.append(comment)
    out.append(keyword)
    for r in range(1, len(matrix)):
        out.append("  " + "  ".join(_format(matrix[r][c]) for c in range(r)))
    out.append("/")


def read_e300_file(path: str) -> E300Fluid:
    """Read an E300 file from disk into an :class:`E300Fluid`.

    Args:
        path: Path to the E300 file.

    Returns:
        Parsed fluid.
    """
    with open(path, "r", encoding="utf-8-sig") as handle:
        return parse_e300(handle.read())


def write_e300_file(fluid: E300Fluid, path: str) -> None:
    """Write an :class:`E300Fluid` to disk in E300 keyword format.

    Args:
        fluid: Fluid to write.
        path: Destination path.
    """
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(serialize_e300(fluid))


def add_water_to_e300_file(
    input_path: str,
    output_path: str,
    water_kij: float = 0.5,
    *,
    pvtsim_omegaa: bool = False,
) -> E300Fluid:
    """Read an E300 file, add a water component, and write a new E300 file.

    This has the structure of a PVTsim ``*_water.e300`` file: water is appended as the
    last component with a binary interaction parameter of ``water_kij`` against all other
    components. See :func:`add_water` for the parameters.

    Args:
        input_path: Source E300 file without water.
        output_path: Destination E300 file with water added.
        water_kij: Water binary interaction parameter (PVTsim default 0.5).
        pvtsim_omegaa: Use the ``OMEGAA`` of a PVTsim file; see :func:`add_water`.

    Returns:
        The water-containing fluid that was written.
    """
    fluid = read_e300_file(input_path)
    add_water(fluid, water_kij=water_kij, pvtsim_omegaa=pvtsim_omegaa)
    write_e300_file(fluid, output_path)
    return fluid
