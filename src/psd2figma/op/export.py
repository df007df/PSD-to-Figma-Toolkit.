"""One-command PSD -> OpenPencil .fig export using the toolkit's extractor."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .prepare import main as prepare


def export_fig(
    source: Path,
    output: Path,
    work_dir: Path,
    op_root: Path,
    *,
    bun: str = "bun",
    prepared: Path | None = None,
    font_map: Path | None = None,
    fallback_family: str = "Heiti SC",
    fallback_style: str = "Medium",
    secondary_family: str = "WenQuanYi Zen Hei",
    secondary_style: str = "Regular",
    fallback_font: Path | None = None,
    secondary_font: Path | None = None,
    fonttools_python: str | None = None,
    experimental_arc: bool = False,
    include_clipping_sources: bool = False,
) -> dict[str, Any]:
    source, work_dir, op_root = (p.resolve() for p in (source, work_dir, op_root))
    output = Path(os.path.abspath(output))
    if not source.is_file():
        raise FileNotFoundError(source)
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Refusing to overwrite output: {output}")
    if output.suffix.lower() != ".fig":
        raise ValueError("Output filename must end in .fig")
    if not output.parent.is_dir():
        raise FileNotFoundError(f"Output directory does not exist: {output.parent}")
    if work_dir == source.parent:
        raise ValueError("Work directory cannot be the PSD parent directory")
    if work_dir.exists() and (not work_dir.is_dir() or any(work_dir.iterdir())):
        raise ValueError("Work directory must be empty")
    for path in ("packages/scene-graph/src/graph.ts", "packages/core/src/figma-api/images.ts", "packages/core/src/io/formats/fig/export/index.ts"):
        if not (op_root / path).is_file():
            raise FileNotFoundError(f"OpenPencil source is missing: {op_root / path}")
    bun_path = shutil.which(bun)
    if not bun_path:
        raise FileNotFoundError(f"Bun executable not found: {bun}")
    check = subprocess.run([bun_path, "-e", "new TextDecoder('macintosh')"], capture_output=True, text=True)
    if check.returncode:
        raise RuntimeError("Bun cannot decode macintosh-encoded font names; use a compatible Bun version before extracting the PSD")
    argv = ["--psd", str(source), "--output", str(work_dir), "--fallback-family", fallback_family, "--fallback-style", fallback_style, "--secondary-family", secondary_family, "--secondary-style", secondary_style]
    for option, value in (("--prepared", prepared), ("--font-map", font_map), ("--fallback-font", fallback_font), ("--secondary-font", secondary_font), ("--fonttools-python", fonttools_python)):
        if value is not None:
            argv.extend([option, str(value)])
    if experimental_arc:
        argv.append("--experimental-arc")
    if include_clipping_sources:
        argv.append("--include-clipping-sources")
    prepare(argv)
    script = Path(__file__).with_name("build.ts")
    result = subprocess.run([bun_path, str(script), "--op-root", str(op_root), "--work", str(work_dir), "--fig", str(output)], capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"OpenPencil .fig export failed: {result.stderr.strip()}")
    summary = json.loads(result.stdout.strip().splitlines()[-1])
    summary["issuesFile"] = str(work_dir / "issues.json")
    return summary
