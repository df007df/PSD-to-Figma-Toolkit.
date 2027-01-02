#!/usr/bin/env python3
"""Download a small allowlist of Google Fonts into a user-owned directory."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path.home() / ".psd-op-fonts"
CATALOG = {
    "noto-sans-sc": {
        "name": "Noto Sans SC",
        "file": "NotoSansSC-variable.ttf",
        "font": "fb0637bafbcd804fe32152370a1225990745b4bc",
        "size": 17772300,
        "license": "1c9f43281b8f216c5461fe9ac729afbade7724e4",
        "license_size": 4388,
        "source": "https://github.com/google/fonts/tree/main/ofl/notosanssc",
    },
    "noto-serif-sc": {
        "name": "Noto Serif SC",
        "file": "NotoSerifSC-variable.ttf",
        "font": "eab063faf229160a52d3760f5555150e4eb9e5bf",
        "size": 25125512,
        "license": "94d1bf7b52481343e2983fb7751e8b7abe1ea07b",
        "license_size": 4350,
        "source": "https://github.com/google/fonts/tree/main/ofl/notoserifsc",
    },
    "roboto": {
        "name": "Roboto",
        "file": "Roboto-variable.ttf",
        "font": "5522a368d9072fd88c299916e61fcff369949061",
        "size": 488584,
        "license": "9c48e05a24fa2267e207ecf17560291b5621c197",
        "license_size": 4394,
        "source": "https://github.com/google/fonts/tree/main/ofl/roboto",
    },
}


def fetch_blob(sha, size):
    result = subprocess.run(
        [
            "gh",
            "api",
            "-H",
            "Accept: application/vnd.github.raw+json",
            f"repos/google/fonts/git/blobs/{sha}",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=180,
        check=True,
    )
    data = result.stdout
    actual = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    if len(data) != size or actual != sha:
        raise ValueError("下载文件长度或 Git blob 校验不匹配，未安装")
    return data


def install(name, root=ROOT):
    item = CATALOG[name]
    folder = root / "files" / name
    if folder.exists():
        raise FileExistsError(f"目标已存在，未覆盖：{folder}")
    font = fetch_blob(item["font"], item["size"])
    license_data = fetch_blob(item["license"], item["license_size"])
    if font[:4] not in (b"\0\x01\0\0", b"OTTO", b"ttcf"):
        raise ValueError("不是受支持的字体格式")
    parent = root / "files"
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".download-", dir=parent) as tmp:
        temp = Path(tmp)
        (temp / item["file"]).write_bytes(font)
        (temp / "OFL.txt").write_bytes(license_data)
        (temp / "metadata.json").write_text(
            json.dumps(
                {
                    "id": name,
                    "family": item["name"],
                    "source": item["source"],
                    "license": "SIL OFL 1.1",
                    "font_git_blob": item["font"],
                    "font_sha256": hashlib.sha256(font).hexdigest(),
                    "variable": True,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        os.rename(temp, folder)
    return folder


def main(argv=None):
    parser = argparse.ArgumentParser(description="下载来源明确的开源字体（不自动安装到系统）")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="列出可下载字体")
    download = sub.add_parser("download", help="下载字体及许可")
    download.add_argument("id", choices=CATALOG)
    args = parser.parse_args(argv)
    if args.command == "list":
        for key, item in CATALOG.items():
            print(f"{key:16} {item['name']:16} {item['size'] / 1024 / 1024:.1f} MiB  SIL OFL 1.1")
        print(f"安装目录：{ROOT}/files/")
        return
    try:
        print(f"已保存：{install(args.id)}")
        print("字体需由 OP 渲染环境显式加载；本工具不会修改系统字体。")
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        parser.exit(1, f"下载失败：{exc}\n")


if __name__ == "__main__":
    main()
