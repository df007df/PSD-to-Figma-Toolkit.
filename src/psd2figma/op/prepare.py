#!/usr/bin/env python3
"""Prepare OpenPencil data from the patched toolkit's project.json."""

import argparse
import collections
import hashlib
import json
import math
import subprocess
from pathlib import Path
from PIL import Image
from .arc import fit_arc_guide


def inventory():
    try:
        result = subprocess.run(
            ["fc-list", "--format", "%{postscriptname}\t%{family}\t%{style}\t%{file}\n"],
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    found = {}
    for line in result.stdout.splitlines():
        fields = line.split("\t")
        if len(fields) == 4:
            for name in fields[0].split(","):
                found.setdefault(
                    name,
                    {
                        "family": fields[1].split(",")[0],
                        "style": fields[2].split(",")[0],
                        "fontFile": fields[3],
                    },
                )
    return found


def digest_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def select_font(name, found, default, font_map):
    """Use a user's explicit PostScript mapping before automatic fallback."""
    actual = found.get(name) if found else None
    if actual:
        return actual, False
    mapping = font_map.get(name) if name else None
    if isinstance(mapping, list):
        mapping = mapping[0] if mapping else None
    if isinstance(mapping, dict) and mapping.get("family") and mapping.get("style"):
        return {
            "family": mapping["family"],
            "style": mapping["style"],
            "fontFile": mapping.get("fontFile"),
        }, True
    return default, True


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Convert patched toolkit data to OpenPencil adapter metadata"
    )
    parser.add_argument("--psd", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--prepared", type=Path, help="Already prepared patched-toolkit project")
    parser.add_argument("--font-map", type=Path, help="PostScript font substitutions as JSON")
    parser.add_argument("--include-clipping-sources", action="store_true")
    parser.add_argument("--fallback-family", default="Heiti SC")
    parser.add_argument("--fallback-style", default="Medium")
    parser.add_argument("--secondary-family", default="WenQuanYi Zen Hei")
    parser.add_argument("--secondary-style", default="Regular")
    parser.add_argument("--fallback-font", type=Path)
    parser.add_argument("--secondary-font", type=Path)
    parser.add_argument(
        "--fonttools-python", help="Python with fontTools for checking fallback glyph coverage"
    )
    parser.add_argument(
        "--experimental-arc",
        action="store_true",
        help="Approximate simple arc text; OpenPencil edits may not survive save",
    )
    a = parser.parse_args(argv)
    src = a.psd.resolve()
    out = a.output.resolve()
    if not src.is_file():
        parser.error("PSD file not found")
    if out.exists() and any(out.iterdir()):
        parser.error("output directory must be empty")
    if out == src.parent:
        parser.error("output cannot be the PSD parent directory")
    out.mkdir(parents=True, exist_ok=True)
    if a.prepared:
        prepared = a.prepared.resolve()
    else:
        from psd2figma.extractor import prepare_project

        prepared = out / "extracted"
        prepare_project(src, prepared, max_tile=4000, batch_size=40, include_clipping_sources=a.include_clipping_sources)
    project = json.loads((prepared / "project.json").read_text())
    if a.include_clipping_sources and not project.get("clippingSourcesCaptured"):
        raise ValueError("prepared project lacks clipping sources; re-extract with --include-clipping-sources")
    if a.font_map:
        project["fontMap"] = json.loads(a.font_map.read_text(encoding="utf-8"))
    if project.get("sourceSha256") is None:
        raise ValueError("project lacks source digest; rerun the patched toolkit extractor")
    if src.name != project["source"] or digest_file(src) != project["sourceSha256"]:
        raise ValueError("PSD does not match prepared project")
    if any("ancestorColorOverlays" not in r or "vectorStroke" not in r for r in project["layers"]):
        raise ValueError("project lacks patched-toolkit metadata")
    found = inventory()
    coverage = None
    if a.fonttools_python and a.fallback_font and a.secondary_font:
        code = "from fontTools.ttLib import TTFont;import sys,json;print(json.dumps([list(TTFont(p).getBestCmap()) for p in sys.argv[1:]]))"
        coverage = [
            set(x)
            for x in json.loads(
                subprocess.run(
                    [a.fonttools_python, "-c", code, str(a.fallback_font), str(a.secondary_font)],
                    capture_output=True,
                    text=True,
                    check=True,
                ).stdout
            )
        ]
    defaults = [
        {
            "family": a.fallback_family,
            "style": a.fallback_style,
            "fontFile": str(a.fallback_font.resolve()) if a.fallback_font else None,
        },
        {
            "family": a.secondary_family,
            "style": a.secondary_style,
            "fontFile": str(a.secondary_font.resolve()) if a.secondary_font else None,
        },
    ]
    texts = {}
    overlays = {}
    strokes = {}
    issues = list(project.get("warnings", []))
    counts = collections.Counter()
    (out / "overlay").mkdir()
    for r in project["layers"]:
        anc = r["ancestorColorOverlays"]
        supported = [
            x
            for x in anc
            if x["rgb"] is not None and x["opacity"] == 1 and x["blend"] == "BlendMode.NORMAL"
        ]
        for x in anc:
            if x not in supported:
                issues.append(
                    {
                        "code": "GROUP_COLOR_OVERLAY_UNSUPPORTED",
                        "sourceId": r["sourceId"],
                        "layer": r["name"],
                        "effect": x,
                    }
                )
        if r["kind"] in ("shape", "smartobject") and supported:
            color = tuple(round(x * 255) for x in supported[-1]["rgb"])
            im = Image.open(prepared / r["file"]).convert("RGBA")
            recolored = Image.new("RGBA", im.size, color + (0,))
            recolored.putalpha(im.getchannel("A"))
            dest = out / "overlay" / (hashlib.sha256(r["sourceId"].encode()).hexdigest() + ".png")
            recolored.save(dest)
            overlays[r["sourceId"]] = str(dest.relative_to(out))
        stroke = r["vectorStroke"]
        if (
            stroke
            and stroke["enabled"]
            and stroke["originType"] == 5
            and stroke["bounds"]
            and stroke["rgb"]
            and stroke["dashUnits"]
        ):
            b = stroke["bounds"]
            w = b[2] - b[0]
            h = b[3] - b[1]
            if h > 0 and 0.95 <= w / h <= 1.05:
                strokes[r["sourceId"]] = {
                    "bounds": b,
                    "color": stroke["rgb"],
                    "opacity": stroke["opacity"],
                    "width": stroke["width"],
                    "dash": [n * stroke["width"] for n in stroke["dashUnits"]],
                }
        original = r.get("text")
        if not original:
            continue
        text = original["contents"]
        chars = {ord(c) for c in text if c not in "\n\r\t"}
        secondary = bool(coverage and chars - coverage[0])
        default = defaults[1 if secondary else 0]
        runs = []
        for s in original["runs"]:
            name = s["fontPostScript"]
            selected, substituted = select_font(name, found, default, project.get("fontMap", {}))
            encoded = text.encode("utf-16-le")
            run_text = encoded[s["start"] * 2 : s["end"] * 2].decode("utf-16-le", errors="replace")
            run_chars = {ord(c) for c in run_text if c not in "\n\r\t"}
            if coverage is not None and selected == default:
                missing = run_chars - coverage[1 if secondary else 0]
                if missing:
                    issues.append(
                        {
                            "code": "GLYPH_UNAVAILABLE",
                            "layer": r["name"],
                            "sourceId": r["sourceId"],
                            "runStart": s["start"],
                            "characters": "".join(map(chr, sorted(missing))),
                        }
                    )
            else:
                issues.append(
                    {
                        "code": "FONT_GLYPH_COVERAGE_UNVERIFIED",
                        "layer": r["name"],
                        "sourceId": r["sourceId"],
                        "runStart": s["start"],
                        "usedFamily": selected["family"],
                        "usedStyle": selected["style"],
                    }
                )
            run = {
                "start": s["start"],
                "length": s["end"] - s["start"],
                "sourceFont": name,
                "usedFamily": selected["family"],
                "usedStyle": selected["style"],
                "fontFile": selected["fontFile"],
                "substituted": substituted,
                "size": s["fontSize"],
                "tracking": s["tracking"],
                "leading": s.get("leading"),
                "autoLeading": s.get("autoLeading", False),
                "color": [s.get("colorAlpha", 1), *s["color"]],
                "fontCaps": s.get("fontCaps", 0),
                "fauxBold": s.get("fauxBold", False),
                "fauxItalic": s.get("fauxItalic", False),
                "horizontalScale": s.get("horizontalScale", 1),
            }
            runs.append(run)
            counts[name or "<unknown>"] += 1
            if substituted:
                issues.append(
                    {
                        "code": "FONT_SUBSTITUTED"
                        if found is not None
                        else "FONT_MATCH_UNVERIFIED",
                        "layer": r["name"],
                        "sourceId": r["sourceId"],
                        "runStart": run["start"],
                        "sourceFont": name,
                        "usedFamily": selected["family"],
                        "usedStyle": selected["style"],
                    }
                )
        tr = original.get("transform") or [1, 0, 0, 1, 0, 0]
        warp = original.get("warp")
        rot = math.degrees(math.atan2(tr[1], tr[0]))
        warp_value = warp.get("value", 0) if warp else 0
        if abs(warp_value) > 1e-6:
            issues.append(
                {
                    "code": "TEXT_WARP_UNSUPPORTED",
                    "sourceId": r["sourceId"],
                    "layer": r["name"],
                    "warp": warp,
                }
            )
        if abs(rot) > 1e-6:
            issues.append(
                {
                    "code": "TEXT_ROTATION_UNSUPPORTED",
                    "sourceId": r["sourceId"],
                    "layer": r["name"],
                    "degrees": rot,
                }
            )
        alignment = {"LEFT": 0, "RIGHT": 1, "CENTER": 2, "JUSTIFIED": 3}.get(
            original["alignment"], 0
        )
        layout = original.get("layout") or {}
        text_box = None
        if layout.get("shapeType") == "BOX" and layout.get("boxBounds"):
            left, top, right, bottom = layout["boxBounds"]
            if (
                abs(tr[1]) < 1e-8
                and abs(tr[2]) < 1e-8
                and tr[0] > 0
                and tr[3] > 0
                and right > left
                and bottom > top
            ):
                text_box = [
                    tr[4] + tr[0] * left,
                    tr[5] + tr[3] * top,
                    tr[0] * (right - left),
                    tr[3] * (bottom - top),
                ]
            else:
                issues.append(
                    {
                        "code": "TEXT_BOX_TRANSFORM_UNSUPPORTED",
                        "sourceId": r["sourceId"],
                        "layer": r["name"],
                    }
                )
        guide = None
        # Keep unsupported warp types as warnings. Only uniform, single-line arc
        # text is safe to approximate with one editable OpenPencil path.
        uniform = bool(runs) and all(
            all(
                s[k] == runs[0][k]
                for k in (
                    "usedFamily",
                    "usedStyle",
                    "fontFile",
                    "size",
                    "tracking",
                    "color",
                    "fontCaps",
                    "fauxBold",
                    "fauxItalic",
                    "horizontalScale",
                )
            )
            for s in runs
        )
        if (
            a.experimental_arc
            and warp
            and warp.get("style") == "warpArc"
            and warp.get("orientation") == "Hrzn"
            and not warp.get("perspective")
            and not warp.get("perspectiveOther")
            and "\n" not in text
            and uniform
            and runs[0]["fontFile"]
            and not runs[0]["fauxBold"]
            and not runs[0]["fauxItalic"]
            and abs(runs[0]["horizontalScale"] - 1) < 1e-6
        ):
            font_size = runs[0]["size"] * math.hypot(tr[1], tr[3])
            guide = fit_arc_guide(prepared / r["file"], r["layerBounds"], tr, font_size)
        texts[str(r["originalIndex"])] = {
            "text": text,
            "transform": tr,
            "bounds": r["layerBounds"],
            "alignment": alignment,
            "runs": runs,
            "ancestorColorOverlays": anc,
            "warp": warp,
            "rotationDegrees": rot,
            "arcGuide": guide,
            "textBox": text_box,
        }
    labels = {}
    for t in project["layers"]:
        if not t.get("text"):
            continue
        x, y, X, Y = t["bounds"]
        candidates = []
        for s in project["layers"]:
            if (
                s["sourceId"] not in overlays
                or s["kind"] != "shape"
                or t["parentKey"] != s["parentKey"]
            ):
                continue
            sx, sy, sX, sY = s["bounds"]
            w = sX - sx
            h = sY - sy
            if (
                sx <= x
                and sy <= y
                and X <= sX
                and Y <= sY
                and 0 < w <= 600
                and 0 < h <= 120
                and w / h >= 2
                and (X - x) / w >= 0.45
                and (Y - y) / h >= 0.3
            ):
                candidates.append(s)
        if len(candidates) == 1:
            labels[t["sourceId"]] = {
                "bounds": candidates[0]["bounds"],
                "shape": candidates[0]["name"],
            }
    meta = {
        "includeClippingSources": a.include_clipping_sources,
        "schemaVersion": 1,
        "source": {
            "name": src.name,
            "sizeBytes": src.stat().st_size,
            "sha256": project["sourceSha256"],
        },
        "preparedPath": str(prepared),
        "canvas": project["canvas"],
        "text": texts,
        "overlays": overlays,
        "ellipseStrokes": strokes,
        "centerLabels": labels,
        "fontDefaults": defaults,
        "fontCoverageChecked": coverage is not None
        and not any(issue["code"] == "FONT_GLYPH_COVERAGE_UNVERIFIED" for issue in issues),
        "issues": issues,
        "fontRuns": dict(counts),
    }
    (out / "metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))
    (out / "issues.json").write_text(json.dumps(issues, ensure_ascii=False, indent=2))
    print(
        json.dumps(
            {
                "prepared": str(prepared),
                "texts": len(texts),
                "issues": len(issues),
                "overlays": len(overlays),
                "ellipseStrokes": len(strokes),
                "labels": len(labels),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
