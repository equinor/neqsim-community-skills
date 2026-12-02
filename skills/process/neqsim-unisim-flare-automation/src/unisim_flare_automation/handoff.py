"""Turn a UniSim Flare run into inputs for NeqSim ``PsvFlareRateLimit``.

The runner writes ``pipes_f<factor>.csv``, ``sources_f<factor>.csv`` and ``network_edges.csv``.
:func:`rate_limit_inputs` reduces them to the arrays ``PsvFlareRateLimit`` needs; the
:func:`to_neqsim` helper builds the Java object when NeqSim is installed.
"""

from __future__ import annotations

import csv
import glob
import re
from pathlib import Path

from unisim_flare_automation.network import FlareNetwork

# ASME B36.10 outside diameters for NPS below 14 inch; from 14 inch the OD in inches equals the NPS
_OD_MM = {
    0.5: 21.3,
    0.75: 26.7,
    1.0: 33.4,
    1.5: 48.3,
    2.0: 60.3,
    3.0: 88.9,
    4.0: 114.3,
    6.0: 168.3,
    8.0: 219.1,
    10.0: 273.1,
    12.0: 323.9,
}


def nps_outside_diameter_mm(nominal: str, default_mm: float | None = None) -> float:
    """Outside diameter from a UniSim Flare nominal size such as ``"18 inch"``.

    Args:
        nominal: nominal size text.
        default_mm: value to return when the text has no number (UniSim dummy pipes show ``-``).

    Returns:
        Outside diameter, mm.

    Raises:
        ValueError: if the size cannot be read and no default is given.
    """
    m = re.match(r"\s*(\d+(?:\.\d+)?)", str(nominal))
    if not m:
        if default_mm is None:
            raise ValueError(f"cannot read nominal size {nominal!r}")
        return default_mm
    nps = float(m.group(1))
    return _OD_MM.get(nps, nps * 25.4)


def _read(path: str | Path) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def _num(v: str) -> float:
    return float(v) if v not in ("", None) else float("nan")


def rate_limit_inputs(
    run_dir: str | Path,
    mach_limit_tail: float = 0.7,
    mach_limit_header: float = 0.6,
    dummy_outside_diameter_mm: float = 219.1,
) -> dict:
    """Collect the PsvFlareRateLimit inputs from a run folder.

    Args:
        run_dir: folder written by :class:`~unisim_flare_automation.runner.FlareRunner`.
        mach_limit_tail: Mach limit for pipes that carry one scaled source only.
        mach_limit_header: Mach limit for every other pipe on a scaled-source route.
        dummy_outside_diameter_mm: OD for pipes without a nominal size (UniSim dummy pieces).

    Returns:
        Dict with ``factors``, ``base_rate_kgh``, ``segments`` (name, Di, t, length),
        ``relieving`` (per scaled source: name, P1, T, MW, route, back_pressure list),
        ``fixed`` (name, sound power level, route), ``mach_utilisation`` and
        ``back_pressure_utilisation`` (one value per factor).

    Raises:
        ValueError: if fewer than three converged factors are present.
    """
    run = Path(run_dir)
    net = FlareNetwork.from_csv(run / "network_edges.csv")
    files = sorted(glob.glob(str(run / "pipes_f*.csv")))
    factors = sorted(
        float(re.search(r"pipes_f([0-9.]+)\.csv$", f).group(1)) for f in files
    )
    if len(factors) < 3:
        raise ValueError(
            "need at least three converged rate factors for the back-pressure fit"
        )
    pipes = {f: _read(run / f"pipes_f{f:.3f}.csv") for f in factors}
    sources = {f: _read(run / f"sources_f{f:.3f}.csv") for f in factors}
    ref = pipes[factors[0]]
    segments = {}
    for r in ref:
        od = nps_outside_diameter_mm(r["Nominal"], dummy_outside_diameter_mm)
        t = _num(r["Wall_mm"])
        segments[r["Pipe"].strip().lower()] = {
            "name": r["Pipe"].strip(),
            "Di_mm": od - 2.0 * t,
            "t_mm": t,
            "length_m": _num(r["Len_m"]),
        }
    relieving, fixed = [], []
    scaled_rows = [
        s for s in sources[factors[0]] if s["Scaled"] in ("True", "true", "1")
    ]
    base = _num(scaled_rows[0]["Mass_kgh"]) / factors[0]
    path_pipes: set[str] = set()
    single_pipes: set[str] = set()
    for s in sources[factors[0]]:
        route = [p for p in net.route(s["Name"]) if p in segments]
        if s in scaled_rows:
            bp = []
            for f in factors:
                row = next(x for x in sources[f] if x["Name"] == s["Name"])
                bp.append(_num(row["BP_static_bara"]))
            relieving.append(
                {
                    "name": s["Name"],
                    "P1_bara": _num(s["Pin_bara"]) - _num(s["InletDp_bar"]),
                    "T_K": _num(s["T_C"]) + 273.15,
                    "MW": _num(s["MW"]),
                    "route": route,
                    "back_pressure_bara": bp,
                    "inlet_dp_bar": _num(s["InletDp_bar"]),
                }
            )
            path_pipes.update(route)
        else:
            fixed.append(
                {"name": s["Name"], "spl_dB": _num(s["SPL_dB"]), "route": route}
            )
    mach_u, bp_u = [], []
    for f in factors:
        w_one = base * f
        worst = 0.0
        for r in pipes[f]:
            key = r["Pipe"].strip().lower()
            if key not in path_pipes:
                continue
            single = abs(_num(r["W_kgh"]) - w_one) < 0.01 * w_one
            if single:
                single_pipes.add(key)
            lim = mach_limit_tail if single else mach_limit_header
            worst = max(worst, _num(r["MachMax"]) / lim)
        mach_u.append(worst)
        bp_u.append(
            max(
                _num(x["BP_total_bara"]) / _num(x["BP_allow_bara"])
                for x in sources[f]
                if x["Scaled"] in ("True", "true", "1")
            )
        )
    return {
        "factors": factors,
        "base_rate_kgh": base,
        "segments": segments,
        "relieving": relieving,
        "fixed": fixed,
        "mach_utilisation": mach_u,
        "back_pressure_utilisation": bp_u,
        "tail_pipes": sorted(single_pipes),
    }


