from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageChops


def reconstruct(project_root: Path) -> Image.Image:
    project = json.loads((project_root / "project.json").read_text(encoding="utf-8"))
    canvas = Image.new(
        "RGBA",
        (int(project["canvas"]["width"]), int(project["canvas"]["height"])),
        (0, 0, 0, 0),
    )
    for record in project["layers"]:
        image = Image.open(project_root / record["file"]).convert("RGBA")
        left, top, _, _ = record["bounds"]
        canvas.alpha_composite(image, (int(left), int(top)))
    return canvas


def verify(project_root: Path, reference: Path | None = None) -> dict[str, Any]:
    image = reconstruct(project_root)
    image.save(project_root / "reconstructed.png", "PNG", optimize=True)
    result: dict[str, Any] = {"reconstructed": "reconstructed.png"}
    if reference:
        expected = Image.open(reference).convert("RGBA")
        if expected.size != image.size:
            raise ValueError(f"Size mismatch: reference={expected.size}, reconstructed={image.size}")
        a = np.asarray(expected, dtype=np.float32)
        b = np.asarray(image, dtype=np.float32)
        delta = a - b
        result.update(
            {
                "mae": float(np.mean(np.abs(delta))),
                "rmse": float(math.sqrt(float(np.mean(delta * delta)))),
                "maxError": float(np.max(np.abs(delta))),
            }
        )
        diff = ImageChops.difference(expected, image)
        diff.save(project_root / "difference.png", "PNG", optimize=True)
        result["difference"] = "difference.png"
    (project_root / "verification.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return result

