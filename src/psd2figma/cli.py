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

    prepare = commands.add_parser("prepare", help="Extract a PSD into an import project")
    prepare.add_argument("source", type=Path)
    prepare.add_argument("--output", "-o", type=Path, required=True)
    prepare.add_argument("--max-tile", type=int, default=4000)
    prepare.add_argument("--batch-size", type=int, default=40)
    prepare.add_argument("--font-map", type=Path)
    prepare.add_argument("--save-composite", action="store_true")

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
    if args.command == "prepare":
        project = prepare_project(
            args.source,
            args.output,
            max_tile=args.max_tile,
            batch_size=args.batch_size,
            font_map_path=args.font_map,
            save_composite=args.save_composite,
        )
        print(json.dumps(project["stats"], ensure_ascii=False, indent=2))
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
