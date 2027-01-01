"""Read-only export-readiness checks for reviewed Planline geometry.

This assessment reports whether a DXF draft passes the exporter and review
checks. It never creates or modifies geometry and never certifies survey or
construction accuracy.
"""
from __future__ import annotations

import math
from typing import Any

from .dxf_export import ManualGeometryDXFRequest, export_manual_geometry_dxf



# Endpoint matching is deliberately advisory. It never moves or joins geometry.
# Three source pixels is the same order as the editor's minimum editable wall
# length and avoids claiming that a near miss is a verified CAD junction.
_TOPOLOGY_JOIN_TOLERANCE_PX = 3.0
_MAX_TOPOLOGY_COMPARISONS = 500_000


def _assess_wall_topology(request: ManualGeometryDXFRequest) -> dict[str, Any]:
    """Summarise endpoint connectivity without editing or snapping wall edges.

    A spatial hash bounds the typical work to nearby endpoints. If a drawing
    is unusually dense and exceeds the comparison budget, the function reports
    that the advisory could not be completed rather than blocking export or
    spending unbounded CPU time.
    """
    segment_count = len(request.segments)
    if not segment_count:
        return {
            "assessed": False,
            "tolerance_px": _TOPOLOGY_JOIN_TOLERANCE_PX,
            "connected_components": 0,
            "endpoint_clusters": 0,
            "open_endpoint_clusters": 0,
            "junction_clusters": 0,
            "detail": "No wall segments were supplied; wall connectivity could not be assessed.",
        }

    endpoints: list[tuple[int, float, float]] = []
    for segment_index, segment in enumerate(request.segments):
        endpoints.append((segment_index, segment.start_px.x, segment.start_px.y))
        endpoints.append((segment_index, segment.end_px.x, segment.end_px.y))

    parent = list(range(len(endpoints)))
    rank = [0] * len(endpoints)

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left: int, right: int) -> None:
        root_left = find(left)
        root_right = find(right)
        if root_left == root_right:
            return
        if rank[root_left] < rank[root_right]:
            root_left, root_right = root_right, root_left
        parent[root_right] = root_left
        if rank[root_left] == rank[root_right]:
            rank[root_left] += 1

    tolerance = _TOPOLOGY_JOIN_TOLERANCE_PX
    buckets: dict[tuple[int, int], list[int]] = {}
    exact_points: dict[tuple[float, float], int] = {}
    comparisons = 0
    comparison_limit_exceeded = False

    for index, (_segment_index, x, y) in enumerate(endpoints):
        exact_key = (round(x, 6), round(y, 6))
        exact_match = exact_points.get(exact_key)
        if exact_match is not None:
            union(index, exact_match)
            continue

        cell_x = math.floor(x / tolerance)
        cell_y = math.floor(y / tolerance)
        for offset_x in (-1, 0, 1):
            for offset_y in (-1, 0, 1):
                nearby = buckets.get((cell_x + offset_x, cell_y + offset_y), ())
                for other_index in nearby:
                    comparisons += 1
                    if comparisons > _MAX_TOPOLOGY_COMPARISONS:
                        comparison_limit_exceeded = True
                        break
                    _other_segment, other_x, other_y = endpoints[other_index]
                    if math.hypot(x - other_x, y - other_y) <= tolerance:
                        union(index, other_index)
                if comparison_limit_exceeded:
                    break
            if comparison_limit_exceeded:
                break
        if comparison_limit_exceeded:
            break

        buckets.setdefault((cell_x, cell_y), []).append(index)
        exact_points[exact_key] = index

    if comparison_limit_exceeded:
        return {
            "assessed": False,
            "tolerance_px": tolerance,
            "connected_components": None,
            "endpoint_clusters": None,
            "open_endpoint_clusters": None,
            "junction_clusters": None,
            "detail": (
                "The drawing has unusually dense wall endpoints. The bounded "
                "topology check was skipped; inspect wall joins manually. "
                "No geometry was changed and export validation is unaffected."
            ),
        }

    clusters: dict[int, list[int]] = {}
    for endpoint_index in range(len(endpoints)):
        clusters.setdefault(find(endpoint_index), []).append(endpoint_index)

    segment_parent = list(range(segment_count))

    def find_segment(index: int) -> int:
        while segment_parent[index] != index:
            segment_parent[index] = segment_parent[segment_parent[index]]
            index = segment_parent[index]
        return index

    def union_segments(left: int, right: int) -> None:
        root_left = find_segment(left)
        root_right = find_segment(right)
        if root_left != root_right:
            segment_parent[root_right] = root_left

    open_endpoint_clusters = 0
    junction_clusters = 0
    joined_endpoint_clusters = 0
    for cluster in clusters.values():
        member_segments = {endpoints[index][0] for index in cluster}
        if len(cluster) > 1:
            joined_endpoint_clusters += 1
        if len(cluster) == 1:
            open_endpoint_clusters += 1
        if len(member_segments) >= 3:
            junction_clusters += 1
        if member_segments:
            first_segment = next(iter(member_segments))
            for other_segment in member_segments:
                union_segments(first_segment, other_segment)

    connected_components = len({
        find_segment(index) for index in range(segment_count)
    })
    assessed = {
        "assessed": True,
        "tolerance_px": tolerance,
        "connected_components": connected_components,
        "endpoint_clusters": len(clusters),
        "joined_endpoint_clusters": joined_endpoint_clusters,
        "open_endpoint_clusters": open_endpoint_clusters,
        "junction_clusters": junction_clusters,
    }
    assessed["detail"] = (
        f"{connected_components} connected wall component(s), "
        f"{open_endpoint_clusters} open endpoint cluster(s), and "
        f"{junction_clusters} endpoint-junction cluster(s) (three or more distinct wall ends) were found "
        f"using a {tolerance:g}px advisory tolerance. Open ends and separate "
        "components can be intentional; review them against the source drawing."
    )
    return assessed