def to_neqsim(inputs: dict, name: str = "flare PSV group"):
    """Build a NeqSim ``PsvFlareRateLimit`` from :func:`rate_limit_inputs` output.

    Args:
        inputs: output of :func:`rate_limit_inputs`.
        name: study name.

    Returns:
        The Java ``PsvFlareRateLimit`` object (call ``evaluate(credit, lo, hi)`` on it).

    Raises:
        ImportError: if NeqSim is not installed.
    """
    import jpype
    from neqsim import jneqsim

    pkg = jneqsim.process.safety.overpressure
    seg_cls = jpype.JClass(
        "neqsim.process.safety.overpressure.PsvFlareRateLimit$RouteSegment"
    )
    array_list = jpype.JClass("java.util.ArrayList")
    jdouble = jpype.JArray(jpype.JDouble)
    segs = {
        k: seg_cls(v["name"], float(v["Di_mm"]), float(v["t_mm"]), float(v["length_m"]))
        for k, v in inputs["segments"].items()
    }

    def route(keys):
        lst = array_list()
        for k in keys:
            lst.add(segs[k])
        return lst

    study = pkg.PsvFlareRateLimit(name, float(inputs["base_rate_kgh"]))
    for s in inputs["relieving"]:
        src = study.addRelievingSource(
            s["name"],
            float(s["P1_bara"]),
            float(s["T_K"]),
            float(s["MW"]),
            route(s["route"]),
        )
        src.setBackPressureData(
            jdouble(inputs["factors"]), jdouble(s["back_pressure_bara"])
        )
    for s in inputs["fixed"]:
        study.addFixedSource(s["name"], float(s["spl_dB"]), route(s["route"]))
    study.setMachData(jdouble(inputs["factors"]), jdouble(inputs["mach_utilisation"]))
    study.setBackPressureData(
        jdouble(inputs["factors"]), jdouble(inputs["back_pressure_utilisation"])
    )
    return study


__all__ = ["nps_outside_diameter_mm", "rate_limit_inputs", "to_neqsim"]
