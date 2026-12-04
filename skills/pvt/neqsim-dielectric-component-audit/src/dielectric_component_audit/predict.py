"""Explicit regeneration from vetted ambient liquids and a local xTB executable."""

import re
import subprocess
from importlib.metadata import version

from .audit import TEMPERATURE_K, reference_index


def generate(structures, xtb):
    from craft_epsilon import predict
    from craft_epsilon.model import check_domain
    from rdkit import Chem

    if structures.get("temperature_K") != TEMPERATURE_K:
        raise ValueError("input structures and measurements must be for 298.15 K")
    binary = xtb.resolve(strict=True)
    process = subprocess.run(
        [str(binary), "--version"],
        check=True,
        capture_output=True,
        text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    match = re.search(
        r"xtb version (\S+)", process.stdout + process.stderr, re.IGNORECASE
    )
    if not match:
        raise ValueError("could not identify local xTB version")
    cache = {
        "temperature_K": TEMPERATURE_K,
        "craft_version": version("craft-epsilon"),
        "xtb_version": match.group(1),
        "rdkit_version": version("rdkit"),
        "liquids": [],
    }
    seen = set()
    for record in structures["liquids"]:
        if record.get("ambient_liquid") is not True:
            raise ValueError(
                f"confirm pure liquid at 298.15 K before prediction: {record['name']}"
            )
        molecule = Chem.MolFromSmiles(record["smiles"])
        if molecule is None or Chem.MolToInchiKey(molecule) != record["inchi_key"]:
            raise ValueError(f"SMILES/InChIKey mismatch for {record['name']}")
        smiles = Chem.MolToSmiles(molecule)
        check_domain(smiles)
        if record["inchi_key"] in seen:
            raise ValueError("combine names for one structure in aliases")
        seen.add(record["inchi_key"])
        result = predict(smiles, xtb_binary=str(binary))
        cache["liquids"].append(
            {
                **record,
                "smiles": smiles,
                "epsilon": result["epsilon"],
                "class": result["class"],
            }
        )
    reference_index(cache)
    return cache
