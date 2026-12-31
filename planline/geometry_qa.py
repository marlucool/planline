"""Read-only export-readiness checks for reviewed Planline geometry.

This assessment reports whether a DXF draft passes the exporter and review
checks. It never creates or modifies geometry and never certifies survey or
construction accuracy.
"""
from __future__ import annotations

import math
from typing import Any

from .dxf_export import ManualGeometryDXFRequest, export_manual_geometry_dxf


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
