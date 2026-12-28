"""Compare two routed alternatives from one normalized NeqSim layout study."""

from math import isfinite


def _index(rows, key):
    index = {}
    for row in rows:
        name = row.get(key)
        if not isinstance(name, str) or not name.strip() or name in index:
            raise ValueError(f"Missing or duplicate {key}: {name!r}")
        index[name] = row
    return index


def _number(value):
    if type(value) not in (float, int) or not isfinite(value):
        raise ValueError(f"Expected a finite number, got {value!r}")
    return value


def _snapshot(alternative, tags, connections):
    placements = _index(alternative["placements"], "tag")
    if placements.keys() - tags:
        raise ValueError("Unknown equipment tag in layout")
    poses = {
        tag: (
            p["deck"],
            _number(p["x_m"]),
            _number(p["y_m"]),
            _number(p.get("rotation_deg", 0)),
        )
        for tag, p in placements.items()
    }
    estimates = alternative.get("route_estimates") or {}
    if estimates and estimates.get("evidence_class") != "SCREENING_ESTIMATE":
        raise ValueError("Expected layout-study screening estimates")
    routes = _index(estimates.get("routes", []), "connection_id")
    if routes.keys() - connections.keys():
        raise ValueError("Unknown connection in layout")
    for name, route in routes.items():
        if any(
            route.get(key) != connections[name][key] for key in ("from_tag", "to_tag")
        ):
            raise ValueError(f"Connection endpoints changed for {name}")
    return poses, routes


def _route(poses, routes, name, start, end):
    route = routes.get(name)
    if route is None:
        return "MISSING_ROUTE", None, None
    if start not in poses or end not in poses:
        return "NOT_PLACED", None, None
    if route["status"] != "ROUTED":
        return route["status"], None, None
    length = _number(route["length_m"])
    points = route["points_m"]
    # NeqSim emits an empty, zero-length route for a self-connection.
    if length < 0 or (start != end and len(points) < 2):
        raise ValueError(f"Invalid route for {name}")
    for point in points:
        if len(point) != 3:
            raise ValueError(f"Expected 3D coordinates for {name}")
        for value in point:
            _number(value)
    return "ROUTED", length, points


def compare_layout_routes(study, baseline, revised):
    """List connections to review after a placement or route change.

    Supply freshly routed alternatives from the same study and coordinate frame.
    The study fixes connection identity and direction. Gaps remain visible even
    without an edit. Length differences are estimates only, in plant metres.
    """
    tags = _index(study["equipment"], "tag").keys()
    connections = _index(study["connections"], "id")
    before, old = _snapshot(baseline, tags, connections)
    after, new = _snapshot(revised, tags, connections)
    changed = {tag for tag in tags if before.get(tag) != after.get(tag)}
    review = []
    for name, connection in connections.items():
        start, end = connection["from_tag"], connection["to_tag"]
        if start not in tags or end not in tags:
            raise ValueError(f"Unknown endpoint for {name}")
        a, length_a, path_a = _route(before, old, name, start, end)
        b, length_b, path_b = _route(after, new, name, start, end)
        attached = start in changed or end in changed
        comparable = a == b == "ROUTED"
        if comparable and not attached and path_a == path_b and length_a == length_b:
            continue
        review.append(
            {
                "connection_id": name,
                "from_tag": start,
                "to_tag": end,
                "endpoint_changed": attached,
                "baseline_status": a,
                "revised_status": b,
                "delta_length_m": round(length_b - length_a, 6) if comparable else None,
            }
        )
    return {
        "baseline_id": baseline["id"],
        "revised_id": revised["id"],
        "evidence_class": "SCREENING_ESTIMATE",
        "changed_tags": sorted(changed),
        "unplaced_tags": sorted(tags - (before.keys() & after.keys())),
        "review": review,
    }
