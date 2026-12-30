"""Flare network topology from the edge list written by the COM runner.

Each edge row has ``From``, ``FromType``, ``Role``, ``To`` and ``ToType``. UniSim Flare names are
padded with spaces and their case differs between collections, so all names are normalised to
stripped lower case.
"""

from __future__ import annotations

import csv
from collections import defaultdict, deque
from pathlib import Path


def _norm(name: str) -> str:
    return str(name).strip().lower()


class FlareNetwork:
    """Undirected network graph with routes from any unit to the flare tip."""

    def __init__(
        self, edges: list[dict[str, str]], tip_prefix: str | None = None
    ) -> None:
        """Build the graph.

        Args:
            edges: edge rows with keys From, FromType, Role, To and ToType.
            tip_prefix: name prefix of the flare tip; default is the first unit whose FromType is
                ``Tips``.

        Raises:
            ValueError: if no flare tip is found.
        """
        self.adjacency: dict[str, set[str]] = defaultdict(set)
        self.outlet: dict[str, str] = {}
        self.pipe_names: dict[str, str] = {}
        tips = []
        for row in edges:
            a, b = _norm(row["From"]), _norm(row["To"])
            self.adjacency[a].add(b)
            self.adjacency[b].add(a)
            if row.get("ToType") == "clsPipe":
                self.pipe_names[b] = str(row["To"]).strip()
            if (
                str(row.get("Role", "")).strip() == "Outlet"
                and row.get("ToType") == "clsPipe"
            ):
                self.outlet[a] = b
            if row.get("FromType") == "Tips":
                tips.append(a)
        if tip_prefix is not None:
            tips = [n for n in self.adjacency if n.startswith(_norm(tip_prefix))]
        if not tips:
            raise ValueError("no flare tip in the edge list")
        self.tip = tips[0]
        self._parent = self._bfs(self.tip)

    @classmethod
    def from_csv(cls, path: str | Path, tip_prefix: str | None = None) -> FlareNetwork:
        """Read the edge list written by the runner (``network_edges.csv``).

        Args:
            path: CSV path.
            tip_prefix: optional flare-tip name prefix.

        Returns:
            Network graph.
        """
        with open(path, newline="", encoding="utf-8-sig") as handle:
            return cls(list(csv.DictReader(handle)), tip_prefix)

    def _bfs(self, root: str) -> dict[str, str]:
        parent: dict[str, str] = {}
        seen = {root}
        queue = deque([root])
        while queue:
            u = queue.popleft()
            for v in sorted(self.adjacency[u]):
                if v not in seen:
                    seen.add(v)
                    parent[v] = u
                    queue.append(v)
        return parent

    def route(self, start: str, pipes_only: bool = True) -> list[str]:
        """Shortest path from a unit or pipe to the flare tip, in flow order.

        Args:
            start: name of a source (relief or control valve) or pipe.
            pipes_only: drop non-pipe nodes (tees, connectors, the tip).

        Returns:
            Names on the route, normalised to lower case.

        Raises:
            KeyError: if the name is not in the network or not connected to the tip.
        """
        node = _norm(start)
        if node in self.outlet:
            node = self.outlet[node]
        if node != self.tip and node not in self._parent:
            raise KeyError(f"{start!r} is not connected to the flare tip")
        out = [node]
        while node in self._parent:
            node = self._parent[node]
            out.append(node)
        if pipes_only:
            out = [n for n in out if n in self.pipe_names]
        return out
