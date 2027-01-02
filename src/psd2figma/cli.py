from __future__ import annotations

import argparse
import json
from pathlib import Path

from .extractor import prepare_project
from .server import serve
from .verify import verify


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="psd2figma", description="Prepare and serve PSD layers for Figma")
    commands = root.add_subparsers(dest="command", required=True)

    from .font_tool import CATALOG

    fonts = commands.add_parser("fonts", help="List or download curated open fonts")
    font_commands = fonts.add_subparsers(dest="font_command", required=True)
    font_commands.add_parser("list", help="List available fonts")
    font_download = font_commands.add_parser("download", help="Download one font and its license")
    font_download.add_argument("id", choices=CATALOG)

    prepare = commands.add_parser("prepare", help="Extract a PSD into an import project")
    prepare.add_argument("source", type=Path)
    prepare.add_argument("--output", "-o", type=Path, required=True)
    prepare.add_argument("--max-tile", type=int, default=4000)
    prepare.add_argument("--batch-size", type=int, default=40)
    prepare.add_argument("--font-map", type=Path)
    prepare.add_argument("--save-composite", action="store_true")
    prepare.add_argument("--include-clipping-sources", action="store_true", help="Save raw clipped pixels for recovery; clipping is not restored")

    fig = commands.add_parser("export-fig", help="Export a PSD directly as an OpenPencil .fig")
    fig.add_argument("source", type=Path)
    fig.add_argument("--output", "-o", type=Path, required=True)
    fig.add_argument("--work-dir", type=Path, required=True, help="Empty directory for assets and diagnostics")
    fig.add_argument("--op-root", type=Path, required=True, help="OpenPencil source checkout")
    fig.add_argument("--bun", default="bun", help="Bun executable")
    fig.add_argument("--prepared", type=Path, help="Reuse a project from this patched extractor")
    fig.add_argument("--font-map", type=Path, help="PostScript font substitutions as JSON")
    fig.add_argument("--fallback-family", default="Heiti SC")
    fig.add_argument("--fallback-style", default="Medium")
    fig.add_argument("--secondary-family", default="WenQuanYi Zen Hei")
    fig.add_argument("--secondary-style", default="Regular")
    fig.add_argument("--fallback-font", type=Path)
    fig.add_argument("--secondary-font", type=Path)
    fig.add_argument("--fonttools-python")
    fig.add_argument("--experimental-arc", action="store_true", help="Try editable arc approximation (experimental; see docs)")
    fig.add_argument("--include-clipping-sources", action="store_true", help="Include hidden raw clipped sources; clipping is not restored")

    repair = commands.add_parser("repair-arc", help="Experimental recovery of toolkit arc text after OP saves")
    repair.add_argument("source", type=Path)
    repair.add_argument("--output", "-o", type=Path, required=True)
    repair.add_argument("--op-root", type=Path, required=True)
    repair.add_argument("--font-file", type=Path, required=True)
    repair.add_argument("--font-family", required=True)
    repair.add_argument("--font-style", required=True)
    repair.add_argument("--bun", default="bun")

    server = commands.add_parser("serve", help="Start the local CORS project server")
    server.add_argument("project", type=Path)
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", type=int, default=8765)

    check = commands.add_parser("verify", help="Reconstruct exported layers and calculate pixel error")
    check.add_argument("project", type=Path)
    check.add_argument("--reference", type=Path)

    state = commands.add_parser("reset", help="Reset batch import state")
    state.add_argument("project", type=Path)
    return root


def main() -> None:
    args = parser().parse_args()
    if args.command == "fonts":
        from .font_tool import main as fonts_main

        fonts_main([args.font_command] + ([args.id] if args.font_command == "download" else []))
    elif args.command == "prepare":
        project = prepare_project(
            args.source,
            args.output,
            max_tile=args.max_tile,
            batch_size=args.batch_size,
            font_map_path=args.font_map,
            save_composite=args.save_composite,
            include_clipping_sources=args.include_clipping_sources,
        )
        print(json.dumps(project["stats"], ensure_ascii=False, indent=2))
    elif args.command == "export-fig":
        from .op.export import export_fig

        summary = export_fig(
            args.source, args.output, args.work_dir, args.op_root,
            bun=args.bun, prepared=args.prepared, font_map=args.font_map,
            fallback_family=args.fallback_family, fallback_style=args.fallback_style,
            secondary_family=args.secondary_family, secondary_style=args.secondary_style,
            fallback_font=args.fallback_font, secondary_font=args.secondary_font,
            fonttools_python=args.fonttools_python,
            experimental_arc=args.experimental_arc,
            include_clipping_sources=args.include_clipping_sources,
        )
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    elif args.command == "repair-arc":
        from .op.repair import repair_fig

        summary = repair_fig(args.source, args.output, args.op_root, args.font_file, args.font_family, args.font_style, bun=args.bun)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    elif args.command == "serve":
        serve(args.project, args.host, args.port)
    elif args.command == "verify":
        print(json.dumps(verify(args.project, args.reference), ensure_ascii=False, indent=2))
    elif args.command == "reset":
        project = json.loads((args.project / "project.json").read_text(encoding="utf-8"))
        state_path = args.project / "state.json"
        previous = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
        state = {
            "nextIndex": 0,
            "batchSize": int(previous.get("batchSize", 40)),
            "complete": False,
            "total": len(project["layers"]),
        }
        state_path.write_text(
            json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(state, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
