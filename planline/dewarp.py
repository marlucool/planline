"""Conservative skew estimation and correction for scanned floor plans.

The estimator finds the dominant line direction of long wall-like segments and
reports it as a small rotation angle. The correction rotates the image by the
opposite angle with a bounded magnitude, so a badly skewed or photographed scan
is rejected rather than mangled. Nothing here is a measured-geometry operation:
the output is still a raster for human review, and corrections stay unverified.
"""
from __future__ import annotations

import math
from collections import defaultdict
from typing import Any

import cv2
import numpy as np

# Beyond this magnitude a scan is not "slightly skewed" — it is the wrong
# input entirely, and rotating it would misrepresent the drawing.
MAX_CORRECTION_DEGREES = 15.0

# Edge detector and line-finder constants. These mirror the conservative
# thresholds used elsewhere in Planline: find long, obvious lines only.
_CANNY_LOW = 50
_CANNY_HIGH = 150
_HOUGH_THRESHOLD = 120
_HOUGH_MAX_LINE_GAP = 25
# A line must span at least this fraction of the smaller image dimension to
# count as wall evidence rather than hatching, text strokes or noise.
_MIN_LINE_FRACTION = 0.12
# Angles within this many degrees of the dominant bucket are merged.
_CLUSTER_DEGREES = 3.0
# Bound CPU spent finding long lines on high-resolution scans.
_MAX_ESTIMATION_SIDE = 2048
# Keep rotated output within the same pixel budget accepted by the upload API.
_MAX_CORRECTED_PIXELS = 25_000_000


def _to_grayscale(image: np.ndarray) -> np.ndarray:
    if image.ndim == 3:
        if image.shape[2] == 3:
            image = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        elif image.shape[2] == 4:
            image = cv2.cvtColor(image, cv2.COLOR_BGRA2GRAY)
        else:
            raise ValueError("Expected a grayscale, BGR, or BGRA image.")
    elif image.ndim != 2:
        raise ValueError("Expected a grayscale, BGR, or BGRA image.")

    # OpenCV Canny requires uint8 input. Preserve common scan intensity ranges.
    if image.dtype == np.uint8:
        return image
    if np.issubdtype(image.dtype, np.bool_):
        return image.astype(np.uint8) * 255
    if not (np.issubdtype(image.dtype, np.integer) or np.issubdtype(image.dtype, np.floating)):
        raise ValueError("The image dtype must be numeric.")
    values = np.nan_to_num(image, copy=True, nan=0.0, posinf=0.0, neginf=0.0)
    if np.issubdtype(image.dtype, np.unsignedinteger):
        scale = 255.0 / float(np.iinfo(image.dtype).max)
        return np.clip(values.astype(np.float32) * scale, 0, 255).astype(np.uint8)
    if np.issubdtype(image.dtype, np.floating) and values.size:
        if 0.0 <= float(np.min(values)) and float(np.max(values)) <= 1.0:
            values = values * 255.0
    return np.clip(values, 0, 255).astype(np.uint8)


def _fold_angle(angle: float) -> float:
    """Fold any line angle into [-45, 45); wall lines are near-axis aligned."""
    while angle < -45.0:
        angle += 90.0
    while angle >= 45.0:
        angle -= 90.0
    return angle


def estimate_skew_degrees(image: np.ndarray) -> float:
    """Return the dominant near-axis line angle of the drawing, in degrees.

    The value uses image coordinates (y down), so a drawing whose walls appear
    rotated clockwise by the skew angle reports a matching signed angle. An
    empty or unreadable input reports 0.0 rather than raising.
    """
    if image.size == 0:
        return 0.0
    try:
        gray = _to_grayscale(image)
    except (TypeError, ValueError, cv2.error):
        return 0.0
    height, width = gray.shape[:2]
    if width < 32 or height < 32:
        return 0.0

    # Hough estimation does not benefit from processing every source pixel.
    # Resize large scans for bounded CPU/memory use; the line angle is invariant
    # under this uniform scale and the original raster is retained for correction.
    scale = min(1.0, _MAX_ESTIMATION_SIDE / max(width, height))
    if scale < 1.0:
        analysis_width = max(1, int(round(width * scale)))
        analysis_height = max(1, int(round(height * scale)))
        analysis = cv2.resize(
            gray,
            (analysis_width, analysis_height),
            interpolation=cv2.INTER_AREA,
        )
    else:
        analysis = gray

    analysis_height, analysis_width = analysis.shape[:2]
    edges = cv2.Canny(analysis, _CANNY_LOW, _CANNY_HIGH)
    minimum_length = max(16, int(min(analysis_width, analysis_height) * _MIN_LINE_FRACTION))
    lines = cv2.HoughLinesP(
        edges,
        1,
        np.pi / 180,
        threshold=_HOUGH_THRESHOLD,
        minLineLength=minimum_length,
        maxLineGap=_HOUGH_MAX_LINE_GAP,
    )
    if lines is None:
        return 0.0

    weighted: list[tuple[float, float]] = []
    for x1, y1, x2, y2 in np.asarray(lines).reshape(-1, 4):
        dx = float(x2 - x1)
        dy = float(y2 - y1)
        if dx == 0.0 and dy == 0.0:
            continue
        folded = _fold_angle(math.degrees(math.atan2(dy, dx)))
        length = math.hypot(dx, dy)
        if length >= minimum_length:
            weighted.append((folded, length))
    if not weighted:
        return 0.0

    buckets: defaultdict[int, float] = defaultdict(float)
    for angle, length in weighted:
        buckets[round(angle)] += length
    if not buckets:
        return 0.0
    centre = max(buckets, key=buckets.get)

    nearby = [(angle, length) for angle, length in weighted if abs(angle - centre) <= _CLUSTER_DEGREES]
    if not nearby:
        return 0.0
    total = sum(length for _, length in nearby)
    nearby.sort(key=lambda item: item[0])
    accumulated = 0.0
    for angle, length in nearby:
        accumulated += length
        if accumulated >= total / 2.0:
            return round(angle, 2)
    return round(nearby[-1][0], 2)


