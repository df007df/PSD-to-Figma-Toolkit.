from pathlib import Path

import pytest

from psd2figma.extractor import prepare_project, safe_name
from psd2figma.text import _plain


def test_safe_name_removes_forbidden_characters() -> None:
    assert safe_name('a/b:c*?"<>|') == "a_b_c______"


def test_prepare_rejects_invalid_tile_size(tmp_path: Path) -> None:
    source = tmp_path / "missing.psd"
    with pytest.raises(ValueError, match="max_tile"):
        prepare_project(source, tmp_path / "out", max_tile=5000)


def test_plain_converts_custom_psd_scalar() -> None:
    class PsdString:
        def __str__(self) -> str:
            return "字体名称"

    assert _plain({"font": PsdString()}) == {"font": "字体名称"}


def test_plain_accepts_duck_typed_psd_containers() -> None:
    class PsdDict:
        def items(self):
            return [("runs", PsdList())]

    class PsdList:
        def __iter__(self):
            return iter((1, 2))

    assert _plain(PsdDict()) == {"runs": [1, 2]}


def test_real_engine_data_wrappers_and_utf16_offsets() -> None:
    from psd_tools.psd.engine_data import Property, String
    from psd2figma.text import extract_text

    def wrapped(items):
        return {Property(key): value for key, value in items.items()}

    class Layer:
        text = "A😀B"
        transform = (1, 0, 0, 1, 4, 5)
        warp = None
        resource_dict = wrapped({"FontSet": [wrapped({"Name": String("Example-Regular")})]})
        engine_dict = wrapped({
            "StyleRun": wrapped({
                "RunArray": [
                    wrapped({"StyleSheet": wrapped({"StyleSheetData": wrapped({"Font": 0, "FontSize": 28, "FontCaps": 2})})}),
                    wrapped({"StyleSheet": wrapped({"StyleSheetData": wrapped({"Font": 0, "FontSize": 12})})}),
                ],
                "RunLengthArray": [3, 2],
            }),
        })

    result = extract_text(Layer())
    assert result is not None
    assert result["runs"][0]["fontPostScript"] == "Example-Regular"
    assert result["runs"][0]["fontSize"] == 28
    assert result["runs"][0]["fontCaps"] == 2
    assert [(run["start"], run["end"]) for run in result["runs"]] == [(0, 3), (3, 4)]
    assert result["transform"] == [1, 0, 0, 1, 4, 5]


def test_ancestor_color_overlay_reports_unsupported_blend() -> None:
    from types import SimpleNamespace
    from psd2figma.metadata import ancestor_color_overlays

    fx = SimpleNamespace(enabled=True, name="ColorOverlay", color={b"Rd  ": 255, b"Grn ": 128, b"Bl  ": 0}, opacity=50, blend_mode="multiply")
    parent = SimpleNamespace(name="label", effects=[fx], parent=None)
    assert ancestor_color_overlays(SimpleNamespace(parent=parent)) == [{
        "group": "label", "rgb": [1.0, 128 / 255, 0.0], "opacity": .5, "blend": "multiply",
    }]


def test_text_boxes_are_original_text_space() -> None:
    from types import SimpleNamespace
    from psd2figma.text import _text_boxes

    data = {b'boundingBox': {b'Left': -10.5, b'Top ': -4, b'Rght': 100, b'Btom': 30}}
    blocks = SimpleNamespace(get_data=lambda _tag: SimpleNamespace(text_data=data))
    assert _text_boxes(SimpleNamespace(tagged_blocks=blocks)) == {
        'textBounds': None, 'textBoundingBox': [-10.5, -4.0, 100.0, 30.0],
    }


def test_paragraph_layout_preserves_box_bounds() -> None:
    from psd2figma.text import _text_layout

    engine = {'Rendered': {'Shapes': {'Children': [{'ShapeType': 1, 'Cookie': {'Photoshop': {'ShapeType': 1, 'BoxBounds': [0, 0, 800, 200]}}}]}}}
    assert _text_layout(engine) == {'shapeType': 'BOX', 'boxBounds': [0.0, 0.0, 800.0, 200.0]}
    assert _text_layout({'Rendered': {'Shapes': {'Children': [{'ShapeType': 0}]}}}) == {'shapeType': 'POINT', 'boxBounds': None}
    assert _text_layout({}) == {'shapeType': 'UNKNOWN', 'boxBounds': None}


def test_prepare_reports_visible_adjustment_and_empty_layers(tmp_path, monkeypatch) -> None:
    from psd2figma import extractor

    class Root:
        parent = None
        width, height = 10, 10
        def __iter__(self):
            return iter((Adjustment(), Empty()))

    root = Root()
    class Empty:
        name, kind, bbox, visible, parent = 'empty', 'pixel', (0, 0, 0, 0), True, root
        def is_group(self): return False

    class Adjustment(Empty):
        name, kind = 'balance', 'colorbalance'

    monkeypatch.setattr(extractor, 'AdjustmentLayer', Adjustment)
    monkeypatch.setattr(extractor.PSDImage, 'open', lambda _source: root)
    source = tmp_path / 'input.psd'
    source.write_bytes(b'fixture')
    project = prepare_project(source, tmp_path / 'out')
    assert [item['code'] for item in project['warnings']] == [
        'ADJUSTMENT_LAYER_UNSUPPORTED', 'VISIBLE_LAYER_EMPTY_BOUNDS']
    assert project['stats']['warnings'] == 2
    assert project['stats']['errors'] == 0
    assert project['warnings'][0]['compositorHasHandler'] in (False, None)
    assert project['warnings'][0]['clipped'] is False


def test_adjustment_handler_support_distinguishes_known_kinds() -> None:
    from psd2figma.extractor import adjustment_compositor_support

    if adjustment_compositor_support('huesaturation') is None:
        pytest.skip('Installed psd-tools does not expose adjustment handlers')
    assert adjustment_compositor_support('huesaturation') is True
    assert adjustment_compositor_support('not-an-adjustment') is False
