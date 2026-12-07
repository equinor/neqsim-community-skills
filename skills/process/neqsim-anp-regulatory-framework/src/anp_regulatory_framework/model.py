"""Registry of ANP (Brazil) regulations with verification status per instrument."""

from __future__ import annotations

import json
from functools import lru_cache
from importlib import resources
from typing import Any

SCHEMA = "anp_regulatory_framework.v1"


@lru_cache(maxsize=1)
def load_data() -> dict[str, Any]:
    """Return the bundled regulation registry (cached, treat as read-only)."""
    text = (
        resources.files("anp_regulatory_framework")
        .joinpath("data")
        .joinpath("anp_regulations.json")
        .read_text(encoding="utf-8")
    )
    return json.loads(text)


class AnpRegulations:
    """Look up ANP instruments by topic, id or free text."""

    def __init__(self) -> None:
        """Load the registry."""
        self._data = load_data()
        self._by_id = {item["id"]: item for item in self._data["instruments"]}

    def topics(self) -> dict[str, str]:
        """Return the topic keys with their descriptions."""
        return dict(self._data["topics"])

    def list_instruments(
        self, topic: str | None = None, verification: str | None = None
    ) -> list[dict[str, Any]]:
        """List instruments, optionally filtered.

        Args:
            topic: A key from ``topics()``; ``None`` returns all topics.
            verification: ``verified`` or ``recalled_verify``; ``None`` returns both.

        Returns:
            Matching instrument records.

        Raises:
            ValueError: If the topic or verification level is unknown.
        """
        if topic is not None and topic not in self._data["topics"]:
            raise ValueError(
                f"unknown topic {topic!r}; use one of {sorted(self._data['topics'])}"
            )
        if (
            verification is not None
            and verification not in self._data["verification_levels"]
        ):
            raise ValueError(
                f"unknown verification level {verification!r}; "
                f"use one of {sorted(self._data['verification_levels'])}"
            )
        return [
            dict(item)
            for item in self._data["instruments"]
            if (topic is None or topic in item["topics"])
            and (verification is None or item["verification"] == verification)
        ]

    def get(self, instrument_id: str) -> dict[str, Any]:
        """Return one instrument record.

        Args:
            instrument_id: Registry id, for example ``ranp-982-2025``.

        Returns:
            The instrument record.

        Raises:
            KeyError: If the id is not in the registry.
        """
        return dict(self._by_id[instrument_id])

    def search(self, text: str) -> list[dict[str, Any]]:
        """Case-insensitive search over id, number, type and title.

        Args:
            text: Search words, all of which must occur.

        Returns:
            Matching instrument records.
        """
        words = text.lower().split()
        found = []
        for item in self._data["instruments"]:
            haystack = " ".join(
                str(item.get(key, ""))
                for key in ("id", "type", "number", "title", "status")
            ).lower()
            if all(word in haystack for word in words):
                found.append(dict(item))
        return found

    def cite(self, instrument_id: str) -> str:
        """Format a citation that carries the verification caveat.

        Args:
            instrument_id: Registry id.

        Returns:
            One-line citation string.

        Raises:
            KeyError: If the id is not in the registry.
        """
        item = self._by_id[instrument_id]
        status = f"; status: {item['status']}" if item.get("status") else ""
        caveat = (
            ""
            if item["verification"] == "verified"
            else " [recalled - verify number, status and revisions before use]"
        )
        return f"{item['type']} {item['number']} of {item['date']} - {item['title']}{status}{caveat}"

    def agent_rules(self) -> list[str]:
        """Return the rules an agent must follow when citing ANP regulations."""
        return list(self._data["agent_rules"])

    def official_sources(self) -> list[dict[str, str]]:
        """Return the official sources used to verify instruments."""
        return [dict(source) for source in self._data["official_sources"]]
