import pytest
from reservoir_to_topside_3d import ResultsError, read_results


def test_labels_are_the_values_in_the_file(document):
    results = read_results(document)
    for name, node in document["nodes"].items():
        expected = f"{node['pressure_bara']:.0f} bara, {node['temperature_C']:.0f} °C"
        assert results.label(name) == expected


def test_fingerprint_changes_with_any_value(document):
    before = read_results(document).digest
    document["nodes"]["reservoir"]["temperature_C"] += 0.001
    assert read_results(document).digest != before


def _not_converged(data):
    data["converged"] = False


def _no_balance(data):
    del data["balances"]


def _open_balance(data):
    data["balances"]["worst_component_relative_error"] = -0.01


def _missing_node(data):
    del data["nodes"]["wellhead"]


def _profile_from_another_run(data):
    data["profiles"]["well"]["points"][0]["pressure_bara"] += 5.0


def _profile_from_the_bottom_up(data):
    data["profiles"]["well"]["points"].reverse()


def _riser_outside(data):
    data["profiles"]["flowline"]["riser_start_m"] = 1.0e6


def _text_value(data):
    data["nodes"]["wellhead"]["pressure_bara"] = "224"


@pytest.mark.parametrize(
    ("spoil", "message"),
    [
        (_not_converged, "did not converge"),
        (_no_balance, "mass_relative_error is missing"),
        (_open_balance, "above the limit"),
        (_missing_node, "nodes.wellhead is missing"),
        (_profile_from_another_run, "differ by 5.0 in pressure_bara"),
        (_profile_from_the_bottom_up, "sorted by increasing md_m"),
        (_riser_outside, "riser_start_m must lie inside"),
        (_text_value, "not a number"),
    ],
)
def test_results_that_must_not_be_shown_are_refused(document, spoil, message):
    spoil(document)
    with pytest.raises(ResultsError, match=message):
        read_results(document)
