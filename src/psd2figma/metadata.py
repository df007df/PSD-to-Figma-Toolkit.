"""PSD metadata required by downstream adapters; no rendering is performed here."""
from __future__ import annotations

from typing import Any

from psd_tools.constants import Tag


def ancestor_color_overlays(layer: Any) -> list[dict[str, Any]]:
    overlays: list[dict[str, Any]] = []
    parent = getattr(layer, "parent", None)
    while parent is not None and hasattr(parent, "effects"):
        for effect in parent.effects:
            if not effect.enabled or effect.name != "ColorOverlay":
                continue
            color = effect.color
            keys = (b"Rd  ", b"Grn ", b"Bl  ")
            rgb = [float(color[key]) / 255 for key in keys] if all(key in color for key in keys) else None
            overlays.append({
                "group": parent.name,
                "rgb": rgb,
                "opacity": float(effect.opacity) / 100,
                "blend": str(effect.blend_mode),
            })
        parent = getattr(parent, "parent", None)
    return overlays


def vector_stroke(layer: Any) -> dict[str, Any] | None:
    stroke = getattr(layer, "stroke", None)
    if not stroke:
        return None
    data = stroke.low_level
    origination = layer.tagged_blocks.get_data(Tag.VECTOR_ORIGINATION_DATA)
    desc = origination.get(b"keyDescriptorList", []) if origination else []
    color = data.get(b"strokeStyleContent", {}).get(b"Clr ", {})
    keys = (b"Rd  ", b"Grn ", b"Bl  ")
    result = {
        "enabled": bool(data.get(b"strokeEnabled", False)),
        "width": float(data.get(b"strokeStyleLineWidth", 1)),
        "opacity": float(data.get(b"strokeStyleOpacity", 100)) / 100,
        "dashUnits": [float(value) for value in data.get(b"strokeStyleLineDashSet", [])],
        "rgb": [float(color[key]) / 255 for key in keys] if all(key in color for key in keys) else None,
        "originType": int(desc[0].get(b"keyOriginType", 0)) if desc else None,
        "bounds": None,
    }
    if desc and b"keyOriginShapeBBox" in desc[0]:
        box = desc[0][b"keyOriginShapeBBox"]
        result["bounds"] = [float(box[key]) for key in (b"Left", b"Top ", b"Rght", b"Btom")]
    return result
