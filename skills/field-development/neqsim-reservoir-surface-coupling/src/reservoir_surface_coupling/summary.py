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
    controls = {}
    for entry in model.get("years", []):
        selected = {
            k: entry[k] for k in ("liftHead_bar", "hydrate_C", "wax_C") if k in entry
        }
        if not selected:
            continue
        year = entry.get("year")
        if year not in profile["years"] or year in controls:
            raise ValueError(f"Unmatched or duplicate annual controls for {year}")
        for key, value in selected.items():
            if type(value) not in (float, int) or not math.isfinite(value):
                raise ValueError(f"Invalid {key} in {year}")
            if (key == "liftHead_bar" and value < 0) or value <= -273.15:
                raise ValueError(f"Out of range {key} in {year}")
        controls[year] = selected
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
                **controls.get(year, {}),
            }
        )
    return {
        "source": {"run_id": run_id, "sha256": profile["sha256"]},
        "request": {**model, "action": "productionForecast", "years": rows},
    }


def replay_forecast(path: Path, run_id: str, model: dict, run_reservoir) -> dict:
    """Run one annual CSV through a JSON-in/JSON-out NeqSim ReservoirRunner."""
    import json

    handoff = forecast_request(path, run_id, model)
    request = handoff["request"]
    response = json.loads(str(run_reservoir(json.dumps(request, allow_nan=False))))
    if response.get("status") not in ("success", "partial"):
        raise ValueError(f"Reservoir calculation failed: {response}")
    rows = response.get("years")
    if not isinstance(rows, list) or len(rows) != len(request["years"]):
        raise ValueError("Missing forecast rows")
    for case, row in zip(request["years"], rows, strict=True):
        if any(row.get(k) != v for k, v in case.items()):
            raise ValueError(f"Forecast input mismatch in {case['year']}")
        status = row.get("status")
        if status in ("shut_in", "unresolved") and any(
            key in row for key in ("arrival_bara", "arrival_C", "pressureMargin_bar")
        ):
            raise ValueError("Stale delivery results")
        if not case["oil_Sm3d"]:
            if status != "shut_in":
                raise ValueError("Expected shut-in for zero production")
        elif status in ("feasible", "infeasible"):
            if status == "infeasible" and not row.get("limitingElement"):
                raise ValueError("Missing limiting element")
            if status == "feasible" or "arrival_bara" in row:
                _check_delivery(case, row)
        elif status != "unresolved" or response["status"] != "partial":
            raise ValueError(f"Unexpected hydraulic status in {case['year']}")
    return {**handoff, "response": response}


def _check_delivery(case: dict, row: dict) -> None:
    """Reject incomplete delivery results and inconsistent pressure margins."""
    keys = ["arrival_bara", "arrival_C", "pressureMargin_bar"]
    for key in ("hydrate", "wax"):
        if f"{key}_C" in case:
            keys.append(f"arrival{key.title()}Margin_C")
    for key in keys:
        value = row.get(key)
        if type(value) not in (float, int) or not math.isfinite(value):
            raise ValueError(f"Missing or invalid {key}")
    if row["arrival_bara"] <= 0 or row["arrival_C"] <= -273.15:
        raise ValueError("Invalid arrival conditions")
    if (row["pressureMargin_bar"] >= 0) != (row["status"] == "feasible"):
        raise ValueError("Inconsistent pressure margin")
