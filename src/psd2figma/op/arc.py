"""Estimate an editable arc-text guide from a PSD text layer's alpha and transform.

This is an approximation for simple horizontal warpArc text, not a general Photoshop warp.
The alpha is used only for geometric fitting; exported glyphs come from a local font.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image


def fit_arc_guide(
    image_path: Path, bounds: list[int], transform: list[float], font_size: float
) -> dict | None:
    a, b, c, d = transform[:4]
    sx, sy = math.hypot(a, b), math.hypot(c, d)
    if sx <= 0 or sy <= 0 or abs(a * c + b * d) > 1e-3 * sx * sy or a * d - b * c <= 0:
        return None
    if abs(sx - sy) > 0.01 * max(sx, sy) or font_size <= 0:
        return None
    image = Image.open(image_path).convert("RGBA")
    if image.size != (bounds[2] - bounds[0], bounds[3] - bounds[1]):
        return None
    alpha = np.asarray(image.getchannel("A"))
    y, x = np.nonzero(alpha > 32)
    if len(x) < 25:
        return None
    # Keep memory bounded when an imported text layer is unusually large.
    if len(x) > 100_000:
        step = math.ceil(len(x) / 100_000)
        x, y = x[::step], y[::step]
    theta = math.atan2(b, a)
    co = math.cos(theta)
    si = math.sin(theta)
    cx, cy = image.width / 2, image.height / 2
    u = co * (x - cx) + si * (y - cy)
    v = -si * (x - cx) + co * (y - cy)
    low, high = float(u.min()), float(u.max())
    if high - low < font_size:
        return None
    weights = np.sqrt(alpha[y, x] / 255.0)
    try:
        coeff = np.polyfit(u, v, 2, w=weights)
    except np.linalg.LinAlgError:
        return None
    length = high - low

    # PSD raster silhouettes contain ink, not baselines. The normal offset is an
    # approximation for CJK/Latin text and must be verified with actual fonts.
    def curve(t: float) -> float:
        return float(np.polyval(coeff, t)) + font_size * 0.35

    def derivative(t: float) -> float:
        return float(2 * coeff[0] * t + coeff[1])

    pts = [
        (low, curve(low)),
        (low + length / 3, curve(low) + derivative(low) * length / 3),
        (high - length / 3, curve(high) - derivative(high) * length / 3),
        (high, curve(high)),
    ]
    pad = math.ceil(font_size * 1.5)
    left, top = bounds[0] - pad, bounds[1] - pad
    width, height = image.width + 2 * pad, image.height + 2 * pad

    def point(pt):
        px, py = pt
        return {"x": co * px - si * py + cx + pad, "y": si * px + co * py + cy + pad}

    p0, p1, p2, p3 = [point(p) for p in pts]
    return {
        "x": left,
        "y": top,
        "width": width,
        "height": height,
        "network": {
            "vertices": [p0, p3],
            "segments": [
                {
                    "start": 0,
                    "end": 1,
                    "tangentStart": {"x": p1["x"] - p0["x"], "y": p1["y"] - p0["y"]},
                    "tangentEnd": {"x": p2["x"] - p3["x"], "y": p2["y"] - p3["y"]},
                }
            ],
            "regions": [],
        },
        "normalizedSize": {"x": width, "y": height},
        "tValue": 0,
        "forward": True,
        "fit": {"method": "alpha-quadratic", "pixelCount": len(x), "fontSize": font_size},
    }
