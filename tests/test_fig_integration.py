"""Opt-in integration using a generated PSD and a real OpenPencil checkout.

The PSD image layers are real; the text metadata is synthetic because psd-tools
cannot author Photoshop type layers. No customer documents or fonts are needed.
"""
import json
import hashlib
import os
import subprocess
from pathlib import Path

import pytest
from PIL import Image
from psd_tools import PSDImage

from psd2figma.extractor import prepare_project
from psd2figma.op.export import export_fig


@pytest.mark.parametrize('point_text', [False, True])
@pytest.mark.skipif(not os.environ.get('PSD2FIGMA_OP_ROOT') or not os.environ.get('PSD2FIGMA_BUN'),
                    reason='Set PSD2FIGMA_OP_ROOT and PSD2FIGMA_BUN for real .fig round trip')
def test_real_fig_roundtrip_with_image_and_paragraph(tmp_path: Path, point_text: bool) -> None:
    op = Path(os.environ['PSD2FIGMA_OP_ROOT'])
    bun = os.environ['PSD2FIGMA_BUN']
    psd = PSDImage.new('RGBA', (160, 120), color=(0, 0, 0, 0))
    psd.create_pixel_layer(Image.new('RGBA', (36, 24), (230, 45, 50, 128)), name='image', top=12, left=9)
    psd.create_pixel_layer(Image.new('RGBA', (80, 35), (0, 0, 0, 255)), name='paragraph', top=50, left=10)
    source = tmp_path / 'generated.psd'
    psd.save(source)
    prepared = tmp_path / 'prepared'
    project = prepare_project(source, prepared)
    layer = next(x for x in project['layers'] if x['name'] == 'paragraph')
    layer['kind'] = 'type'
    contents = 'Two lines\nof editable text' if point_text else 'Two lines of editable text'
    layer['text'] = {
        'contents': contents, 'alignment': 'LEFT',
        'transform': [1, 0, 0, 1, 10, 50], 'warp': None,
        'layout': {'shapeType': 'POINT', 'boxBounds': None} if point_text else {'shapeType': 'BOX', 'boxBounds': [0, 0, 80, 35]},
        'runs': [{'start': 0, 'end': 26, 'fontPostScript': 'TestFont-Missing',
                  'fontSize': 14, 'tracking': 0, 'leading': 18, 'autoLeading': False,
                  'color': [0.2, 0.3, 0.4]}],
    }
    (prepared / 'project.json').write_text(json.dumps(project))
    output, work = tmp_path / 'output.fig', tmp_path / 'work'
    summary = export_fig(source, output, work, op, bun=bun, prepared=prepared)
    assert summary['text'] == 1 and summary['images'] == 1
    inspector = Path(__file__).with_name('fig_inspect.ts')
    out = subprocess.run([bun, str(inspector), str(op), str(output)], check=True,
                         capture_output=True, text=True)
    graph = json.loads(out.stdout.strip().splitlines()[-1])
    frame = next(x for x in graph['nodes'] if x['name'].endswith('160×120'))
    text = next(x for x in graph['nodes'] if x['name'] == 'paragraph')
    image = next(x for x in graph['nodes'] if x['name'] == 'image')
    assert (frame['width'], frame['height']) == (160, 120)
    assert text['type'] == 'TEXT' and text['text'] == contents
    assert text['width'] == 80 and text['textAutoResize'] == ('WIDTH_AND_HEIGHT' if point_text else 'HEIGHT')
    assert text['lineHeight'] == {'value': 18, 'unit': 'PIXELS'}
    assert text['parentId'] == frame['id'] and image['parentId'] == frame['id']
    assert graph['imageCount'] == 1 and image['fills'][0]['type'] == 'IMAGE'
    image_record = next(x for x in project['layers'] if x['name'] == 'image')
    image_bytes = (prepared / image_record['file']).read_bytes()
    assert hashlib.sha256(image_bytes).hexdigest() in graph['imageHashes']
    assert Image.open(prepared / image_record['file']).getchannel('A').getextrema() == (128, 128)
    assert any(x['code'] == 'FONT_SUBSTITUTED' for x in json.loads((work / 'issues.json').read_text()))
    assert graph['edited'] == {'text': contents + ' edited', 'width': 80,
                               'textAutoResize': 'WIDTH_AND_HEIGHT' if point_text else 'HEIGHT',
                               'lineHeight': {'value': 18, 'unit': 'PIXELS'}, 'imageCount': 1}
