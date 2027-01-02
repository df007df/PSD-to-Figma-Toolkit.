from __future__ import annotations

from collections.abc import Mapping, Sequence
from numbers import Integral, Real
from typing import Any

from psd_tools.constants import Tag

JUSTIFICATION = {0: "LEFT", 1: "RIGHT", 2: "CENTER", 3: "JUSTIFIED"}


def _plain(value: Any) -> Any:
    if isinstance(value, Mapping) or hasattr(value, "items"):
        return {str(_plain(key)): _plain(item) for key, item in value.items()}
    # psd-tools EngineData Property and String stringify with literal quotes.
    # Their value is the actual key/text; do not use str(wrapper).
    wrapped = getattr(value, "value", value)
    if wrapped is not value:
        return _plain(wrapped)
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, Integral):
        return int(value)
    if isinstance(value, Real):
        return float(value)
    if (
        isinstance(value, Sequence)
        or (
            hasattr(value, "__iter__")
            and not isinstance(value, (str, bytes, bytearray))
            and not hasattr(value, "items")
        )
    ):
        return [_plain(item) for item in value]
    # psd-tools uses JSON-incompatible scalar wrappers such as String.
    return str(value)


def _color(style: dict[str, Any]) -> list[float]:
    values = style.get("FillColor", {}).get("Values", [1.0, 0.0, 0.0, 0.0])
    values = [float(item) for item in values]
    if len(values) >= 4:
        return [max(0.0, min(1.0, item)) for item in values[1:4]]
    return [0.0, 0.0, 0.0]


def _text_boxes(layer: Any) -> dict[str, list[float] | None]:
    """Photoshop's untransformed text-space bounds, distinct from layer.bbox."""
    blocks = getattr(layer, "tagged_blocks", None)
    setting = blocks.get_data(Tag.TYPE_TOOL_OBJECT_SETTING) if blocks is not None else None
    data = getattr(setting, "text_data", {}) if setting else {}
    result: dict[str, list[float] | None] = {}
    for name, key in (("textBounds", b"bounds"), ("textBoundingBox", b"boundingBox")):
        box = data.get(key) if data else None
        keys = (b"Left", b"Top ", b"Rght", b"Btom")
        result[name] = [float(box[k]) for k in keys] if box and all(k in box for k in keys) else None
    return result


def _text_layout(engine: dict[str, Any]) -> dict[str, Any]:
    """Keep Photoshop's paragraph box in text coordinates when present."""
    shapes = engine.get("Rendered", {}).get("Shapes", {}).get("Children", [])
    if not shapes:
        return {"shapeType": "UNKNOWN", "boxBounds": None}
    shape = shapes[0]
    photoshop = shape.get("Cookie", {}).get("Photoshop", {})
    kind = photoshop.get("ShapeType", shape.get("ShapeType"))
    if kind == 0:
        return {"shapeType": "POINT", "boxBounds": None}
    bounds = photoshop.get("BoxBounds")
    if kind == 1 and isinstance(bounds, list) and len(bounds) == 4:
        return {"shapeType": "BOX", "boxBounds": [float(value) for value in bounds]}
    return {"shapeType": "UNKNOWN", "boxBounds": None}


def extract_text(layer: Any) -> dict[str, Any] | None:
    """Extract editable text data from a psd-tools TypeLayer.

    Photoshop stores typography in EngineData. This function keeps multiple
    style runs when available and gracefully falls back to a single run.
    """
    try:
        engine = _plain(layer.engine_dict)
        resources = _plain(layer.resource_dict)
    except Exception:
        return None

    contents = str(getattr(layer, "text", "") or engine.get("Editor", {}).get("Text", ""))
    contents = contents.replace("\r", "\n").rstrip("\n")
    if not contents:
        return None
    # Photoshop style-run lengths and the Figma plugin API use UTF-16 offsets.
    text_length = len(contents.encode("utf-16-le")) // 2

    fonts = resources.get("FontSet", [])
    style_run = engine.get("StyleRun", {})
    run_items = style_run.get("RunArray", [])
    run_lengths = style_run.get("RunLengthArray", [])
    paragraph_items = engine.get("ParagraphRun", {}).get("RunArray", [])
    paragraph = {}
    if paragraph_items:
        paragraph = paragraph_items[0].get("ParagraphSheet", {}).get("Properties", {})

    runs: list[dict[str, Any]] = []
    offset = 0
    for index, item in enumerate(run_items):
        style = item.get("StyleSheet", {}).get("StyleSheetData", {})
        length = int(run_lengths[index]) if index < len(run_lengths) else text_length - offset
        end = min(text_length, offset + max(0, length))
        font_index = int(style.get("Font", 0) or 0)
        font_name = None
        if 0 <= font_index < len(fonts):
            font_name = fonts[font_index].get("Name")
        runs.append(
            {
                "start": offset,
                "end": end,
                "fontPostScript": font_name,
                "fontSize": float(style.get("FontSize", 12.0)),
                "leading": float(style.get("Leading", 0.0)) or None,
                "autoLeading": bool(style.get("AutoLeading", False)),
                "tracking": float(style.get("Tracking", 0.0)),
                "horizontalScale": float(style.get("HorizontalScale", 1.0)),
                "color": _color(style),
                "colorAlpha": float(style.get("FillColor", {}).get("Values", [1.0])[0]),
                "fauxBold": bool(style.get("FauxBold", False)),
                "fauxItalic": bool(style.get("FauxItalic", False)),
                "fontCaps": int(style.get("FontCaps", 0) or 0),
            }
        )
        offset = end

    if not runs:
        runs.append(
            {
                "start": 0,
                "end": text_length,
                "fontPostScript": None,
                "fontSize": 12.0,
                "leading": None,
                "tracking": 0.0,
                "horizontalScale": 1.0,
                "color": [0.0, 0.0, 0.0],
                "fauxBold": False,
                "fauxItalic": False,
            }
        )

    transform = getattr(layer, "transform", None)
    warp = getattr(layer, "warp", None)
    warp_info = None
    if warp:
        style = warp.get(b"warpStyle")
        rotation = warp.get(b"warpRotate")
        warp_info = {
            "style": _plain(getattr(style, "enum", None)),
            "value": float(warp.get(b"warpValue", 0)),
            "perspective": float(warp.get(b"warpPerspective", 0)),
            "perspectiveOther": float(warp.get(b"warpPerspectiveOther", 0)),
            "orientation": _plain(getattr(rotation, "enum", None)),
        }
    return {
        "contents": contents,
        "alignment": JUSTIFICATION.get(int(paragraph.get("Justification", 0) or 0), "LEFT"),
        "runs": runs,
        "transform": [float(value) for value in transform] if transform else None,
        "warp": warp_info,
        "layout": _text_layout(engine),
        **_text_boxes(layer),
    }
