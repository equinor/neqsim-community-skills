"""Simultaneous acceptance check of flare-network trials solved by the runner.

A relief study usually limits the rate through a group of PSVs by several criteria at once: Mach number per pipe class
(tail pipe, sub-header, main header), Mach number at the flare-tip exit, rho v^2 in every flowing pipe, back pressure
at each PSV outlet and acoustic-induced vibration (AIV). The accepted rate is the highest trial at which every
criterion passes together; the governing criterion is only the first one that fails.

This module classifies the pipes from the network graph, evaluates each converged trial written by the runner
(``pipes_f*.csv``, ``sources_f*.csv``) against user limits, and selects the initial, final accepted and first failed
trials. AIV margins come from NeqSim (``PsvFlareRateLimit``) through :func:`unisim_flare_automation.to_neqsim`.
"""

from __future__ import annotations

import csv
import glob
import math
import os
import re
from dataclasses import dataclass

from unisim_flare_automation.network import FlareNetwork, _norm

P_ATM_BARA = 1.01325
R_GAS = 8.314462618


@dataclass(frozen=True)
class AcceptanceLimits:
    """Acceptance limits of one study. All values come from the project basis; there are no defaults.

    Attributes:
        back_pressure_barg: maximum back pressure at each PSV outlet, barg.
        mach_tail_pipe: Mach limit in tail pipes (PSV outlet to the first tee).
        mach_sub_header: Mach limit in sub-headers (pipes carrying only flow from the PSV group).
        mach_main_header: Mach limit in main headers (pipes that also carry other sources).
        mach_tip: Mach limit at the flare-tip exit plane.
        rho_v2: maximum rho v^2 in any flowing pipe, kg/(m s^2).
        back_pressure_basis: ``"total"`` (stricter) or ``"built-up"`` for the back-pressure criterion.
        mach_drum_to_tip: Mach limit in the header from the flare knock-out drum to the flare tip. A project
            basis often allows a higher Mach number there than in the main headers upstream of the drum. ``None``
            (default) keeps these pipes in their sub-header or main-header class.
    """

    back_pressure_barg: float
    mach_tail_pipe: float
    mach_sub_header: float
    mach_main_header: float
    mach_tip: float
    rho_v2: float
    back_pressure_basis: str = "total"
    mach_drum_to_tip: float | None = None

    @classmethod
    def common_study_basis(cls, header_mach: float = 0.8) -> AcceptanceLimits:
        """Return a commonly requested basis for the maximum PSV rate into a flare network.

        Total back pressure 12 barg, tail pipes Mach 0.7, all headers upstream of the knock-out drum
        ``header_mach``, the drum-to-tip header and the tip exit Mach 1.0, rho v2 200 000 kg/(m s^2). Use it
        only when the requester confirms it, and record it as the study basis: a design standard can set a
        lower header limit (often 0.6).

        Args:
            header_mach: Mach limit for sub-headers and main headers upstream of the knock-out drum.

        Returns:
            The acceptance limits.
        """
        return cls(
            back_pressure_barg=12.0,
            mach_tail_pipe=0.7,
            mach_sub_header=header_mach,
            mach_main_header=header_mach,
            mach_tip=1.0,
            rho_v2=200000.0,
            back_pressure_basis="total",
            mach_drum_to_tip=1.0,
        )


def classify_pipes(
    network: FlareNetwork,
    tees: set[str],
    psv_names: list[str],
    control_names: list[str],
    drums: set[str] | None = None,
) -> dict[str, str]:
    """Classify every pipe on a PSV or control-valve route.

    A tail pipe runs from the PSV outlet to the first tee. Downstream of that, a pipe that also lies on a
    control-valve route is a main header, otherwise a sub-header. With ``drums`` given, a pipe downstream of a
    knock-out drum on a PSV route is a ``drum-to-tip header``. Pipes only on control-valve routes are
    ``control-valve tail pipe`` up to the first tee and ``control-valve line`` after it.

    Args:
        network: flare network graph.
        tees: names of the tee units (any case).
        psv_names: relieving PSVs of the group.
        control_names: other active sources (control valves, other PSVs) in the scenario.
        drums: names of the knock-out drums (any case). ``None`` or empty: no separate class downstream of a drum.

    Returns:
        Map of normalised pipe name to class.
    """
    tees = {_norm(t) for t in tees}
    drums = {_norm(d) for d in (drums or ())}
    other: set[str] = set()
    other_tail: set[str] = set()
    for name in control_names:
        tail = True
        for node in network.route(name, pipes_only=False):
            if node in tees:
                tail = False
            if node not in network.pipe_names:
                continue
            other.add(node)
            if tail:
                other_tail.add(node)
    out: dict[str, str] = {}
    group: set[str] = set()
    for psv in psv_names:
        tail = True
        after_drum = False
        for node in network.route(psv, pipes_only=False):
            if node in tees:
                tail = False
            if node in drums:
                after_drum = True
            if node not in network.pipe_names:
                continue
            group.add(node)
            if after_drum:
                out[node] = "drum-to-tip header"
            elif tail:
                out[node] = "tail pipe"
            elif node not in out:
                out[node] = "main header" if node in other else "sub-header"
    for node in other - group:
        out[node] = (
            "control-valve tail pipe" if node in other_tail else "control-valve line"
        )
    return out


