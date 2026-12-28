import pytest
from production_network_routing import ProductionNetworkModel


def _wells(**overrides):
    base = [
        {
            "name": "WELL-A",
            "manifold": "MANIFOLD-1",
            "reservoir_pressure_bara": 300.0,
            "flowing_bottomhole_pressure_bara": 250.0,
            "productivity_index_sm3_per_day_bar": 1.0e5,
            "tubing_head_pressure_bara": 140.0,
        },
        {
            "name": "WELL-B",
            "manifold": "MANIFOLD-1",
            "reservoir_pressure_bara": 295.0,
            "flowing_bottomhole_pressure_bara": 240.0,
            "productivity_index_sm3_per_day_bar": 0.9e5,
            "tubing_head_pressure_bara": 135.0,
        },
    ]
    if overrides:
        for well in base:
            well.update(overrides)
    return base


def _manifolds(**overrides):
    manifold = {
        "name": "MANIFOLD-1",
        "flowline_length_km": 8.0,
        "pressure_gradient_bar_per_km": 1.5,
        "reference_rate_sm3_per_day": 9.95e6,
        "riser_dp_bar": 20.0,
    }
    manifold.update(overrides)
    return [manifold]


def test_well_rate_from_productivity_index() -> None:
    result = ProductionNetworkModel().evaluate(
        wells=_wells(),
        manifolds=_manifolds(),
        required_arrival_pressure_bara=90.0,
    )
    well_a = next(w for w in result.wells if w.name == "WELL-A")
    # PI 1e5 * drawdown (300 - 250) = 5e6 Sm3/day.
    assert well_a.rate_sm3_per_day == pytest.approx(5.0e6)
    assert well_a.flow_warning == "ok"


def test_arrival_pressure_rollup() -> None:
    result = ProductionNetworkModel().evaluate(
        wells=_wells(),
        manifolds=_manifolds(),
        required_arrival_pressure_bara=90.0,
    )
    manifold = result.manifolds[0]
    # manifold pressure = min THP = 135; flowline dp = 1.5*8 = 12; riser = 20.
    assert manifold.manifold_pressure_bara == pytest.approx(135.0)
    assert manifold.flowline_dp_bar == pytest.approx(12.0)
    assert manifold.arrival_pressure_bara == pytest.approx(103.0)
    assert manifold.arrival_warning == "ok"
    assert result.min_arrival_pressure_bara == pytest.approx(103.0)


def test_total_rate_aggregates_wells() -> None:
    result = ProductionNetworkModel().evaluate(
        wells=_wells(),
        manifolds=_manifolds(),
        required_arrival_pressure_bara=90.0,
    )
    # 5e6 (A) + 0.9e5*55 = 4.95e6 (B).
    assert result.total_rate_sm3_per_day == pytest.approx(5.0e6 + 4.95e6)


def test_negative_arrival_margin_is_high() -> None:
    result = ProductionNetworkModel().evaluate(
        wells=_wells(),
        manifolds=_manifolds(riser_dp_bar=60.0),
        required_arrival_pressure_bara=90.0,
    )
    # arrival = 135 - 12 - 60 = 63 < 90 -> high.
    assert result.manifolds[0].arrival_warning == "high"
    assert result.overall_warning == "high"


def test_no_drawdown_well_flags_high() -> None:
    wells = _wells()
    wells[0]["flowing_bottomhole_pressure_bara"] = 300.0  # equals reservoir P
    result = ProductionNetworkModel().evaluate(
        wells=wells,
        manifolds=_manifolds(),
        required_arrival_pressure_bara=90.0,
    )
    well_a = next(w for w in result.wells if w.name == "WELL-A")
    assert well_a.rate_sm3_per_day == 0.0
    assert well_a.flow_warning == "high"
    assert result.overall_warning == "high"


def test_unknown_manifold_raises() -> None:
    wells = _wells()
    wells[0]["manifold"] = "MISSING"
    with pytest.raises(ValueError):
        ProductionNetworkModel().evaluate(
            wells=wells,
            manifolds=_manifolds(),
            required_arrival_pressure_bara=90.0,
        )


def test_empty_manifold_flags_high() -> None:
    wells = [w for w in _wells() if w["name"] == "WELL-A"]
    manifolds = _manifolds() + [
        {
            "name": "MANIFOLD-2",
            "flowline_length_km": 5.0,
            "pressure_gradient_bar_per_km": 1.0,
            "reference_rate_sm3_per_day": 9.95e6,
        }
    ]
    result = ProductionNetworkModel().evaluate(
        wells=wells,
        manifolds=manifolds,
        required_arrival_pressure_bara=90.0,
    )
    empty = next(m for m in result.manifolds if m.name == "MANIFOLD-2")
    assert empty.well_count == 0
    assert empty.arrival_warning == "high"


def test_duplicate_well_name_raises() -> None:
    wells = _wells()
    wells[1]["name"] = "WELL-A"
    with pytest.raises(ValueError):
        ProductionNetworkModel().evaluate(
            wells=wells,
            manifolds=_manifolds(),
            required_arrival_pressure_bara=90.0,
        )


def _regulated_wells():
    return [
        {
            "name": "WELL-A",
            "manifold": "MANIFOLD-1",
            "reservoir_pressure_bara": 300.0,
            "productivity_index_sm3_per_day_bar": 1.0e5,
        },
        {
            "name": "WELL-B",
            "manifold": "MANIFOLD-1",
            "reservoir_pressure_bara": 295.0,
            "productivity_index_sm3_per_day_bar": 0.9e5,
        },
    ]


