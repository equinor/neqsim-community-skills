"""Minimal synthetic coupling run: a toy reservoir whose plateau ends earlier when THP rises, and a toy network
whose THP rises with rate. Shows the loop converging in a few iterations. Run:
    python examples/toy_coupling.py <output folder>
"""

import sys
import tempfile

from reservoir_surface_coupling import CouplingLoop, load_profile

YEARS = list(range(2030, 2040))


def reservoir(thp):
    """Toy reservoir: plateau 2000 Sm3/d per year until pressure support cannot overcome the THP."""
    rates, p = [], 200.0
    for i, _ in enumerate(YEARS):
        q = 2000.0 if p - 2.5 * thp > 80.0 else max(0.0, (p - 2.5 * thp) * 20.0)
        rates.append(q)
        p -= q * 365 / 1e6 * 25.0 - 3.0
    return {
        "years": YEARS,
        "oil_rate_Sm3_d": rates,
        "water_cut": [0.1] * len(YEARS),
        "avg_pressure_bara": [200.0] * len(YEARS),
        "run_id": f"toy-thp{thp[0]:.1f}" if isinstance(thp, list) else "toy",
    }


def network(profile):
    """Toy network: THP = 20 bara + 0.005 bar per Sm3/d."""
    thp = [20.0 + 0.005 * q for q in profile["oil_rate_Sm3_d"]]
    return {
        "years": YEARS,
        "vfp_file": "vfp.inc",
        "thp_bara": {"P1": thp},
        "alq_Sm3d": {"P1": [0.0] * len(YEARS)},
        "orat_target_Sm3d": {"P1": [2000.0] * len(YEARS)},
    }


if __name__ == "__main__":
    root = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp()
    loop = CouplingLoop(root)
    prof = reservoir(30.0)
    loop.add_profile(0, prof)
    loop.check(0)
    for k in range(4):
        sc = network(prof)
        loop.add_constraints(k, sc)
        thp_mean = sum(sc["thp_bara"]["P1"]) / len(YEARS)
        prof = reservoir(thp_mean)
        loop.add_profile(k + 1, prof)
        entry = loop.check(k + 1)
        print(entry)
        if entry["status"] == "converged":
            loop.publish(k + 1)
            break
    print(load_profile(root)["provenance"])
