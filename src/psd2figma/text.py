from __future__ import annotations

from collections.abc import Mapping, Sequence
from numbers import Integral, Real
from typing import Any


JUSTIFICATION = {0: "LEFT", 1: "RIGHT", 2: "CENTER", 3: "JUSTIFIED"}


def _plain(value: Any) -> Any:
    if isinstance(value, Mapping) or hasattr(value, "items"):
        return {str(key): _plain(item) for key, item in value.items()}
    if (
        isinstance(value, Sequence)
        or (
            hasattr(value, "__iter__")
            and not isinstance(value, (str, bytes, bytearray))
            and not hasattr(value, "items")
        )
    ):
        return [_plain(item) for item in value]
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, Integral):
        return int(value)
    if isinstance(value, Real):
        return float(value)
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    # psd-tools uses JSON-incompatible scalar wrappers such as String.
    return str(value)


def _color(style: dict[str, Any]) -> list[float]:
    values = style.get("FillColor", {}).get("Values", [1.0, 0.0, 0.0, 0.0])
    values = [float(item) for item in values]
    if len(values) >= 4:
        return [max(0.0, min(1.0, item)) for item in values[1:4]]
    return [0.0, 0.0, 0.0]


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
        length = int(run_lengths[index]) if index < len(run_lengths) else len(contents) - offset
        end = min(len(contents), offset + max(0, length))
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
                "tracking": float(style.get("Tracking", 0.0)),
                "horizontalScale": float(style.get("HorizontalScale", 1.0)),
                "color": _color(style),
                "fauxBold": bool(style.get("FauxBold", False)),
                "fauxItalic": bool(style.get("FauxItalic", False)),
            }
        )
        offset = end

    if not runs:
        runs.append(
            {
                "start": 0,
                "end": len(contents),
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

    return {
        "contents": contents,
        "alignment": JUSTIFICATION.get(int(paragraph.get("Justification", 0) or 0), "LEFT"),
        "runs": runs,
    }
