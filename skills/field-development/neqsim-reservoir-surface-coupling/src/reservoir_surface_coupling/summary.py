"""Import annual metric OPM summary exports and replay a surface solver."""

import csv
import hashlib
import io
import math
from pathlib import Path

from .contract import PROFILE_SCHEMA, validate_profile

_COLUMNS = ("year", "FOPR_Sm3_d", "FWPR_Sm3_d", "FGPR_Sm3_d", "FPR_bara")


def read_summary(path: Path, run_id: str) -> dict:
    """Read one annual field observation per row, retaining the source digest."""
    raw = path.read_bytes()
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if tuple(reader.fieldnames or ()) != _COLUMNS:
        raise ValueError(f"Expected metric columns in order: {_COLUMNS}")
    profile = {
        "schema": PROFILE_SCHEMA,
        "run_id": run_id,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "years": [],
        "oil_rate_Sm3_d": [],
        "water_rate_Sm3_d": [],
        "gas_rate_Sm3_d": [],
        "avg_pressure_bara": [],
        "water_cut": [],
    }
    for row in reader:
        try:
            if None in row:
                raise ValueError("extra columns")
            year = int(row["year"])
            oil, water, gas, pressure = (float(row[k]) for k in _COLUMNS[1:])
            if not all(
                math.isfinite(v) and v >= 0 for v in (oil, water, gas, pressure)
            ):
                raise ValueError("invalid rate or pressure")
            if pressure == 0:
                raise ValueError("expected absolute pressure above zero")
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid summary line {reader.line_num}: {exc}") from exc
        profile["years"].append(year)
        profile["oil_rate_Sm3_d"].append(oil)
        profile["water_rate_Sm3_d"].append(water)
        profile["gas_rate_Sm3_d"].append(gas)
        profile["avg_pressure_bara"].append(pressure)
        profile["water_cut"].append(water / (oil + water) if oil + water else None)
    issues = validate_profile(profile)
    if issues:
        raise ValueError(", ".join(issues))
    return profile


def replay_summary(path: Path, run_id: str, solve_year) -> dict:
    """Call an explicitly supplied surface adapter, retaining failed years."""
    profile = read_summary(path, run_id)
    results = []
    for index, year in enumerate(profile["years"]):
        case = {k: v[index] for k, v in profile.items() if isinstance(v, list)}
        case["year"] = case.pop("years")
        try:
            result = solve_year(dict(case))
            if not isinstance(result, dict) or result.get("converged") is not True:
                raise ValueError(f"Unconverged surface result for {year}")
            for key in (
                "arrival_bara",
                "arrival_C",
                "hydrate_margin_C",
                "wax_margin_C",
            ):
                value = result.get(key)
                if type(value) not in (float, int) or not math.isfinite(value):
                    raise ValueError(f"Invalid or missing {key}")
            if result["arrival_bara"] <= 0:
                raise ValueError("Nonpositive arrival pressure")
        except (ValueError, RuntimeError, ArithmeticError) as exc:
            results.append({"input": case, "status": "failed", "reason": str(exc)})
        else:
            results.append({"input": case, "status": "solved", "output": result})
    return {"profile": profile, "replay": results}


def forecast_request(path: Path, run_id: str, model: dict) -> dict:
    """Map an annual field summary to equal oil wells sharing a single tieback."""
    if model.get("action", "productionForecast") != "productionForecast":
        raise ValueError("Expected a productionForecast model")
    if model.get("wellType", "oil") != "oil":
        raise ValueError("Only oil wells are supported")
    profile = read_summary(path, run_id)
    rows = []
    for index, year in enumerate(profile["years"]):
        oil = profile["oil_rate_Sm3_d"][index]
        gas = profile["gas_rate_Sm3_d"][index]
        water = profile["water_rate_Sm3_d"][index]
        if not oil and (water or gas):
            raise ValueError(f"Cannot express non-oil production in {year} as GOR")
        gor = gas / oil if oil else 0.0
        cut = profile["water_cut"][index] or 0.0
        if not math.isfinite(gor) or cut >= 1 or not math.isfinite(oil + water):
            raise ValueError(f"Unrepresentable phase ratios in {year}")
        rows.append(
            {
                "year": year,
                "reservoir_bara": profile["avg_pressure_bara"][index],
                "oil_Sm3d": oil,
                "waterCut": cut,
                "GOR": gor,
            }
        )
    return {
        "source": {"run_id": run_id, "sha256": profile["sha256"]},
        "request": {**model, "action": "productionForecast", "years": rows},
    }