def tip_exit_mach(
    mass_kgh: float,
    t0_c: float,
    mw: float,
    k: float,
    tip_diameter_mm: float,
    p_exit_bara: float = P_ATM_BARA,
) -> float:
    """Mach number at the flare-tip exit plane at the given static exit pressure.

    The temperature follows the adiabatic relation from the stagnation temperature. When the mass flux exceeds
    the sonic flux at the exit pressure the tip is choked and the returned value is 1 plus the relative excess, so
    that a value above 1 still reads as a failure of a Mach-1 limit.

    Args:
        mass_kgh: mass flow through the tip, kg/h.
        t0_c: stagnation temperature, C.
        mw: molar mass, kg/kmol.
        k: heat capacity ratio.
        tip_diameter_mm: tip exit diameter, mm.
        p_exit_bara: static exit pressure, bara.

    Returns:
        Exit-plane Mach number.

    Raises:
        ValueError: if the diameter or flow is not positive.
    """
    if tip_diameter_mm <= 0 or mass_kgh <= 0:
        raise ValueError("tip_diameter_mm and mass_kgh must be positive")
    g = mass_kgh / 3600.0 / (math.pi / 4.0 * (tip_diameter_mm / 1000.0) ** 2)
    t0 = t0_c + 273.15

    def flux(mach: float) -> float:
        t = t0 / (1.0 + 0.5 * (k - 1.0) * mach * mach)
        return p_exit_bara * 1e5 * mach * math.sqrt(k * mw / 1000.0 / (R_GAS * t))

    sonic = flux(1.0)
    if g >= sonic:
        return 1.0 + (g - sonic) / sonic
    lo, hi = 0.0, 1.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if flux(mid) < g else (lo, mid)
    return 0.5 * (lo + hi)


def superimposed_back_pressure(factors: list[float], total_bara: list[float]) -> float:
    """Superimposed back pressure: total back pressure fitted quadratically in the rate factor at zero flow.

    Args:
        factors: rate factors of the converged trials (at least three).
        total_bara: total back pressure at the PSV outlet for each factor, bara.

    Returns:
        Back pressure at zero PSV flow, bara.

    Raises:
        ValueError: with fewer than three points.
    """
    if len(factors) < 3:
        raise ValueError("need at least three trials for the quadratic fit")
    sx = [sum(f**p for f in factors) for p in range(5)]
    sy = [sum(y * f**p for f, y in zip(factors, total_bara)) for p in range(3)]
    a = [[sx[0], sx[1], sx[2]], [sx[1], sx[2], sx[3]], [sx[2], sx[3], sx[4]]]
    b = sy[:]
    for i in range(3):
        piv = max(range(i, 3), key=lambda r: abs(a[r][i]))
        a[i], a[piv], b[i], b[piv] = a[piv], a[i], b[piv], b[i]
        for r in range(i + 1, 3):
            m = a[r][i] / a[i][i]
            for c in range(i, 3):
                a[r][c] -= m * a[i][c]
            b[r] -= m * b[i]
    c = [0.0, 0.0, 0.0]
    for i in (2, 1, 0):
        c[i] = (b[i] - sum(a[i][j] * c[j] for j in range(i + 1, 3))) / a[i][i]
    return c[0]


def _read(path: str) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def _num(value: object) -> float:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return float("nan")


