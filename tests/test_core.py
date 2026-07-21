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
