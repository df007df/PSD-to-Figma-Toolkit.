from pathlib import Path

import pytest

from psd2figma.cli import parser
from psd2figma.op.export import export_fig


def test_export_fig_cli_exposes_one_command(tmp_path: Path) -> None:
    args = parser().parse_args(['export-fig', 'source.psd', '-o', 'out.fig', '--work-dir', 'work', '--op-root', 'op'])
    assert args.command == 'export-fig'
    assert args.output == Path('out.fig')


def test_export_refuses_to_overwrite_fig_before_preparing(tmp_path: Path) -> None:
    source = tmp_path / 'source.psd'
    output = tmp_path / 'output.fig'
    source.write_bytes(b'original source')
    output.write_bytes(b'existing fig')
    with pytest.raises(FileExistsError, match='Refusing to overwrite'):
        export_fig(source, output, tmp_path / 'work', tmp_path / 'op')
    assert output.read_bytes() == b'existing fig'
    assert not (tmp_path / 'work').exists()


def test_export_requires_empty_work_dir_before_preparing(tmp_path: Path) -> None:
    source = tmp_path / 'source.psd'
    source.write_bytes(b'source')
    work = tmp_path / 'work'
    work.mkdir()
    (work / 'keep').write_text('keep')
    with pytest.raises(ValueError, match='Work directory must be empty'):
        export_fig(source, tmp_path / 'output.fig', work, tmp_path / 'op')
    assert (work / 'keep').read_text() == 'keep'


def test_incompatible_bun_is_rejected_before_extracting(tmp_path: Path) -> None:
    source = tmp_path / 'source.psd'
    source.write_bytes(b'source')
    op = tmp_path / 'op'
    for rel in ('packages/scene-graph/src/graph.ts', 'packages/core/src/figma-api/images.ts', 'packages/core/src/io/formats/fig/export/index.ts'):
        path = op / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('')
    fake_bun = tmp_path / 'bun'
    fake_bun.write_text('#!/bin/sh\nexit 1\n')
    fake_bun.chmod(0o755)
    with pytest.raises(RuntimeError, match='before extracting'):
        export_fig(source, tmp_path / 'output.fig', tmp_path / 'work', op, bun=str(fake_bun))
    assert not (tmp_path / 'work').exists()


def test_repair_arc_exposes_separate_output_and_font_arguments() -> None:
    args = parser().parse_args(['repair-arc', 'source.fig', '-o', 'new.fig', '--op-root', 'op', '--font-file', 'font.ttf', '--font-family', 'Example', '--font-style', 'Regular'])
    assert args.command == 'repair-arc'
    assert args.source == Path('source.fig')
    assert args.font_family == 'Example'


def test_repair_refuses_to_replace_input(tmp_path: Path) -> None:
    from psd2figma.op.repair import repair_fig
    source = tmp_path / 'source.fig'
    font = tmp_path / 'font.ttf'
    source.write_bytes(b'original fig')
    font.write_bytes(b'font')
    with pytest.raises(FileExistsError, match='Refusing to overwrite'):
        repair_fig(source, source, tmp_path / 'op', font, 'Example', 'Regular')
    assert source.read_bytes() == b'original fig'