def test_regulate_flow_solves_rates_from_inlet_pressure() -> None:
    result = ProductionNetworkModel().regulate_flow_from_inlet_pressure(
        wells=_regulated_wells(),
        target_inlet_pressure_bara=140.0,
    )
    # default segment dp total = 60 + 10 + 5 + 8 = 83 -> fbhp = 223.
    assert result.segment_dp_bar == pytest.approx(83.0)
    well_a = next(w for w in result.wells if w.name == "WELL-A")
    assert well_a.flowing_bottomhole_pressure_bara == pytest.approx(223.0)
    # PI 1e5 * (300 - 223) = 7.7e6 Sm3/day.
    assert well_a.rate_sm3_per_day == pytest.approx(7.7e6)
    assert well_a.flow_warning == "ok"
    assert result.flowing_well_count == 2
    assert result.total_rate_sm3_per_day == pytest.approx(7.7e6 + 0.9e5 * (295 - 223))


def test_regulate_flow_flags_wells_that_cannot_flow() -> None:
    wells = _regulated_wells()
    wells[0]["reservoir_pressure_bara"] = 200.0  # below fbhp 223 -> no flow
    result = ProductionNetworkModel().regulate_flow_from_inlet_pressure(
        wells=wells,
        target_inlet_pressure_bara=140.0,
    )
    well_a = next(w for w in result.wells if w.name == "WELL-A")
    assert well_a.rate_sm3_per_day == 0.0
    assert well_a.flow_warning == "high"
    assert result.flowing_well_count == 1
    assert result.overall_warning == "high"


def test_regulate_flow_applies_max_rate_cap() -> None:
    wells = _regulated_wells()
    wells[0]["max_rate_sm3_per_day"] = 1.0e6
    result = ProductionNetworkModel().regulate_flow_from_inlet_pressure(
        wells=wells,
        target_inlet_pressure_bara=140.0,
    )
    well_a = next(w for w in result.wells if w.name == "WELL-A")
    assert well_a.rate_sm3_per_day == pytest.approx(1.0e6)
    assert well_a.flow_warning == "watch"


def test_regulate_flow_rejects_empty_wells() -> None:
    with pytest.raises(ValueError):
        ProductionNetworkModel().regulate_flow_from_inlet_pressure(
            wells=[],
            target_inlet_pressure_bara=140.0,
        )


def _routing_option(wells_per_line, lengths):
    wells = []
    manifolds = []
    for index, (count, length) in enumerate(zip(wells_per_line, lengths)):
        name = f"MANIFOLD-{index}"
        manifolds.extend(
            _manifolds(
                name=name, flowline_length_km=length, reference_rate_sm3_per_day=4.2e6
            )
        )
        for number in range(count):
            wells.append(
                _wells(
                    name=f"well-{index}-{number}",
                    manifold=name,
                    productivity_index_sm3_per_day_bar=28_000.0,
                )[0]
            )
    return ProductionNetworkModel().evaluate(
        wells=wells, manifolds=manifolds, required_arrival_pressure_bara=90.0
    )


@pytest.mark.parametrize(
    ("well_count", "expected_drop", "verdict"),
    [(1, 1.333, "ok"), (3, 12.0, "ok"), (8, 85.333, "high")],
)
def test_scale_flowline_loss_and_report_basis(well_count, expected_drop, verdict):
    result = _routing_option([well_count], [8.0])
    line = result.manifolds[0]
    assert line.total_rate_sm3_per_day == pytest.approx(1.4e6 * well_count)
    assert line.pressure_gradient_bar_per_km == 1.5
    assert line.reference_rate_sm3_per_day == 4.2e6
    assert line.flowline_dp_bar == pytest.approx(expected_drop)
    assert result.overall_warning == verdict


def test_split_routing_reverses_constant_gradient_order():
    single = _routing_option([5], [8.0])
    split = _routing_option([3, 2], [8.0, 12.0])
    assert single.total_rate_sm3_per_day == split.total_rate_sm3_per_day == 7e6
    assert single.min_arrival_pressure_bara == pytest.approx(86.667)
    assert split.min_arrival_pressure_bara == pytest.approx(108.0)
    assert single.overall_warning == "high"
    assert split.overall_warning == "ok"


def test_impossible_line_pressure_is_not_hidden_by_a_feasible_line():
    result = _routing_option([10, 1], [8.0, 8.0])
    impossible, feasible = result.manifolds
    assert impossible.flowline_dp_bar == pytest.approx(133.333)
    assert impossible.arrival_pressure_bara is None
    assert impossible.arrival_margin_bar is None
    assert impossible.arrival_warning == "high"
    assert feasible.arrival_pressure_bara == pytest.approx(118.667)
    assert result.min_arrival_pressure_bara is None
    assert result.overall_warning == "high"


@pytest.mark.parametrize(
    "reference_rate", [None, 0.0, -1.0, float("nan"), float("inf")]
)
def test_gradient_requires_positive_finite_reference_rate(reference_rate):
    manifolds = _manifolds(reference_rate_sm3_per_day=reference_rate)
    if reference_rate is None:
        del manifolds[0]["reference_rate_sm3_per_day"]
    with pytest.raises(ValueError, match=r"MANIFOLD-1\.reference_rate_sm3_per_day"):
        ProductionNetworkModel().evaluate(
            wells=_wells(), manifolds=manifolds, required_arrival_pressure_bara=90.0
        )
