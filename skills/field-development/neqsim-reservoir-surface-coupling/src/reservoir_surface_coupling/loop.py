"""Iteration bookkeeping for the reservoir <-> surface coupling loop."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

from .contract import validate_profile, validate_surface_constraints

PROFILE_NAME = "reservoir_profile.json"
CONSTRAINTS_NAME = "surface_constraints.json"


class ProfileMissingError(FileNotFoundError):
    """Raised when a calculation asks for a coupled profile that has not been produced."""


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, doc: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=1), encoding="utf-8")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def cumulative(profile: dict[str, Any], days_per_year: float = 365.0) -> float:
    """Cumulative oil in MSm3 from annual-average rates (Sm3/d)."""
    return sum(q * days_per_year for q in profile["oil_rate_Sm3_d"]) / 1e6


def core_years(profile: dict[str, Any], fraction: float = 0.95) -> set[int]:
    """Years that carry the first ``fraction`` of the cumulative oil.

    The yearly rate test applies to these; the low-rate tail, where a well shuts in or re-opens on about 1 bar of THP,
    is judged by the cumulative test only (a fixed-point loop on shut-in timing does not settle on a rate tolerance).
    """
    pairs = sorted(zip(profile["years"], profile["oil_rate_Sm3_d"]))
    total, acc, core = sum(q for _, q in pairs), 0.0, set()
    for year, q in pairs:
        if acc < fraction * total:
            core.add(year)
        acc += q
    return core or {pairs[0][0]}


def relax_constraints(
    previous: dict[str, Any], new: dict[str, Any], weight: float = 0.5
) -> dict[str, Any]:
    """Under-relax THP and lift between iterations: ``x = w * new + (1 - w) * previous``.

    Use when successive iterations oscillate (rate-dependent back-pressure). Rate targets are taken from ``new``.
    """
    if not 0.0 < weight <= 1.0:
        raise ValueError("weight must be in (0, 1]")
    out = json.loads(json.dumps(new))
    if previous.get("years") != new.get("years"):
        return out
    for key in ("thp_bara", "alq_Sm3d"):
        for well, values in new[key].items():
            old = previous.get(key, {}).get(well)
            if old and len(old) == len(values):
                out[key][well] = [
                    weight * n + (1.0 - weight) * o for n, o in zip(values, old)
                ]
    out["relaxation_weight"] = weight
    return out


class CouplingLoop:
    """Fixed-point loop between a reservoir simulator and a surface network.

    Folder layout under ``root``: ``iter_<k>/reservoir_profile.json`` (reservoir answer of iteration k),
    ``iter_<k>/surface_constraints.json`` (surface answer to that profile, input to iteration k+1),
    ``coupling_ledger.json`` and ``converged/``. Iteration 0 is the reservoir run before coupling.
    """

    def __init__(
        self,
        root: str | Path,
        rate_tol_Sm3d: float = 50.0,
        cum_tol: float = 0.01,
        max_iter: int = 4,
        core_fraction: float = 0.95,
    ):
        self.root = Path(root)
        self.rate_tol = rate_tol_Sm3d
        self.cum_tol = cum_tol
        self.max_iter = max_iter
        self.core_fraction = core_fraction
        self.ledger_path = self.root / "coupling_ledger.json"

    def ledger(self) -> dict[str, Any]:
        if self.ledger_path.exists():
            return _read(self.ledger_path)
        return {"schema": "coupling_ledger.v1", "iterations": [], "converged": None}

    def _dir(self, k: int) -> Path:
        return self.root / f"iter_{k}"

    def add_profile(self, k: int, profile: dict[str, Any]) -> Path:
        """Store the reservoir profile of iteration k after validating it."""
        errors = validate_profile(profile)
        if errors:
            raise ValueError("invalid reservoir profile: " + "; ".join(errors))
        profile = dict(profile, iteration=k)
        path = self._dir(k) / PROFILE_NAME
        _write(path, profile)
        return path

    def add_constraints(self, k: int, constraints: dict[str, Any]) -> Path:
        """Store the surface answer to profile k (the input of iteration k+1) after validating it."""
        errors = validate_surface_constraints(constraints)
        if errors:
            raise ValueError("invalid surface constraints: " + "; ".join(errors))
        path = self._dir(k) / CONSTRAINTS_NAME
        _write(path, dict(constraints, iteration=k))
        return path

    def check(self, k: int) -> dict[str, Any]:
        """Compare profile k with k-1, record the result in the ledger and return the entry."""
        cur = _read(self._dir(k) / PROFILE_NAME)
        led = self.ledger()
        entry: dict[str, Any] = {
            "k": k,
            "cum_oil_MSm3": cumulative(cur),
            "run_id": cur.get("run_id"),
        }
        if k == 0:
            entry["status"] = "seed"
        else:
            prev = _read(self._dir(k - 1) / PROFILE_NAME)
            by_year = dict(zip(prev["years"], prev["oil_rate_Sm3_d"]))
            dq = max(
                abs(q - by_year.get(y, 0.0))
                for y, q in zip(cur["years"], cur["oil_rate_Sm3_d"])
            )
            core = core_years(cur, self.core_fraction)
            dq_core = max(
                abs(q - by_year.get(y, 0.0))
                for y, q in zip(cur["years"], cur["oil_rate_Sm3_d"])
                if y in core
            )
            c0 = cumulative(prev)
            dc = (entry["cum_oil_MSm3"] - c0) / c0 if c0 else 0.0
            sc = self._dir(k - 1) / CONSTRAINTS_NAME
            converged = dq_core < self.rate_tol and abs(dc) < self.cum_tol
            entry.update(
                {
                    "max_rate_change_Sm3d": dq,
                    "max_rate_change_core_Sm3d": dq_core,
                    "core_years": [min(core), max(core)],
                    "cum_change": dc,
                    "constraints_sha256": _sha(sc) if sc.exists() else None,
                    "status": (
                        "converged"
                        if converged
                        else ("max_iter" if k >= self.max_iter else "continue")
                    ),
                }
            )
            if converged:
                led["converged"] = k
        led["iterations"] = sorted(
            [i for i in led["iterations"] if i["k"] != k] + [entry],
            key=lambda i: i["k"],
        )
        _write(self.ledger_path, led)
        return entry

    def publish(self, k: int, allow_unconverged: bool = False) -> Path:
        """Copy profile k and the constraints it was run under to ``converged/``."""
        led = self.ledger()
        if led.get("converged") != k and not allow_unconverged:
            raise RuntimeError(
                f"iteration {k} has not converged; check() it first or pass allow_unconverged=True"
            )
        out = self.root / "converged"
        out.mkdir(parents=True, exist_ok=True)
        shutil.copy2(self._dir(k) / PROFILE_NAME, out / PROFILE_NAME)
        if k > 0 and (self._dir(k - 1) / CONSTRAINTS_NAME).exists():
            shutil.copy2(self._dir(k - 1) / CONSTRAINTS_NAME, out / CONSTRAINTS_NAME)
        led["published"] = {"iteration": k, "converged": led.get("converged") == k}
        _write(self.ledger_path, led)
        return out / PROFILE_NAME


def load_profile(
    root: str | Path, case: str = "base", iteration: int | None = None
) -> dict[str, Any]:
    """Load the coupled reservoir profile for downstream surface calculations, with provenance.

    Reads ``converged/reservoir_profile[_<case>].json`` (or ``iter_<iteration>/``). There is deliberately no fallback
    to a hand-made, memo or rescaled profile: a missing file raises :class:`ProfileMissingError`.
    """
    root = Path(root)
    folder = root / (f"iter_{iteration}" if iteration is not None else "converged")
    name = (
        PROFILE_NAME
        if case == "base"
        else PROFILE_NAME.replace(".json", f"_{case}.json")
    )
    path = folder / name
    if not path.exists():
        raise ProfileMissingError(
            f"{path} not found: run the reservoir<->surface coupling loop first"
        )
    doc = _read(path)
    errors = validate_profile(doc)
    if errors:
        raise ValueError(f"{path}: " + "; ".join(errors))
    doc["provenance"] = {
        "path": str(path),
        "sha256": _sha(path),
        "run_id": doc.get("run_id"),
        "case": case,
    }
    return doc
