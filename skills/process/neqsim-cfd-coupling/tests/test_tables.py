"""Test routing independently of the optional NeqSim JVM and OpenFOAM installation."""

from pathlib import Path
from types import SimpleNamespace

import pytest
from cfd_coupling import export_property_tables, tables

AXES = {"pressure_pa": (2.8e6, 3.2e6, 17), "temperature_k": (300, 320, 33)}
ERRORS = {"rho": 0.001, "hs": 0.2, "Cp": 0, "Cv": 0, "mu": 0, "kappa": 0}


@pytest.fixture
def fake_java(monkeypatch):
    """Model the Java writer contract without claiming any thermodynamic calculation."""
    fluid = object()

    def write(obj, folder, name=""):
        assert obj is fluid
        folder.mkdir(parents=True, exist_ok=True)
        file = folder / ("physicalProperties." + name if name else "physicalProperties")
        with file.open("x") as stream:
            stream.write("test fixture")
        return ERRORS

    def export(*args):
        assert args == (*AXES["pressure_pa"], *AXES["temperature_k"])
        return SimpleNamespace(
            writeSingle=write,
            writePhase=write,
            writeFrozenPhases=lambda obj, folder: {
                name: write(obj, folder, name) for name in ("gas", "oil", "aqueous")
            },
        )

    monkeypatch.setattr(
        tables, "_java_types", lambda: (export, SimpleNamespace(of=Path))
    )
    return fluid


@pytest.mark.parametrize(
    ("options", "suffixes"),
    [
        ({}, [""]),
        ({"phase": "fuelGas"}, [".fuelGas"]),
        ({"frozen_split": True}, [".gas", ".oil", ".aqueous"]),
    ],
)
def test_routes_and_preserves_files(fake_java, tmp_path, options, suffixes):
    result = export_property_tables(fake_java, tmp_path, **AXES, **options)
    assert result == {"physicalProperties" + suffix: ERRORS for suffix in suffixes}
    with pytest.raises(FileExistsError):
        export_property_tables(fake_java, tmp_path, **AXES, **options)


def test_invalid_request(tmp_path):
    with pytest.raises(ValueError):
        export_property_tables(
            object(), tmp_path, phase="gas", frozen_split=True, **AXES
        )


@pytest.mark.parametrize(
    "report", [{}, dict(ERRORS, mu=-1), dict(ERRORS, hs=float("nan"))]
)
def test_invalid_summary(report):
    with pytest.raises(ValueError):
        tables._errors(report)
