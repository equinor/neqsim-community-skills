"""UniSim Flare project files (.usf).

A ``.usf`` project is a zip archive. It holds the network model (``fnxyy.tmp``) and one
binary ``<scenario name>.scn`` file per saved scenario. The COM interface only exposes the
active scenario, so the other scenarios are loaded from these files (see ``runner``).
"""

from __future__ import annotations

import shutil
import zipfile
from pathlib import Path


def list_scenarios(usf_path: str | Path) -> list[str]:
    """Return the scenario names stored in a UniSim Flare project.

    Args:
        usf_path: path to the ``.usf`` file.

    Returns:
        Scenario names (file stems of the ``.scn`` entries), in archive order.

    Raises:
        ValueError: if the file is not a UniSim Flare zip archive.
    """
    path = Path(usf_path)
    if not zipfile.is_zipfile(path):
        raise ValueError(
            f"{path} is not a UniSim Flare project (expected a zip archive)"
        )
    with zipfile.ZipFile(path) as archive:
        return [Path(n).stem for n in archive.namelist() if n.lower().endswith(".scn")]


def extract_scenarios(usf_path: str | Path, work_dir: str | Path) -> dict[str, Path]:
    """Copy a project into a work folder and extract its scenario files.

    The original project is never modified: it is copied first and the copy is used for all
    later COM calls.

    Args:
        usf_path: path to the original ``.usf`` file.
        work_dir: folder for the copy and the extracted ``.scn`` files.

    Returns:
        Mapping with key ``"__project__"`` for the copied project and one key per scenario name
        pointing to its extracted ``.scn`` file.
    """
    src = Path(usf_path)
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    copy = work / src.name
    if copy.resolve() != src.resolve():
        shutil.copy2(src, copy)
    out: dict[str, Path] = {"__project__": copy}
    scen_dir = work / "scenarios"
    scen_dir.mkdir(exist_ok=True)
    with zipfile.ZipFile(copy) as archive:
        for name in archive.namelist():
            if name.lower().endswith(".scn"):
                target = scen_dir / Path(name).name
                with archive.open(name) as fin, open(target, "wb") as fout:
                    shutil.copyfileobj(fin, fout)
                out[Path(name).stem] = target
    return out
