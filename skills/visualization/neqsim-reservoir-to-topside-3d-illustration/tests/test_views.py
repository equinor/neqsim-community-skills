import copy
import json

import matplotlib
import pytest

matplotlib.use("Agg")

from reservoir_to_topside_3d import (
    VIEWS,
    build_scene,
    illustrate_view,
    illustration_set,
    read_results,
)
from reservoir_to_topside_3d.__main__ import main
from subsea_3d_illustration import RenderSettings

SMALL = RenderSettings(width=640, height=400, supersample=1)


def _tilted(spec):
    spec["reservoir"].update(
        structure="tilted",
        dip_deg=5.0,
        dip_azimuth_deg=60.0,
        contacts={"goc_m": 3640.0, "owc_m": 3800.0},
    )


def _layer_cake_with_vertical_well(spec):
    spec["reservoir"].update(
        structure="layer_cake",
        center=[0.0, 0.0],
        top_depth_m=2100.0,
        contacts={"gwc_m": 2215.0},
    )
    spec["well"].update(
        survey=[[0, 0, 0], [1900, 0, 0]],
        casing_shoes=[],
        packer_md_m=1700.0,
        perforations=[[1780.0, 1850.0]],
    )
    spec["host"].update(x=-900.0, y=-3000.0)
    spec["flowline"] = {}


def _host_straight_behind(spec):
    spec["host"].update(x=0.0, y=8000.0)
    spec["flowline"] = {}


@pytest.mark.parametrize(
    "change", [_tilted, _layer_cake_with_vertical_well, _host_straight_behind]
)
@pytest.mark.parametrize("view", ["system", "reservoir"])
def test_other_systems_pass_the_quality_check(spec, change, view):
    change(spec)
    picture = illustrate_view(build_scene(spec), view, settings=SMALL)
    matplotlib.pyplot.close(picture.figure)
    assert picture.report.status == "PASS", picture.report.messages
    assert "No calculated results are shown" in picture.caption


def test_check_finds_a_hidden_point(spec):
    system = build_scene(spec)
    label = next(label for label in system.scene.labels if label.owner == "Reservoir")
    label.anchor = label.anchor + (0.0, 0.1 * system.span, 0.0)
    picture = illustrate_view(system, "reservoir", settings=SMALL)
    matplotlib.pyplot.close(picture.figure)
    assert picture.report.status == "FAIL"
    assert any("Reservoir is hidden" in text for text in picture.report.messages)


def test_set_writes_every_file_and_a_traceable_manifest(spec, document, tmp_path):
    results = read_results(document)
    before = copy.deepcopy(spec)
    manifest = illustration_set(spec, results, tmp_path, settings=SMALL)
    assert spec == before
    assert manifest["status"] == "PASS", manifest["figures"]
    assert [figure["view"] for figure in manifest["figures"]] == list(VIEWS)
    for figure in manifest["figures"]:
        assert (tmp_path / figure["file"]).stat().st_size > 5000
        assert "Not to scale" in figure["caption"]
        assert "synthetic inputs" in figure["caption"]
    saved = json.loads((tmp_path / "illustrations.json").read_text(encoding="utf-8"))
    assert saved["results"]["sha256"] == results.digest
    assert saved["results"]["labels"]["wellhead"] == results.label("wellhead")
    page = (tmp_path / "reservoir_to_topside.html").read_text(encoding="utf-8")
    assert "Flowline and riser" in page and "Gas in the reservoir" in page
    assert (tmp_path / "reservoir_to_topside.glb").read_bytes()[:4] == b"glTF"


def test_command_line_refuses_a_failed_case(spec, document, tmp_path, capsys):
    document["converged"] = False
    system, results = tmp_path / "system.json", tmp_path / "results.json"
    system.write_text(json.dumps(spec), encoding="utf-8")
    results.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(SystemExit) as stop:
        main([str(system), str(results), str(tmp_path / "out")])
    assert stop.value.code == 2
    assert "did not converge" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()
