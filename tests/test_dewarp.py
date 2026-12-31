from __future__ import annotations

import numpy as np
import cv2
import pytest

from planline.dewarp import (
    MAX_CORRECTION_DEGREES,
    assess_skew,
    correct_skew,
    estimate_skew_degrees,
)


def _plan_image() -> np.ndarray:
    """Axis-aligned room outline plus partitions, like a simple floor plan."""
    image = np.full((600, 800, 3), 255, dtype=np.uint8)
    outline = np.array([[100, 100], [700, 100], [700, 500], [100, 500]], dtype=np.int32)
    cv2.polylines(image, [outline], True, 0, 6)
    cv2.line(image, (400, 100), (400, 500), 0, 6)
    cv2.line(image, (100, 300), (700, 300), 0, 6)
    return image


def _rotate(image: np.ndarray, angle: float) -> np.ndarray:
    height, width = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
    return cv2.warpAffine(image, matrix, (width, height), borderValue=255)


def test_untouched_plan_reports_no_skew() -> None:
    assessment = assess_skew(_plan_image())
    assert abs(assessment["skew_degrees"]) < 0.5
    assert assessment["correction_available"] is False
    assert assessment["correction_limit_degrees"] == MAX_CORRECTION_DEGREES


@pytest.mark.parametrize("applied_angle", [3.0, -5.0, 8.0])
def test_estimate_recovers_applied_rotation_within_tolerance(applied_angle: float) -> None:
    image = _rotate(_plan_image(), applied_angle)
    estimated = estimate_skew_degrees(image)
    # The estimator signs are opposite the applied warp; compare magnitudes.
    assert abs(abs(estimated) - abs(applied_angle)) < 1.5


def test_large_skew_is_rejected_not_corrected() -> None:
    image = _rotate(_plan_image(), 25.0)
    assessment = assess_skew(image)
    assert assessment["correction_available"] is False
    with pytest.raises(ValueError, match="exceeds the"):
        correct_skew(image, 25.0)


def test_non_finite_angle_is_rejected() -> None:
    with pytest.raises(ValueError, match="finite"):
        correct_skew(_plan_image(), float("nan"))
    with pytest.raises(ValueError, match="finite"):
        correct_skew(_plan_image(), float("inf"))


def test_zero_angle_returns_input_unchanged() -> None:
    image = _plan_image()
    corrected = correct_skew(image, 0.0)
    assert corrected is image


def test_correction_restores_axis_alignment() -> None:
    applied = 4.0
    skewed = _rotate(_plan_image(), applied)
    estimated = estimate_skew_degrees(skewed)
    corrected = correct_skew(skewed, estimated)
    # After correction the dominant lines are axis-aligned again.
    assert abs(estimate_skew_degrees(corrected)) < 1.0


def test_empty_and_tiny_images_report_no_skew() -> None:
    assert assess_skew(np.zeros((0, 0, 3), dtype=np.uint8))["skew_degrees"] == 0.0
    assert assess_skew(np.zeros((10, 10, 3), dtype=np.uint8))["skew_degrees"] == 0.0
    assert estimate_skew_degrees(np.zeros((0, 0, 3), dtype=np.uint8)) == 0.0


def test_correction_rejects_empty_image() -> None:
    with pytest.raises(ValueError, match="empty"):
        correct_skew(np.zeros((0, 0, 3), dtype=np.uint8), 2.0)


def test_correction_expands_canvas_to_preserve_boundary_content() -> None:
    image = np.full((100, 200), 255, dtype=np.uint8)
    image[:12, :12] = 0
    corrected = correct_skew(image, 12.0)

    assert corrected.shape[0] > image.shape[0]
    assert corrected.shape[1] > image.shape[1]
    # The corner mark must remain in the expanded output rather than being
    # clipped by the original fixed-size destination.
    assert np.count_nonzero(corrected < 128) >= 100


@pytest.mark.parametrize(
    "image",
    [
        np.zeros((128, 160), dtype=np.float32),
        np.zeros((128, 160), dtype=np.uint16),
        np.zeros((128, 160, 4), dtype=np.uint8),
    ],
)
def test_estimator_accepts_supported_non_uint8_and_bgra_inputs(image: np.ndarray) -> None:
    assert estimate_skew_degrees(image) == 0.0


def test_estimator_rejects_unsupported_channel_layout_without_raising() -> None:
    image = np.zeros((128, 160, 2), dtype=np.uint8)
    assert estimate_skew_degrees(image) == 0.0

@pytest.mark.parametrize("read_only", [False, True])
def test_estimator_does_not_mutate_float_grayscale_input(read_only: bool) -> None:
    image = np.zeros((128, 160), dtype=np.float32)
    image[0, 0] = np.nan
    image[0, 1] = np.inf
    if read_only:
        image.setflags(write=False)

    assert estimate_skew_degrees(image) == 0.0
    assert np.isnan(image[0, 0])
    assert np.isposinf(image[0, 1])


def test_corrected_image_respects_the_25_megapixel_workspace_limit() -> None:
    # The shape is large enough that a 15-degree expanded canvas would exceed
    # the API's accepted image budget. Reject before allocating the warped image.
    image = np.zeros((5000, 5000), dtype=np.uint8)
    with pytest.raises(ValueError, match="25-megapixel limit"):
        correct_skew(image, 15.0)


def test_assessment_explains_when_no_correction_is_available() -> None:
    assessment = assess_skew(np.full((100, 100), 255, dtype=np.uint8))
    assert assessment["correction_available"] is False
    assert assessment["reason"]
    assert "unverified" in assessment["note"]
