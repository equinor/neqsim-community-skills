"""Compare the raw NeqSim component resources at the CRAFT-ε reference temperature."""

import csv
import json
import math
from collections import Counter
from pathlib import Path

TEMPERATURE_K = 298.15
PILOT = Path(__file__).with_name("pilot.json")
COEFFICIENTS = tuple(f"DIELECTRICPARAMETER{i}" for i in range(1, 6))
FIELDS = (
    "database",
    "id",
    "name",
    "cas",
    "identity",
    "inchi_key",
    "epsilon_database",
    "epsilon_measured",
    "epsilon_craft",
    "database_minus_measured",
    "database_minus_craft",
    "craft_minus_measured",
    "class",
    "measurement_source",
    "flags",
)


def coefficients(row):
    try:
        values = tuple(float(row[field]) for field in COEFFICIENTS)
    except (ValueError, TypeError):
        return None
    return values if all(map(math.isfinite, values)) else None


def epsilon(values):
    a, b, c, d, e = values
    t = TEMPERATURE_K
    return a + b / t + c * t + d * t**2 + e * t**3


def reference_index(cache):
    """Index reviewed names for keyless CSVs and verify unambiguous reference identities."""
    if cache["temperature_K"] != TEMPERATURE_K:
        raise ValueError("reference cache must be for 298.15 K")
    for field in ("craft_version", "xtb_version", "rdkit_version"):
        if not cache.get(field):
            raise ValueError(f"missing prediction provenance: {field}")
    by_name, by_key = {}, {}
    for item in cache["liquids"]:
        key = item["inchi_key"]
        if item.get("ambient_liquid") is not True:
            raise ValueError(f"reference requires a reviewed ambient liquid: {key}")
        if not key or key in by_key or not item["cas"] or not item["smiles"]:
            raise ValueError(f"missing or duplicate reference identity: {key}")
        if not math.isfinite(item["epsilon"]) or item["epsilon"] < 1:
            raise ValueError(f"invalid CRAFT prediction for {key}")
        if item.get("measured") is not None and (
            not math.isfinite(item["measured"])
            or item["measured"] < 1
            or not item.get("source")
        ):
            raise ValueError(f"invalid or unsourced measurement for {key}")
        by_key[key] = item
        for name in (item["name"], *item.get("aliases", [])):
            if not name or name in by_name:
                raise ValueError(f"missing or duplicate reference name: {name}")
            by_name[name] = item
    return by_name, by_key


def match_reference(row, by_name, by_key):
    name_match = by_name.get(row["NAME"])
    key = (row.get("InChIKey") or "").strip()
    item = by_key.get(key) if key else name_match
    if name_match is not None and item is not name_match:
        return None, "identity_conflict"
    if item is not None and item["cas"] != row["CASnumber"]:
        return None, "identity_conflict"
    if item is None:
        return None, "no_reviewed_structure"
    return item, "key_and_cas" if key else "reviewed_name_and_cas"


def charge_status(row):
    """Classify excluded or malformed rows without treating unknown charge as zero."""
    if row["COMPTYPE"] == "ion":
        return "ionic_row"
    try:
        charge = float(row["IONICCHARGE"])
    except (ValueError, TypeError):
        return "invalid_charge"
    if not math.isfinite(charge):
        return "invalid_charge"
    return "ionic_row" if charge else "neutral"


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"ID", "NAME", "CASnumber", "COMPTYPE", "IONICCHARGE", *COEFFICIENTS}
        missing = required.difference(reader.fieldnames or ())
        if missing:
            raise ValueError(f"{path.name} missing columns: {sorted(missing)}")
        yield from reader


def audit(data_dir, cache, writer):
    """Stream both raw databases to a CSV writer; return per-file row and finding counts."""
    by_name, by_key = reference_index(cache)
    standard = {
        row["NAME"]: (row["CASnumber"], coefficients(row))
        for row in read_rows(data_dir / "COMP.csv")
        if charge_status(row) == "neutral"
    }
    summary = {}
    writer.writeheader()
    for filename in ("COMP.csv", "COMP_EXT.csv"):
        path = data_dir / filename
        canonical_curves = {
            row["NAME"]: coefficients(row)
            for row in read_rows(path)
            if row["NAME"] in by_name
            and row["NAME"] == by_name[row["NAME"]]["name"]
            and charge_status(row) == "neutral"
            and match_reference(row, by_name, by_key)[0] is not None
        }
        counts = Counter()
        summary[filename] = counts
        for row in read_rows(path):
            name, cas = row["NAME"], row["CASnumber"]
            counts["rows"] += 1
            values = coefficients(row)
            flags = []
            db = measured = estimate = None
            item = None
            identity = charge_status(row)
            if identity == "invalid_charge":
                flags.append(identity)
            if identity == "neutral":
                if (
                    filename == "COMP_EXT.csv"
                    and name in standard
                    and standard[name] != (cas, values)
                ):
                    flags.append("differs_from_standard")
                item, identity = match_reference(row, by_name, by_key)
                if identity == "identity_conflict":
                    flags.append(identity)
                if values is None:
                    flags.append("invalid_coefficients")
                else:
                    db = epsilon(values)
                    if not math.isfinite(db):
                        flags.append("nonfinite_epsilon")
                        db = None
                    elif db < 1 or db > 1000:
                        flags.append("review_magnitude")
                    if cas != "7732-18-5" and standard.get("water") == (
                        "7732-18-5",
                        values,
                    ):
                        flags.append("shares_water_curve")
                if item:
                    measured, estimate = item.get("measured"), item["epsilon"]
                    counts["structure_matches"] += 1
                    canonical_name = item["name"]
                    if (
                        canonical_name in canonical_curves
                        and canonical_curves[canonical_name] != values
                    ):
                        flags.append("alias_curve_differs")
                    if db is not None and abs(db - estimate) > max(2.4, 0.2 * estimate):
                        flags.append("review_against_craft")
                    if (
                        measured is not None
                        and db is not None
                        and abs(db / measured - 1) > 0.2
                    ):
                        flags.append("measurement_deviation_over_20pct")
            if flags:
                counts["flagged_rows"] += 1
                counts.update(flags)
            writer.writerow(
                {
                    "database": filename,
                    "id": row["ID"],
                    "name": name,
                    "cas": cas,
                    "identity": identity,
                    "inchi_key": item["inchi_key"] if item else row.get("InChIKey"),
                    "epsilon_database": db,
                    "epsilon_measured": measured,
                    "epsilon_craft": estimate,
                    "database_minus_measured": (
                        db - measured
                        if db is not None and measured is not None
                        else None
                    ),
                    "database_minus_craft": (
                        db - estimate
                        if estimate is not None and db is not None
                        else None
                    ),
                    "craft_minus_measured": (
                        estimate - measured if measured is not None else None
                    ),
                    "class": item["class"] if item else None,
                    "measurement_source": item.get("source") if item else None,
                    "flags": "|".join(flags),
                }
            )
    return summary


def read_cache(path=PILOT):
    return json.loads(path.read_text(encoding="utf-8"))