def correct_skew(image: np.ndarray, estimated_skew: float) -> np.ndarray:
    """Rotate the drawing to undo an estimated skew.

    ``estimated_skew`` is the angle reported by estimate_skew_degrees /
    assess_skew (the apparent rotation of the drawing's lines). Rotating by
    the opposite angle restores near-axis alignment.

    Raises ValueError for non-finite angles or magnitudes above
    MAX_CORRECTION_DEGREES: a large skew means the scan itself is unreliable
    and silently rotating it would misrepresent the drawing.
    """
    if not isinstance(image, np.ndarray) or image.size == 0:
        raise ValueError("The image is empty or invalid.")
    if image.ndim not in (2, 3) or (image.ndim == 3 and image.shape[2] not in (3, 4)):
        raise ValueError("Expected a grayscale, BGR, or BGRA image.")
    if not math.isfinite(estimated_skew):
        raise ValueError("The skew angle must be finite.")
    if abs(estimated_skew) > MAX_CORRECTION_DEGREES:
        raise ValueError(
            f"The estimated skew ({estimated_skew:.2f}°) exceeds the "
            f"{MAX_CORRECTION_DEGREES:g}° correction limit. Re-scan or crop the drawing."
        )
    if estimated_skew == 0.0:
        return image

    height, width = image.shape[:2]
    centre = (width / 2.0, height / 2.0)
    # estimate_skew_degrees reports the apparent rotation; undo it by rotating
    # the opposite way. Expand the destination to retain all transformed corners.
    matrix = cv2.getRotationMatrix2D(centre, estimated_skew, 1.0)
    corners = np.array(
        [[0, 0, 1], [width, 0, 1], [width, height, 1], [0, height, 1]],
        dtype=np.float64,
    )
    transformed = corners @ matrix.T
    minimum = np.floor(transformed.min(axis=0))
    maximum = np.ceil(transformed.max(axis=0))
    output_width, output_height = (maximum - minimum).astype(int)
    if output_width < 1 or output_height < 1:
        raise ValueError("The corrected image dimensions are invalid.")
    if int(output_width) * int(output_height) > _MAX_CORRECTED_PIXELS:
        raise ValueError(
            "The corrected image would exceed Planline's 25-megapixel limit. "
            "Crop or downscale the source scan before correcting its skew."
        )
    matrix[0, 2] -= minimum[0]
    matrix[1, 2] -= minimum[1]
    border_value = tuple([255] * image.shape[2]) if image.ndim == 3 else 255
    rotated = cv2.warpAffine(
        image,
        matrix,
        (int(output_width), int(output_height)),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=border_value,
    )
    return rotated


def assess_skew(image: np.ndarray) -> dict[str, Any]:
    """Report the estimated skew, the correction bound and the decision.

    The result is a proposal for a human reviewer, never an applied change.
    """
    angle = estimate_skew_degrees(image)
    within_limit = math.isfinite(angle) and abs(angle) <= MAX_CORRECTION_DEGREES
    if angle == 0.0:
        reason = "No reliable near-axis skew was detected."
    elif not within_limit:
        reason = (
            f"The estimated skew exceeds the {MAX_CORRECTION_DEGREES:g}° "
            "safe correction limit; re-scan or crop the source."
        )
    else:
        reason = "A conservative rotation correction is available for review."
    return {
        "skew_degrees": angle,
        "correction_available": within_limit and angle != 0.0,
        "correction_limit_degrees": MAX_CORRECTION_DEGREES,
        "reason": reason,
        "note": (
            "Skew is estimated from dominant line direction and is unverified; "
            "any correction must be reviewed before measurement or export. "
            "Perspective and page-warp distortion are not corrected."
        ),
    }