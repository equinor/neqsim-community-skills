"""Requested-versus-loaded NeqSim JAR check in start_jvm (equinor/neqsim#5632)."""

import sys
from types import SimpleNamespace

import pytest
from pid_pdf_to_dexpi import pipeline


def _running_jvm(monkeypatch, loaded):
    monkeypatch.setitem(
        sys.modules,
        "jpype",
        SimpleNamespace(isJVMStarted=lambda: True, JClass=lambda name: object),
    )
    monkeypatch.setattr(pipeline, "loaded_neqsim_source", lambda jpype_module: loaded)


def test_running_jvm_on_other_jar_fails(tmp_path, monkeypatch):
    requested = tmp_path / "neqsim-3.30.0.jar"
    requested.write_bytes(b"")
    other = tmp_path / "neqsim-3.23.0.jar"
    other.write_bytes(b"")
    _running_jvm(monkeypatch, other)
    with pytest.raises(RuntimeError, match="neqsim-3.23.0.jar") as error:
        pipeline.start_jvm(requested)
    assert "neqsim-3.30.0.jar" in str(error.value)


def test_running_jvm_on_requested_jar_passes(tmp_path, monkeypatch):
    requested = tmp_path / "neqsim-3.30.0.jar"
    requested.write_bytes(b"")
    _running_jvm(monkeypatch, requested.resolve())
    assert pipeline.start_jvm(requested) is not None