def evaluate_run(
    run_dir: str,
    psv_names: list[str],
    limits: AcceptanceLimits,
    tip_diameter_mm: float,
    aiv_margin_db=None,
    superimposed_bara: dict[str, float] | float | None = None,
) -> dict:
    """Evaluate every converged trial of a runner output folder against all criteria.

    Args:
        run_dir: runner output folder with ``network_edges.csv``, ``pipes_f*.csv`` and ``sources_f*.csv``.
        psv_names: relieving PSVs of the group (equal split is checked).
        limits: acceptance limits.
        tip_diameter_mm: flare-tip exit diameter, mm.
        aiv_margin_db: optional callable ``rate per PSV (kg/h) -> worst AIV margin (dB)``, for example
            ``lambda w: study.aivMargin(w / base_rate, False)`` on a NeqSim ``PsvFlareRateLimit``; 0 dB is the
            limit.
        superimposed_bara: superimposed back pressure at the PSV outlets, bara: one value for all PSVs or a map
            by PSV name. Use the back pressure of a solve with the other sources flowing alone. ``None`` fits
            the trials and extrapolates to zero PSV flow, never below atmospheric pressure.

    Returns:
        Dict with ``pipe_class``, ``superimposed_bara``, ``superimposed_basis``, ``rows`` (one per trial with
        utilisation per criterion, ``all_pass`` and ``failing``) and ``trials`` (initial, final_accepted,
        first_failed). Each row also reports the Mach number in the tail pipes of the other sources
        (``mach_control-valve tail pipe`` and ``other_tail_pass`` against the tail-pipe limit). This value is not
        part of ``utilisation``: it falls as the PSV rate rises, so it cannot limit the maximum PSV rate, but it
        can fail at low PSV rates.

    Raises:
        FileNotFoundError: if no trial files are found.
    """
    edges = _read(os.path.join(run_dir, "network_edges.csv"))
    network = FlareNetwork(edges)
    tees = {e["From"] for e in edges if e["FromType"] == "Tees"}
    drums = (
        {e["From"] for e in edges if "Separator" in e["FromType"]}
        if limits.mach_drum_to_tip is not None
        else set()
    )
    files = glob.glob(os.path.join(run_dir, "pipes_f*.csv"))
    if not files:
        raise FileNotFoundError(f"no pipes_f*.csv in {run_dir}")
    tags = sorted(re.search(r"pipes_f([0-9.]+)\.csv$", f).group(1) for f in files)
    psv_keys = {_norm(p) for p in psv_names}
    first_sources = _read(os.path.join(run_dir, f"sources_f{tags[0]}.csv"))
    others = [s["Name"] for s in first_sources if _norm(s["Name"]) not in psv_keys]
    pipe_class = classify_pipes(network, tees, psv_names, others, drums)
    tip_inlet = next(_norm(e["To"]) for e in edges if e["FromType"] == "Tips")
    mach_limit = {
        "tail pipe": limits.mach_tail_pipe,
        "sub-header": limits.mach_sub_header,
        "main header": limits.mach_main_header,
    }
    if limits.mach_drum_to_tip is not None:
        mach_limit["drum-to-tip header"] = limits.mach_drum_to_tip
    other_tail = "control-valve tail pipe"
    rows = []
    for tag in tags:
        pipes = {
            _norm(r["Pipe"]): r
            for r in _read(os.path.join(run_dir, f"pipes_f{tag}.csv"))
        }
        src = {
            _norm(r["Name"]): r
            for r in _read(os.path.join(run_dir, f"sources_f{tag}.csv"))
        }
        group = [src[p] for p in psv_keys if p in src]
        rates = [_num(s["Mass_kgh"]) for s in group]
        row: dict = {
            "tag": tag,
            "W_psv_kgh": max(rates),
            "W_total_kgh": sum(rates),
            "split_ratio": max(rates) / min(rates),
            "bp_total_bara": {
                s["Name"].strip(): _num(s["BP_total_bara"]) for s in group
            },
        }
        for cls in mach_limit:
            cand = [
                (_num(p["MachMax"]), n)
                for n, p in pipes.items()
                if pipe_class.get(n) == cls
            ]
            row["mach_" + cls], row["mach_" + cls + "_pipe"] = (
                max(cand) if cand else (float("nan"), "")
            )
        cv_tail = [
            (_num(p["MachMax"]), n)
            for n, p in pipes.items()
            if pipe_class.get(n) == other_tail
        ]
        row["mach_" + other_tail], row["mach_" + other_tail + "_pipe"] = (
            max(cv_tail) if cv_tail else (float("nan"), "")
        )
        row["other_tail_pass"] = (
            not cv_tail or row["mach_" + other_tail] <= limits.mach_tail_pipe
        )
        flowing = [
            (_num(p["RhoV2Max"]), n)
            for n, p in pipes.items()
            if _num(p.get("W_kgh")) > 0
        ]
        row["rho_v2"], row["rho_v2_pipe"] = (
            max(flowing) if flowing else (float("nan"), "")
        )
        tip = pipes[tip_inlet]
        k = sum(_num(s["k"]) for s in src.values()) / len(src)
        row["mach_tip"] = tip_exit_mach(
            _num(tip["W_kgh"]), _num(tip["T_in"]), _num(tip["MW"]), k, tip_diameter_mm
        )
        rows.append(row)
    factors = [r["W_psv_kgh"] / rows[-1]["W_psv_kgh"] for r in rows]
    superimposed = {}
    for name in rows[0]["bp_total_bara"]:
        totals = [r["bp_total_bara"][name] for r in rows]
        if isinstance(superimposed_bara, dict):
            given = {_norm(k): v for k, v in superimposed_bara.items()}
            superimposed[name] = float(given[_norm(name)])
        elif superimposed_bara is not None:
            superimposed[name] = float(superimposed_bara)
        else:
            fitted = (
                superimposed_back_pressure(factors, totals)
                if len(rows) >= 3
                else min(totals)
            )
            # an extrapolation below atmospheric pressure would make the built-up pressure exceed the total
            superimposed[name] = max(fitted, P_ATM_BARA)
    basis = (
        "given"
        if superimposed_bara is not None
        else "fit to zero PSV flow, not below atmospheric"
    )
    for r, f in zip(rows, factors):
        r["factor_of_last"] = f
        total = max(r["bp_total_bara"].values()) - P_ATM_BARA
        builtup = max(v - superimposed[n] for n, v in r["bp_total_bara"].items())
        r["bp_total_barg"], r["bp_builtup_bar"] = total, builtup
        bp = total if limits.back_pressure_basis == "total" else builtup
        u = {
            "back pressure": bp / limits.back_pressure_barg,
            "Mach flare tip": r["mach_tip"] / limits.mach_tip,
            "rho v2": r["rho_v2"] / limits.rho_v2,
        }
        for cls, lim in mach_limit.items():
            if not math.isnan(r["mach_" + cls]):
                u["Mach " + cls] = r["mach_" + cls] / lim
        if aiv_margin_db is not None:
            r["aiv_margin_dB"] = float(aiv_margin_db(r["W_psv_kgh"]))
            u["AIV"] = 10.0 ** (r["aiv_margin_dB"] / 20.0)
        r["utilisation"] = u
        r["failing"] = [c for c, v in u.items() if v > 1.0]
        r["all_pass"] = not r["failing"]
    return {
        "pipe_class": pipe_class,
        "superimposed_bara": superimposed,
        "superimposed_basis": basis,
        "rows": rows,
        "trials": select_trials(rows),
    }


def select_trials(rows: list[dict]) -> dict:
    """Pick the trials the record needs: initial (highest rate), final accepted and first failed.

    The final accepted trial is the highest-rate trial below the lowest failing rate, so a criterion that passes
    again at a higher rate never extends the accepted range.

    Args:
        rows: evaluated trials with ``W_psv_kgh`` and ``all_pass``.

    Returns:
        Dict with ``initial``, ``final_accepted`` and ``first_failed`` (None when absent) and ``bracketed`` (True
        when the two last trials are closer than 1 % of the rate).
    """
    ordered = sorted(rows, key=lambda r: r["W_psv_kgh"])
    first_fail = next((r for r in ordered if not r["all_pass"]), None)
    passed = [
        r
        for r in ordered
        if r["all_pass"]
        and (first_fail is None or r["W_psv_kgh"] < first_fail["W_psv_kgh"])
    ]
    final = passed[-1] if passed else None
    bracketed = bool(
        final
        and first_fail
        and (first_fail["W_psv_kgh"] - final["W_psv_kgh"]) <= 0.01 * final["W_psv_kgh"]
    )
    return {
        "initial": ordered[-1],
        "final_accepted": final,
        "first_failed": first_fail,
        "bracketed": bracketed,
    }
