"""Read-only export-readiness checks for reviewed Planline geometry.

This assessment reports whether a DXF draft passes the exporter and review
checks. It never creates or modifies geometry and never certifies survey or
construction accuracy.
"""
from __future__ import annotations

import math
from typing import Any

from .dxf_export import (
    ManualGeometryDXFRequest,
    _polygon_area,
    _polygon_self_intersects,
    export_manual_geometry_dxf,
)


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
        "detail": (
            f"{len(degenerate_walls)} wall segment(s) are degenerate: " + ", ".join(degenerate_walls[:10])
            if degenerate_walls
            else f"All {len(request.segments)} wall segment(s) have finite, non-zero endpoints."
        ),
    })

    invalid_rooms: list[str] = []
    for room in request.rooms:
        points = room.vertices_px
        if _polygon_self_intersects(points):
            invalid_rooms.append(f"{room.id} (self-intersecting)")
        elif _polygon_area(points) <= 0.0:
            invalid_rooms.append(f"{room.id} (zero area)")
    checks.append({
        "check": "room_polygons",
        "passed": not invalid_rooms,
        "detail": (
            f"{len(invalid_rooms)} room polygon(s) are invalid: " + ", ".join(invalid_rooms[:10])
            if invalid_rooms
            else f"All {len(request.rooms)} room polygon(s) are simple, non-degenerate polygons."
        ),
    })

    # This is an independent, permanent caveat; it does not block exporting
    # valid editable draft geometry but must never be presented as certification.
    checks.append({
        "check": "measured_certification",
        "passed": False,
        "detail": (
            "Planline exports editable draft geometry for human inspection. It is not certified "
            "measured CAD and carries no surveyed-accuracy or construction-use guarantee."
        ),
    })

    blocking_checks = [
        item for item in checks if item["check"] != "measured_certification"
    ]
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
        "scale_px_per_mm_x": scale_x,
        "scale_px_per_mm_y": scale_y,
        "checks": checks,
        "passed_checks": sum(1 for item in checks if item["passed"]),
        "failed_checks": sum(1 for item in checks if not item["passed"]),
        "export_ready": export_ready,
        "certified_measured_cad": False,
        "notes": [
            "This report assesses the supplied project snapshot only; it never changes geometry.",
            "Export readiness means the reviewed draft passes the DXF exporter and the checks above.",
            "It does not establish detector, OCR, association, scale or survey accuracy.",
        ],
    }
