from __future__ import annotations

import asyncio
import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from planline import api


class FakeBoxes:
    xyxy = np.array([[10, 20, 110, 60], [120, 80, 180, 110]], dtype=float)
    cls = np.array([0, 2], dtype=float)
    conf = np.array([0.91, 0.77], dtype=float)

    def __len__(self) -> int:
        return len(self.xyxy)


class FakeResult:
    names = {0: "wall", 1: "dimension_line", 2: "dimension_value"}
    boxes = FakeBoxes()


class FakeDetector:
    def __init__(self, expected_conf: float = 0.25) -> None:
        self.expected_conf = expected_conf

    def predict(self, **kwargs):
        assert kwargs["conf"] == self.expected_conf
        assert kwargs["imgsz"] == 640
        self.source = kwargs["source"]
        return [FakeResult()]


def image_bytes() -> bytes:
    image = np.full((160, 240, 3), 255, dtype=np.uint8)
    ok, encoded = cv2.imencode(".png", image)
    assert ok
    return encoded.tobytes()


def test_apply_image_adjustments_changes_intensity_without_changing_coordinates() -> None:
    source = np.array([[[50, 100, 200]]], dtype=np.uint8)
    adjusted = api.apply_image_adjustments(source, brightness=10, contrast=2)
    assert adjusted.shape == source.shape
    assert adjusted.tolist() == [[[110, 210, 255]]]
    assert source.tolist() == [[[50, 100, 200]]]


def test_apply_image_adjustments_rejects_out_of_range_values() -> None:
    source = np.zeros((2, 2, 3), dtype=np.uint8)
    with pytest.raises(ValueError, match="Brightness"):
        api.apply_image_adjustments(source, brightness=101)
    with pytest.raises(ValueError, match="Contrast"):
        api.apply_image_adjustments(source, contrast=2.1)


def test_serialise_detections_clamps_and_labels_boxes() -> None:
    detections = api.serialise_detections(FakeResult(), (120, 200, 3))
    assert len(detections) == 2
    assert detections[0]["class_name"] == "wall"
    assert detections[0]["confidence"] == 0.91
    assert detections[1]["class_name"] == "dimension_value"
    assert detections[1]["bbox"]["x2"] == 180.0


def test_serialise_detections_supports_list_class_names() -> None:
    class ListNameResult:
        names = ["wall", "dimension_line", "dimension_value"]
        boxes = FakeBoxes()

    detections = api.serialise_detections(ListNameResult(), (160, 240, 3))
    assert [item["class_name"] for item in detections] == [
        "wall",
        "dimension_value",
    ]


def test_serialise_detections_skips_non_finite_predictions() -> None:
    class InvalidBoxes:
        xyxy = np.array(
            [[np.nan, 0, 10, 10], [0, 0, 5, 5]], dtype=float
        )
        cls = np.array([0, 0], dtype=float)
        conf = np.array([0.9, np.nan], dtype=float)

        def __len__(self) -> int:
            return len(self.xyxy)

    class InvalidResult:
        names = {0: "wall"}
        boxes = InvalidBoxes()

    assert api.serialise_detections(InvalidResult(), (100, 100, 3)) == []



def test_analyse_offloads_dimension_association_from_event_loop(monkeypatch) -> None:
    import threading

    event_loop_threads: list[int] = []
    association_threads: list[int] = []
    original_run_in_threadpool = api.run_in_threadpool

    def associate(_detections):
        association_threads.append(threading.get_ident())
        return []

    async def observed_run_in_threadpool(function, *args, **kwargs):
        if function is associate:
            event_loop_threads.append(threading.get_ident())
        return await original_run_in_threadpool(function, *args, **kwargs)

    monkeypatch.setattr(api, "associate_dimensions", associate)
    monkeypatch.setattr(api, "run_in_threadpool", observed_run_in_threadpool)
    monkeypatch.setattr(
        api,
        "_detect_regions_serialized",
        lambda _image, _threshold: ([], {"strategy": "full_page"}),
    )

    response = TestClient(api.app).post(
        "/api/analyze",
        files={"file": ("plan.png", image_bytes(), "image/png")},
    )

    assert response.status_code == 200
    assert response.json()["association_candidates"] == []
    assert len(event_loop_threads) == 1
    assert len(association_threads) == 1
    assert association_threads[0] != event_loop_threads[0]


