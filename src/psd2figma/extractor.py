from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from psd_tools import PSDImage
from psd_tools.api.layers import AdjustmentLayer

from .metadata import ancestor_color_overlays, vector_stroke
from .text import extract_text


def safe_name(value: str, limit: int = 72) -> str:
    value = re.sub(r'[:/\\*?"<>|\x00-\x1f]', "_", value).strip()
    return (value or "unnamed")[:limit]


def visible_in_tree(layer: Any) -> bool:
    node = layer
    while node is not None and getattr(node, "parent", None) is not None:
        if not bool(getattr(node, "visible", True)):
            return False
        node = node.parent
    return True


def bounds_of(layer: Any) -> list[int]:
    return [int(round(float(value))) for value in layer.bbox]


def adjustment_compositor_support(kind: str) -> bool | None:
    """Whether installed psd-tools registers a handler, not whether it was applied."""
    try:
        from psd_tools.composite.adjustments import ADJUSTMENT_FUNC
    except ImportError:
        return None
    return kind in ADJUSTMENT_FUNC


def prepare_project(
    source: Path,
    output: Path,
    *,
    max_tile: int = 4000,
    batch_size: int = 40,
    font_map_path: Path | None = None,
    save_composite: bool = False,
    include_clipping_sources: bool = False,
) -> dict[str, Any]:
    if max_tile < 1 or max_tile > 4096:
        raise ValueError("max_tile must be between 1 and 4096")
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    if not source.is_file():
        raise FileNotFoundError(source)
    digest = hashlib.sha256()
    with source.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    source_sha256 = digest.hexdigest()
    output.mkdir(parents=True, exist_ok=True)
    assets_dir = output / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    psd = PSDImage.open(source)
    groups: list[dict[str, Any]] = []
    layers: list[dict[str, Any]] = []
    clipping_sources: list[dict[str, Any]] = []
    errors: list[str] = []
    warnings: list[dict[str, Any]] = []
    flat_index = 0

    def walk(container: Any, parent_key: str | None, key_prefix: list[str]) -> None:
        nonlocal flat_index
        for position, layer in enumerate(container):
            key_part = f"{position}:{layer.name}"
            key_path = key_prefix + [key_part]
            if layer.is_group():
                if visible_in_tree(layer):
                    left, top, right, bottom = bounds_of(layer)
                    if right > left and bottom > top:
                        key = "/".join(key_path)
                        groups.append(
                            {
                                "key": key,
                                "name": layer.name,
                                "parentKey": parent_key,
                                "bounds": [left, top, right, bottom],
                                "depth": len(key_path),
                            }
                        )
                        walk(layer, key, key_path)
                        continue
                walk(layer, parent_key, key_path)
                continue

            index = flat_index
            flat_index += 1
            if not visible_in_tree(layer):
                continue
            adjustment = isinstance(layer, AdjustmentLayer)
            details = {"sourceId": f"layer:{index}", "layer": layer.name,
                       "kind": str(getattr(layer, "kind", "unknown")), "parentKey": parent_key}
            if adjustment:
                warnings.append({"code": "ADJUSTMENT_LAYER_UNSUPPORTED", **details,
                                 "clipped": bool(getattr(layer, "clipping", False)),
                                 "compositorHasHandler": adjustment_compositor_support(details["kind"])})
            left, top, right, bottom = bounds_of(layer)
            if right <= left or bottom <= top:
                if not adjustment:
                    warnings.append({"code": "VISIBLE_LAYER_EMPTY_BOUNDS", **details})
                continue
            try:
                image = layer.composite()
                if image is None:
                    if not adjustment:
                        warnings.append({"code": "VISIBLE_LAYER_NO_COMPOSITE", **details})
                    continue
                image = image.convert("RGBA")
                if image.getchannel("A").getbbox() is None:
                    if not adjustment:
                        code = "CLIPPING_LAYER_NOT_EXPORTED_SEPARATELY" if getattr(layer, "clipping", False) else "VISIBLE_LAYER_TRANSPARENT"
                        warnings.append({"code": code, **details})
                        if include_clipping_sources and getattr(layer, "clipping", False) and str(getattr(layer, "kind", "")) in ("pixel", "smartobject"):
                            raw = layer.topil()
                            if raw is not None and raw.size == (right - left, bottom - top):
                                raw = raw.convert("RGBA")
                                for y in range(0, raw.height, max_tile):
                                    for x in range(0, raw.width, max_tile):
                                        tile = raw.crop((x, y, min(x + max_tile, raw.width), min(y + max_tile, raw.height)))
                                        if tile.getchannel("A").getbbox() is None:
                                            continue
                                        filename = f"clip-source-{index:04d}-{x}-{y}.png"
                                        tile.save(assets_dir / filename, "PNG", optimize=True)
                                        clipping_sources.append({"sourceId": f"layer:{index}:source:{x}:{y}", "name": layer.name,
                                            "file": f"assets/{filename}", "bounds": [left+x, top+y, left+x+tile.width, top+y+tile.height]})
                    continue
                text = extract_text(layer) if str(getattr(layer, "kind", "")) == "type" else None
                # Metadata stays independent of the raster tile: consumers can choose
                # an editable representation or report an unsupported effect.
                ancestor_overlays = ancestor_color_overlays(layer)
                shape_stroke = vector_stroke(layer) if str(getattr(layer, "kind", "")) == "shape" else None
                tile_number = 0
                text_owner = f"layer:{index}:tile:0" if text else None
                for y in range(0, image.height, max_tile):
                    for x in range(0, image.width, max_tile):
                        tile = image.crop((x, y, min(x + max_tile, image.width), min(y + max_tile, image.height)))
                        if tile.getchannel("A").getbbox() is None:
                            continue
                        filename = f"layer-{index:04d}-{safe_name(layer.name)}"
                        if image.width > max_tile or image.height > max_tile:
                            filename += f"-tile-{tile_number:02d}"
                        filename += ".png"
                        tile.save(assets_dir / filename, "PNG", optimize=True)
                        record = {
                            "sourceId": f"layer:{index}:tile:{tile_number}",
                            "originalIndex": index,
                            "name": layer.name if tile_number == 0 else f"{layer.name} · tile {tile_number + 1}",
                            "parentKey": parent_key,
                            "file": f"assets/{filename}",
                            "bounds": [left + x, top + y, left + x + tile.width, top + y + tile.height],
                            "layerBounds": [left, top, right, bottom],
                            "kind": str(getattr(layer, "kind", "pixel")),
                            "opacity": int(getattr(layer, "opacity", 255)) / 255,
                            "blendMode": str(getattr(layer, "blend_mode", "normal")),
                            "text": text if tile_number == 0 else None,
                            "textOwnerSourceId": text_owner,
                            "ancestorColorOverlays": ancestor_overlays,
                            "vectorStroke": shape_stroke,
                        }
                        layers.append(record)
                        tile_number += 1
            except Exception as exc:  # pragma: no cover - depends on PSD feature support.
                errors.append(f"{index}:{layer.name}:{type(exc).__name__}:{exc}")

    walk(psd, None, [])

    # Photoshop group bounds can be expanded by masks/effects. Recompute each
    # group from the exported visible descendants so Figma groups stay editable.
    group_by_key = {item["key"]: item for item in groups}
    actual_bounds: dict[str, list[int]] = {}
    for record in layers:
        key = record["parentKey"]
        child_bounds = record["layerBounds"]
        while key:
            current = actual_bounds.get(key)
            if current is None:
                actual_bounds[key] = list(child_bounds)
            else:
                current[0] = min(current[0], child_bounds[0])
                current[1] = min(current[1], child_bounds[1])
                current[2] = max(current[2], child_bounds[2])
                current[3] = max(current[3], child_bounds[3])
            key = group_by_key[key]["parentKey"]
    groups = [item for item in groups if item["key"] in actual_bounds]
    for item in groups:
        item["bounds"] = actual_bounds[item["key"]]
    font_map: dict[str, Any] = {}
    if font_map_path:
        font_map = json.loads(font_map_path.read_text(encoding="utf-8"))

    project = {
        "schemaVersion": 1,
        "source": source.name,
        "sourceSha256": source_sha256,
        "pageName": f"{source.stem} · PSD import",
        "rootName": f"{source.stem} · {psd.width}×{psd.height}",
        "canvas": {"width": psd.width, "height": psd.height},
        "groups": sorted(groups, key=lambda item: item["depth"]),
        "layers": layers,
        "clippingSources": clipping_sources,
        "clippingSourcesCaptured": include_clipping_sources,
        "fontMap": font_map,
        "stats": {
            "leafLayersSeen": flat_index,
            "groups": len(groups),
            "preparedLayers": len(layers),
            "editableTextCandidates": sum(1 for item in layers if item.get("text")),
            "errors": len(errors),
            "warnings": len(warnings),
        },
        "errors": errors,
        "warnings": warnings,
    }
    (output / "project.json").write_text(
        json.dumps(project, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (output / "state.json").write_text(
        json.dumps(
            {"nextIndex": 0, "batchSize": batch_size, "complete": False},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    if save_composite:
        composite = psd.composite()
        if composite is not None:
            composite.convert("RGBA").save(output / "reference-composite.png", "PNG", optimize=True)
    return project
