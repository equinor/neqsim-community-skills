from hmb_equipment_bridge import kind_of, records_from_unisim_dict


def _model():
    comp = {"Methane": 0.9, "Ethane": 0.1}
    s = lambda n, t, p, m: {
        "name": n,
        "temperature_C": t,
        "pressure_bara": p,
        "mass_flow_kgh": m,
        "composition": comp,
    }
    return {
        "fluid_packages": [
            {"name": "Basis-1", "components": [{"name": "Methane"}, {"name": "Ethane"}]}
        ],
        "flowsheet": {
            "name": "Main",
            "sub_flowsheets": [],
            "material_streams": [
                s("1", 30, 20, 1000.0),
                s("2", 30, 20, 1000.0),
                s("3", 120, 60, 1000.0),
                s("4", 40, 59, 1000.0),
            ],
            "operations": [
                {
                    "name": "23-VG001",
                    "type_name": "flashtank",
                    "feeds": ["1"],
                    "products": ["2"],
                    "properties": {},
                },
                {
                    "name": "23-KA001",
                    "type_name": "compressor",
                    "feeds": ["2"],
                    "products": ["3"],
                    "properties": {"power_kW": 120.0},
                },
                {
                    "name": "23-HA001",
                    "type_name": "coolerop",
                    "feeds": ["3"],
                    "products": ["4"],
                    "properties": {"duty_kW": 30.0},
                },
                {
                    "name": "MIX-100",
                    "type_name": "mixerop",
                    "feeds": ["1"],
                    "products": ["2"],
                    "properties": {},
                },
            ],
        },
    }


def test_kind_mapping():
    assert kind_of("flashtank", "23-VG001") == "scrubber"
    assert kind_of("flashtank", "20-VA001") == "separator"
    assert kind_of("mixerop", "20-MX001") is None


def test_records_from_unisim_dict():
    recs, skipped, pkg = records_from_unisim_dict(_model())
    assert pkg["name"] == "Basis-1" and not skipped
    kinds = {r["tag"]: r["kind"] for r in recs}
    assert kinds == {
        "23-VG001": "scrubber",
        "23-KA001": "compressor",
        "23-HA001": "cooler",
    }
    comp = next(r for r in recs if r["tag"] == "23-KA001")
    assert comp["P_out_bara"] == 60 and comp["ref"]["unisim_power_kW"] == 120.0