def test_analyse_uses_adjusted_image_for_detection_and_reports_settings(monkeypatch) -> None:
    detector = FakeDetector()
    monkeypatch.setattr(api, "get_detector", lambda: detector)
    source = np.full((160, 240, 3), 50, dtype=np.uint8)
    ok, encoded = cv2.imencode(".png", source)
    assert ok
    response = TestClient(api.app).post(
        "/api/analyze",
        data={"brightness": "10", "contrast": "1.5"},
        files={"file": ("plan.png", encoded.tobytes(), "image/png")},
    )
    assert response.status_code == 200
    assert detector.source[0, 0].tolist() == [85, 85, 85]
    assert response.json()["preprocessing"] == {
        "brightness": 10,
        "contrast": 1.5,
        "method": "linear_intensity_only",
    }


def test_analyse_returns_regions_without_fabricating_ocr(monkeypatch) -> None:
    monkeypatch.setattr(api, "get_detector", lambda: FakeDetector(expected_conf=0.4))
    client = TestClient(api.app)
    response = client.post(
        "/api/analyze",
        data={"confidence_threshold": "0.4"},
        files={"file": ("plan.png", image_bytes(), "image/png")},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["confidence_threshold"] == pytest.approx(0.4)
    assert payload["image"] == {"width": 240, "height": 160}
    assert payload["counts"] == {"wall": 1, "dimension_value": 1}
    assert len(payload["dimension_regions"]) == 1
    assert len(payload["association_candidates"]) == 1
    assert payload["association_candidates"][0]["status"] == "unmatched"
    assert payload["dimension_regions"][0]["association"]["confirmed"] is False
    assert payload["dimension_regions"][0]["crop_data_url"].startswith(
        "data:image/png;base64,"
    )


def test_settings_page_and_global_workspace_navigation_are_available() -> None:
    client = TestClient(api.app)
    settings = client.get("/settings")
    assert settings.status_code == 200
    assert "Updates" in settings.text
    assert 'href="/drawing"' in settings.text
    drawing = client.get("/drawing")
    assert 'href="/settings"' in drawing.text and "Settings" in drawing.text
    ocr = client.get("/ocr")
    assert 'href="/settings"' in ocr.text and "Settings" in ocr.text


def test_update_check_endpoint_returns_current_release_metadata(monkeypatch) -> None:
    monkeypatch.setattr(
        api.updater,
        "check_for_updates",
        lambda: {
            "status": "update_available",
            "current_version": "0.1.1",
            "latest_version": "0.1.2",
            "update_available": True,
            "install_available": True,
            "release_url": "https://github.com/marlucool/floorplan-digitizer/releases/tag/planline-v0.1.2",
            "release_notes": "Fixes and improvements",
            "published_at": "2026-11-25T00:00:00Z",
            "installer_size": 10_000_000,
            "message": "A verified installer is available.",
        },
    )
    response = TestClient(api.app).get("/api/updates/check")
    assert response.status_code == 200
    assert response.json()["latest_version"] == "0.1.2"
    assert response.json()["install_available"] is True


def test_dimension_chain_endpoint_proposes_single_missing_segment_without_verifying_it() -> None:
    response = TestClient(api.app).post(
        "/api/validate-dimension-chain",
        json={
            "segment_values": ["3000", None, "2500"],
            "segment_verified": [True, False, True],
            "overall_value": "10000",
            "overall_verified": True,
            "unit": "mm",
            "tolerance": "0",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["candidate_available"] is True
    assert payload["candidate_index"] == 1
    assert payload["candidate_value"] == "4500"
