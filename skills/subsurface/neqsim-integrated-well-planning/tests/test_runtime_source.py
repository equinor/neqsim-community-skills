"""Requested-versus-loaded NeqSim JAR checks in the runtime (equinor/neqsim#5632)."""

import sys
import zipfile
from types import SimpleNamespace

from integrated_well_planning import runtime


def _jar(path):
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(runtime._PROBE_ENTRY, b"")
    return path


def _running_jvm(monkeypatch, loaded):
    def jclass(name):
        raise TypeError(name)

    monkeypatch.setitem(
        sys.modules, "jpype", SimpleNamespace(isJVMStarted=lambda: True, JClass=jclass)
    )
    monkeypatch.setattr(runtime, "loaded_neqsim_source", lambda jpype_module: loaded)
    runtime.reset_runtime_cache()


def test_running_jvm_on_other_jar_is_reported_unavailable(tmp_path, monkeypatch):
    requested = _jar(tmp_path / "neqsim-3.30.0.jar")
    other = _jar(tmp_path / "neqsim-3.23.0.jar")
    monkeypatch.delenv("IWP_NEQSIM_CLASSPATH", raising=False)
    monkeypatch.setenv("NEQSIM_JAR", str(requested))
    monkeypatch.setattr(runtime, "_candidate_roots", list)
    _running_jvm(monkeypatch, other)
    status = runtime.ensure_runtime()
    assert not status.jvm_started
    assert "neqsim-3.30.0.jar" in status.reason and "neqsim-3.23.0.jar" in status.reason
    assert status.loaded_source == str(other)
    runtime.reset_runtime_cache()


def test_running_jvm_on_requested_jar_records_loaded_source(tmp_path, monkeypatch):
    requested = _jar(tmp_path / "neqsim-3.30.0.jar")
    monkeypatch.delenv("IWP_NEQSIM_CLASSPATH", raising=False)
    monkeypatch.setenv("NEQSIM_JAR", str(requested))
    monkeypatch.setattr(runtime, "_candidate_roots", list)
    _running_jvm(monkeypatch, requested.resolve())
    status = runtime.ensure_runtime()
    assert status.jvm_started
    assert status.loaded_source == str(requested.resolve())
    runtime.reset_runtime_cache()
