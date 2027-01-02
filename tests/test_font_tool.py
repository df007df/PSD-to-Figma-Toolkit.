import hashlib
from pathlib import Path

import pytest

from psd2figma import font_tool
from psd2figma.cli import parser


def test_font_command_is_available():
    args = parser().parse_args(["fonts", "download", "roboto"])
    assert (args.command, args.font_command, args.id) == ("fonts", "download", "roboto")


def test_install_writes_license_and_never_overwrites(tmp_path: Path, monkeypatch):
    data = b"\0\x01\0\0sample font"
    monkeypatch.setattr(
        font_tool, "fetch_blob", lambda sha, size: data if size > 10000 else b"license"
    )
    folder = font_tool.install("roboto", tmp_path)
    assert (folder / "Roboto-variable.ttf").read_bytes() == data
    assert (folder / "OFL.txt").read_bytes() == b"license"
    assert hashlib.sha256(data).hexdigest() in (folder / "metadata.json").read_text()
    with pytest.raises(FileExistsError):
        font_tool.install("roboto", tmp_path)


def test_download_rejects_invalid_blob(monkeypatch):
    class Result:
        stdout = b"not the requested blob"

    monkeypatch.setattr(font_tool.subprocess, "run", lambda *a, **kw: Result())
    with pytest.raises(ValueError, match="校验"):
        font_tool.fetch_blob("0" * 40, len(Result.stdout))
