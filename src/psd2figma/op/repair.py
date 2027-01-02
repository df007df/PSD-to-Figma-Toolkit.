"""Experimental recovery for toolkit arc text after the OP save issue."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path


def repair_fig(
    source: Path,
    output: Path,
    op_root: Path,
    font_file: Path,
    font_family: str,
    font_style: str,
    *,
    bun: str = "bun",
) -> dict:
    source = source.resolve()
    output = Path(os.path.abspath(output))
    op_root = op_root.resolve()
    font_file = font_file.resolve()
    if not source.is_file():
        raise FileNotFoundError(source)
    if not font_file.is_file():
        raise FileNotFoundError(font_file)
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Refusing to overwrite output: {output}")
    if output.suffix.lower() != ".fig":
        raise ValueError("Output filename must end in .fig")
    if not output.parent.is_dir():
        raise FileNotFoundError(output.parent)
    binary = shutil.which(bun)
    if not binary:
        raise FileNotFoundError(f"Bun executable not found: {bun}")
    script = Path(__file__).with_name("repair.ts")
    result = subprocess.run(
        [
            binary,
            str(script),
            "--op-root",
            str(op_root),
            "--input",
            str(source),
            "--output",
            str(output),
            "--font-file",
            str(font_file),
            "--font-family",
            font_family,
            "--font-style",
            font_style,
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise RuntimeError(f"Experimental path repair failed: {result.stderr.strip()}")
    return json.loads(result.stdout.strip().splitlines()[-1])
