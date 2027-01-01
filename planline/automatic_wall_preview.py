"""First-pass, unscaled wall-face geometry from detector wall regions.

This stage deliberately does not infer metric scale, rooms, openings or diagonal
walls. It gives the drawing workspace editable pixel-space wall-face candidates
immediately after detection; the dimension-constrained reconstruction stage can
replace this preview once reviewed measurements are available.
"""
from __future__ import annotations

import math
from statistics import median
from typing import Any

from pydantic import BaseModel, Field, model_validator

from .reconstruction import (
    ReconstructionDetection,
    _axis,
    _junction_candidates,
    _rect,
)


class AutomaticWallPreviewRequest(BaseModel):
    source_width: int = Field(ge=1, le=25_000_000)
    source_height: int = Field(ge=1, le=25_000_000)
    source_page_index: int = Field(default=0, ge=0, le=10_000)
    detections: list[ReconstructionDetection] = Field(default_factory=list, max_length=5_000)

    @model_validator(mode="after")
    def validate_source_and_detections(self) -> "AutomaticWallPreviewRequest":
        if self.source_width * self.source_height > 25_000_000:
            raise ValueError("Source image exceeds the 25-megapixel wall-preview limit.")
        ids = [item.id for item in self.detections]
        if len(ids) != len(set(ids)):
            raise ValueError("Detection IDs must be unique.")
        for item in self.detections:
            try:
                x1, y1, x2, y2 = (
                    float(item.bbox[key]) for key in ("x1", "y1", "x2", "y2")
                )
            except (KeyError, TypeError, ValueError, OverflowError) as exc:
                raise ValueError(f"Detection {item.id} has an invalid bounding box.") from exc
            if not all(math.isfinite(value) for value in (x1, y1, x2, y2)):
                raise ValueError(f"Detection {item.id} has non-finite coordinates.")
            if (
                x1 < 0 or y1 < 0
                or x2 > self.source_width or y2 > self.source_height
                or x2 <= x1 or y2 <= y1
            ):
                raise ValueError(f"Detection {item.id} lies outside the source image.")
        return self


def create_automatic_wall_preview(
    request: AutomaticWallPreviewRequest,
) -> dict[str, Any]:
    """Convert axis-aligned wall detections into editable pixel-space face edges."""
    wall_detections = [
        item for item in request.detections if item.class_name == "wall"
    ]
    segments: list[dict[str, Any]] = []
    skipped_walls: list[dict[str, str]] = []
    detected_wall_thicknesses: list[float] = []

    for wall in wall_detections:
        rect = _rect(wall)
        orientation = _axis(rect)
        if orientation == "horizontal":
            detected_wall_thicknesses.append(float(rect["height"]))
        elif orientation == "vertical":
            detected_wall_thicknesses.append(float(rect["width"]))
        if orientation is None:
            skipped_walls.append({
                "detection_id": wall.id,
                "reason": "The detected wall region is not clearly horizontal or vertical.",
            })
            continue

        if orientation == "horizontal":
            edges = [
                ({"x": rect["x1"], "y": rect["y1"]}, {"x": rect["x2"], "y": rect["y1"]}),
                ({"x": rect["x1"], "y": rect["y2"]}, {"x": rect["x2"], "y": rect["y2"]}),
            ]
        else:
            edges = [
                ({"x": rect["x1"], "y": rect["y1"]}, {"x": rect["x1"], "y": rect["y2"]}),
                ({"x": rect["x2"], "y": rect["y1"]}, {"x": rect["x2"], "y": rect["y2"]}),
            ]

        for face_index, (start, end) in enumerate(edges, start=1):
            segments.append({
                "id": f"auto-preview-wall-{len(segments) + 1:04d}",
                "type": "wall_segment",
                "start_px": {
                    "x": round(float(start["x"]), 2),
                    "y": round(float(start["y"]), 2),
                },
                "end_px": {
                    "x": round(float(end["x"]), 2),
                    "y": round(float(end["y"]), 2),
                },
                "source_page_index": request.source_page_index,
                "created_by_auto_preview": True,
                "source_detection_id": wall.id,
                "detector_confidence": wall.confidence,
                "wall_orientation": orientation,
                "wall_face_index": face_index,
            })

    # Bounding-box edges from adjoining wall regions rarely land on the
    # exact same pixel. Estimate a conservative snap-review radius from the
    # detected wall thickness, bounded so dense plans do not create huge
    # numbers of unrelated endpoint suggestions. These remain review-only.
    junction_tolerance_px = (
        round(max(2.0, min(10.0, median(detected_wall_thicknesses) * 0.5)), 2)
        if detected_wall_thicknesses else 2.0
    )
    junction_candidates = _junction_candidates(
        segments,
        tolerance_px=junction_tolerance_px,
        max_comparisons=500_000,
    )
    junction_candidates_skipped = junction_candidates is None
    if junction_candidates_skipped:
        junction_candidates = []
    warnings = [
        "This is an automatic, unscaled first-pass wall preview in source-image pixels.",
        "Each axis-aligned detected wall bounding box becomes two parallel face edges; the boxes are proposals, not measured wall boundaries.",
        "Diagonal or ambiguous wall regions are skipped. Rooms, doors, windows, openings and missing walls are not inferred in this preview.",
        "Verify every edge against the source drawing. Confirmed dimensions are required before metric reconstruction and calibrated CAD export.",
    ]
    if junction_candidates_skipped:
        warnings.append(
            "Endpoint connection suggestions were skipped because the detected wall layout exceeded the bounded comparison budget. Review joins manually."
        )
    return {
        "status": "preview",
        "geometry_kind": "automatic_unscaled_wall_face_preview",
        "segments": segments,
        "junction_candidates": junction_candidates,
        "junction_tolerance_px": junction_tolerance_px,
        "scale": None,
        "measurements": [],
        "skipped_dimensions": [],
        "skipped_walls": skipped_walls,
        "wall_regions_used": len({
            item["source_detection_id"] for item in segments
        }),
        "detected_wall_regions": len(wall_detections),
        "warnings": warnings,
    }
