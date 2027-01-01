from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator

from planline import api


def _wall(detection_id: str, bbox: tuple[float, float, float, float]) -> dict:
    x1, y1, x2, y2 = bbox
    return {
        "id": detection_id,
        "class_name": "wall",
        "confidence": 0.9,
        "bbox": {"x1": x1, "y1": y1, "x2": x2, "y2": y2},
    }


def test_automatic_wall_preview_creates_two_source_pixel_faces_per_axis_aligned_wall() -> None:
    response = TestClient(api.app).post(
        "/api/automatic-wall-preview",
        json={
            "source_width": 300,
            "source_height": 300,
            "source_page_index": 2,
            "detections": [
                _wall("det-001", (10, 20, 110, 30)),
                _wall("det-002", (100, 30, 110, 120)),
            ],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "preview"
    assert payload["geometry_kind"] == "automatic_unscaled_wall_face_preview"
    assert payload["scale"] is None
    assert payload["wall_regions_used"] == 2
    assert len(payload["segments"]) == 4
    assert payload["segments"][0]["start_px"] == {"x": 10.0, "y": 20.0}
    assert payload["segments"][0]["end_px"] == {"x": 110.0, "y": 20.0}
    assert payload["segments"][0]["created_by_auto_preview"] is True
    assert payload["segments"][0]["source_page_index"] == 2
    assert all(item["created_by_auto_preview"] for item in payload["segments"])
    assert payload["junction_candidates"]
    assert payload["junction_tolerance_px"] == 5.0

    schema = json.loads(
        (Path(__file__).resolve().parents[1] / "schemas" / "planline-project-v1.schema.json").read_text()
    )
    Draft202012Validator(schema["properties"]["reconstruction"]).validate(payload)
    geometry_item_schema = schema["properties"]["geometry"]["items"]
    for segment in payload["segments"]:
        Draft202012Validator(geometry_item_schema).validate(segment)


def test_automatic_wall_preview_skips_ambiguous_and_non_wall_detections() -> None:
    response = TestClient(api.app).post(
        "/api/automatic-wall-preview",
        json={
            "source_width": 300,
            "source_height": 300,
            "detections": [
                _wall("ambiguous", (20, 20, 40, 35)),
                {
                    "id": "dimension-line",
                    "class_name": "dimension_line",
                    "confidence": 0.95,
                    "bbox": {"x1": 30, "y1": 50, "x2": 200, "y2": 55},
                },
            ],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["segments"] == []
    assert payload["wall_regions_used"] == 0
    assert payload["detected_wall_regions"] == 1
    assert payload["skipped_walls"] == [{
        "detection_id": "ambiguous",
        "reason": "The detected wall region is not clearly horizontal or vertical.",
    }]


def test_automatic_wall_preview_accepts_no_wall_detections() -> None:
    response = TestClient(api.app).post(
        "/api/automatic-wall-preview",
        json={"source_width": 240, "source_height": 160, "detections": []},
    )

    assert response.status_code == 200
    assert response.json()["segments"] == []


def test_automatic_wall_preview_rejects_detections_outside_source_image() -> None:
    response = TestClient(api.app).post(
        "/api/automatic-wall-preview",
        json={
            "source_width": 100,
            "source_height": 100,
            "detections": [_wall("outside", (10, 10, 120, 20))],
        },
    )

    assert response.status_code == 422


def test_upload_analysis_triggers_automatic_preview_and_blocks_unscaled_cad_export() -> None:
    drawing_js = (api.WEB_DIR / "app.js").read_text(encoding="utf-8")
    drawing_html = (api.WEB_DIR / "index.html").read_text(encoding="utf-8")

    assert "await generateAutomaticWallPreview(payload);" in drawing_js
    assert 'fetch("/api/automatic-wall-preview"' in drawing_js
    assert "created_by_auto_preview" in drawing_js
    assert "unscaledAutomaticPreview" in drawing_js
    assert "Rebuild using verified dimensions" in drawing_html
    assert "segment.created_by_auto_preview === true" in drawing_js
    assert "segment.created_by_reconstruction === true || segment.created_by_auto_preview === true" in drawing_js

def test_automatic_wall_preview_bounds_dense_endpoint_suggestions() -> None:
    detections = [
        _wall(f"dense-{index:04d}", (10, 10, 110, 20))
        for index in range(600)
    ]
    response = TestClient(api.app).post(
        "/api/automatic-wall-preview",
        json={
            "source_width": 300,
            "source_height": 300,
            "detections": detections,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert len(payload["segments"]) == 1_200
    assert payload["junction_candidates"] == []
    assert any(
        "endpoint connection suggestions were skipped" in warning.lower()
        for warning in payload["warnings"]
    )