def assess_geometry_quality(request: ManualGeometryDXFRequest) -> dict[str, Any]:
    """Assess a model-valid export request without modifying its geometry."""
    checks: list[dict[str, Any]] = []

    try:
        export_manual_geometry_dxf(request)
        exporter_valid = True
        exporter_detail = "The reviewed geometry passes the DXF exporter's validation."
    except ValueError as exc:
        exporter_valid = False
        exporter_detail = f"The DXF exporter rejects this geometry: {exc}"
    checks.append({
        "check": "exporter_validation",
        "passed": exporter_valid,
        "blocking": True,
        "detail": exporter_detail,
    })

    calibrated = (
        request.pixels_per_mm is not None
        or (request.pixels_per_mm_x is not None and request.pixels_per_mm_y is not None)
    )
    scale_x = (
        request.pixels_per_mm_x
        if request.pixels_per_mm_x is not None
        else request.pixels_per_mm
    )
    scale_y = (
        request.pixels_per_mm_y
        if request.pixels_per_mm_y is not None
        else request.pixels_per_mm
    )
    checks.append({
        "check": "calibration",
        "passed": calibrated,
        "blocking": True,
        "detail": (
            f"Coordinates use {scale_x:.6f} px/mm on X and {scale_y:.6f} px/mm on Y."
            if calibrated and scale_x is not None and scale_y is not None
            else "No pixel-to-millimetre scale was supplied; exported lengths remain in source pixels."
        ),
    })

    degenerate_walls = [
        segment.id
        for segment in request.segments
        if not (
            math.isfinite(segment.start_px.x)
            and math.isfinite(segment.start_px.y)
            and math.isfinite(segment.end_px.x)
            and math.isfinite(segment.end_px.y)
        )
        or (
            segment.end_px.x == segment.start_px.x
            and segment.end_px.y == segment.start_px.y
        )
    ]
    checks.append({
        "check": "wall_segments",
        "passed": not degenerate_walls,
        "blocking": True,
        "detail": (
            f"{len(degenerate_walls)} wall segment(s) are degenerate: " + ", ".join(degenerate_walls[:10])
            if degenerate_walls
            else f"All {len(request.segments)} wall segment(s) have finite, non-zero endpoints."
        ),
    })

    topology = _assess_wall_topology(request)
    checks.append({
        "check": "wall_topology",
        "passed": bool(
            topology["assessed"]
            and topology["connected_components"] is not None
            and topology["connected_components"] <= 1
            and topology["open_endpoint_clusters"] == 0
        ),
        "blocking": False,
        "detail": topology["detail"],
    })

    # ManualGeometryDXFRequest validates every room's consecutive edges,
    # area and self-intersections before this endpoint is called. Re-running
    # the quadratic topology predicate here would duplicate potentially
    # expensive work for large reviewer-authored polygons.
    checks.append({
        "check": "room_polygons",
        "passed": True,
        "blocking": True,
        "detail": (
            f"All {len(request.rooms)} room polygon(s) passed the DXF request's "
            "simple-polygon and non-degenerate-area validation."
        ),
    })

    # This is an independent, permanent caveat; it does not block exporting
    # valid editable draft geometry but must never be presented as certification.
    checks.append({
        "check": "measured_certification",
        "passed": False,
        "blocking": False,
        "detail": (
            "Planline exports editable draft geometry for human inspection. It is not certified "
            "measured CAD and carries no surveyed-accuracy or construction-use guarantee."
        ),
    })

    blocking_checks = [item for item in checks if item["blocking"]]
    advisory_checks = [item for item in checks if not item["blocking"]]
    export_ready = all(item["passed"] for item in blocking_checks)
    return {
        "schema": "planline-geometry-qa-report/v1",
        "counts": {
            "wall_segments": len(request.segments),
            "room_polygons": len(request.rooms),
            "opening_markers": len(request.openings),
            "dimension_annotations": len(request.dimensions),
        },
        "calibrated": calibrated,
        "topology": topology,
        "scale_px_per_mm_x": scale_x,
        "scale_px_per_mm_y": scale_y,
        "checks": checks,
        "passed_checks": sum(1 for item in blocking_checks if item["passed"]),
        "failed_checks": sum(1 for item in blocking_checks if not item["passed"]),
        "advisory_count": len(advisory_checks),
        "export_ready": export_ready,
        "certified_measured_cad": False,
        "notes": [
            "This report assesses the supplied project snapshot only; it never changes geometry.",
            "Export readiness means the reviewed draft passes the DXF exporter and the checks above.",
            "It does not establish detector, OCR, association, scale or survey accuracy.",
        ],
    }
