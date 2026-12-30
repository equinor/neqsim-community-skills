"""Optional catalog checking must remain advisory and must not start NeqSim."""

from pathlib import PurePosixPath
from types import SimpleNamespace
from zipfile import ZipFile

import pytest
from fluid_quality_check import FluidQualityChecker
from fluid_quality_check import checker as module


@pytest.fixture(autouse=True)
def clear_catalog_cache():
    catalog = getattr(module, "_installed_component_catalog", None)
    if catalog is not None:
        catalog.cache_clear()
    yield
    if catalog is not None:
        catalog.cache_clear()


def install_catalog(monkeypatch, tmp_path, catalogs):
    paths = []
    for index, content in enumerate(catalogs):
        path = PurePosixPath(f"neqsim/lib/neqsim-{index}.jar")
        archive = tmp_path / path
        archive.parent.mkdir(parents=True, exist_ok=True)
        with ZipFile(archive, "w") as jar:
            if content is not None:
                jar.writestr("data/COMP.csv", content)
        paths.append(path)
    monkeypatch.setattr(module, "find_spec", lambda name: object())
    monkeypatch.setattr(
        module,
        "distribution",
        lambda name: SimpleNamespace(
            version="test-version",
            files=paths,
            locate_file=lambda path: tmp_path / path,
        ),
        raising=False,
    )


def test_installed_catalog_warns_about_typo_and_preserves_custom_components(
    monkeypatch, tmp_path
):
    install_catalog(
        monkeypatch,
        tmp_path,
        ["ID,NAME\n1,methane\n2,ethane\n3,CO2\n4,i-pentane\n"],
    )
    checker = FluidQualityChecker()
    result = checker.check(
        {"methane": 0.5, "propan": 0.1, "C7+": 0.2, "carbon dioxide": 0.2}
    )
    assert result.is_usable
    assert result.total_fraction == 1.0
    assert any("propan, C7+" in warning for warning in result.warnings)
    assert result.component_catalog_basis == "NeqSim test-version packaged COMP.csv"
    assert result.unknown_components == ("propan", "C7+")
    recognized = checker.check({"methane": 0.8, "i_pentane": 0.2})
    assert recognized.is_usable and recognized.unknown_components == ()
    assert recognized.warnings == ()


@pytest.mark.parametrize(
    "catalogs",
    [[None], ["ID,missing\n1,methane\n"], ["NAME\nmethane\n", "NAME\nethane\n"]],
)
def test_unavailable_or_conflicting_catalog_does_not_claim_verification(
    monkeypatch, tmp_path, catalogs
):
    install_catalog(monkeypatch, tmp_path, catalogs)
    result = FluidQualityChecker().check({"methane": 1.0})
    assert result.is_usable
    assert result.component_catalog_basis is None
    assert result.unknown_components == ()
    assert any("could not be checked" in warning for warning in result.warnings)


def test_no_neqsim_installation_leaves_existing_behavior(monkeypatch):
    monkeypatch.setattr(module, "find_spec", lambda name: None)
    result = FluidQualityChecker().check({"methane": 0.8, "propan": 0.2})
    assert result.is_usable
    assert result.warnings == ()
    assert result.component_catalog_basis is None
    assert result.unknown_components == ()


def test_missing_distribution_metadata_is_advisory(monkeypatch):
    monkeypatch.setattr(module, "find_spec", lambda name: object())

    def missing(name):
        raise module.PackageNotFoundError(name)

    monkeypatch.setattr(module, "distribution", missing, raising=False)
    result = FluidQualityChecker().check({"methane": 1.0})
    assert result.is_usable
    assert result.component_catalog_basis is None
    assert result.unknown_components == ()
    assert any("could not be checked" in warning for warning in result.warnings)
