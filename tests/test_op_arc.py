from pathlib import Path

from PIL import Image, ImageDraw

from psd2figma.cli import parser
from psd2figma.op.arc import fit_arc_guide


def test_fit_arc_guide_preserves_curvature(tmp_path: Path) -> None:
    image = Image.new('RGBA', (180, 100), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    points = [(x, int(25 + (x - 90) ** 2 / 400)) for x in range(10, 170)]
    draw.line(points, fill=(255, 255, 255, 255), width=5)
    path = tmp_path / 'arc.png'
    image.save(path)
    guide = fit_arc_guide(path, [50, 60, 230, 160], [1, 0, 0, 1, 0, 0], 20)
    assert guide is not None
    segment = guide['network']['segments'][0]
    assert segment['tangentStart']['y'] < 0
    assert segment['tangentEnd']['y'] < 0
    assert guide['width'] > 180


def test_fit_arc_guide_rejects_shear(tmp_path: Path) -> None:
    path = tmp_path / 'arc.png'
    Image.new('RGBA', (100, 50), (255, 255, 255, 255)).save(path)
    assert fit_arc_guide(path, [0, 0, 100, 50], [1, 0, .4, 1, 0, 0], 20) is None


def test_arc_is_opt_in() -> None:
    base = ['export-fig', 'input.psd', '-o', 'output.fig', '--work-dir', 'work', '--op-root', 'op']
    assert parser().parse_args(base).experimental_arc is False
    assert parser().parse_args(base + ['--experimental-arc']).experimental_arc is True
