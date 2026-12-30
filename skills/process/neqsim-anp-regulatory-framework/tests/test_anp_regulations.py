import pytest
from anp_regulatory_framework import AnpRegulations


def test_gas_quality_chain_is_verified_and_includes_current_resolution() -> None:
    registry = AnpRegulations()
    ids = [i["id"] for i in registry.list_instruments("gas_quality", "verified")]

    assert {"ranp-16-2008", "ranp-828-2020", "ranp-982-2025"} <= set(ids)
    assert registry.get("ranp-982-2025")["status"].startswith("in force")
    assert registry.get("portaria-anp-104-2002")["status"] == "revoked"


def test_recalled_instruments_carry_a_verify_caveat() -> None:
    registry = AnpRegulations()
    recalled = registry.list_instruments(verification="recalled_verify")

    assert {i["id"] for i in recalled} >= {
        "portaria-anp-249-2000",
        "resolucao-conjunta-anp-inmetro-1-2013",
    }
    assert "verify" in registry.cite("portaria-anp-249-2000")
    assert "verify" not in registry.cite("ranp-982-2025")


def test_search_matches_all_words() -> None:
    registry = AnpRegulations()

    assert [i["id"] for i in registry.search("flaring losses")] == [
        "portaria-anp-249-2000"
    ]
    assert "ranp-982-2025" in [i["id"] for i in registry.search("982")]
    assert registry.search("zzz nothing") == []


def test_every_instrument_uses_known_topics_and_levels() -> None:
    registry = AnpRegulations()
    topics = set(registry.topics())
    for item in registry.list_instruments():
        assert set(item["topics"]) <= topics
        assert item["verification"] in {"verified", "recalled_verify"}
        if item["verification"] == "verified":
            assert item.get("source")


def test_invalid_filters_and_ids_raise() -> None:
    registry = AnpRegulations()
    with pytest.raises(ValueError):
        registry.list_instruments(topic="cooking")
    with pytest.raises(ValueError):
        registry.list_instruments(verification="maybe")
    with pytest.raises(KeyError):
        registry.get("ranp-0-0000")
