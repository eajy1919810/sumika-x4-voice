#!/usr/bin/env python3
"""Switch which of the three installed Sumika voice packs X4 enables.

Only touches the three x4_sumika_* entries in X4's per-profile content.xml.
Close X4 before switching, then start it again for the new archives to load.
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

IDS = {
    "zh": "x4_sumika_zh",
    "en": "x4_sumika_en",
    "ja": "x4_sumika_ja",
}
ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "x4-mods" / "dist"
GAME_DEFAULT = Path(r"D:\steam\steamapps\common\X4 Foundations")


def default_activation_file() -> Path:
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    docs = home / "Documents" / "Egosoft" / "X4"
    candidates = sorted(docs.glob("*/content.xml"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not candidates:
        raise SystemExit(f"找不到 X4 的扩展启用表，请用 --activation-file 指定（ searched {docs} ）")
    return candidates[0]


def state_map(root: ET.Element) -> dict[str, ET.Element]:
    return {node.get("id", ""): node for node in root.findall("extension")}


def main() -> int:
    parser = argparse.ArgumentParser(description="切换鉴纯夏 X4 语音包的语言版本")
    parser.add_argument("version", choices=["zh", "en", "ja", "status"])
    parser.add_argument("--activation-file", type=Path, default=None)
    parser.add_argument("--install", action="store_true", help="先把 dist 中的三版复制到游戏 extensions")
    parser.add_argument("--game", type=Path, default=GAME_DEFAULT)
    args = parser.parse_args()
    activation = args.activation_file or default_activation_file()
    if not activation.is_file():
        raise SystemExit(f"启用表不存在: {activation}")
    if args.install:
        for mod_id in IDS.values():
            src = DIST / mod_id
            if not (src / "content.xml").is_file() or not (src / "ext_01.dat").is_file():
                raise SystemExit(f"缺少构建产物: {src}")
        ext = args.game / "extensions"
        ext.mkdir(exist_ok=True)
        for mod_id in IDS.values():
            dst = ext / mod_id
            if dst.exists():
                for child in dst.iterdir():
                    if child.is_file() or child.is_symlink():
                        child.unlink()
                    else:
                        shutil.rmtree(child)
            else:
                dst.mkdir()
            for child in (DIST / mod_id).iterdir():
                if child.is_file():
                    shutil.copy2(child, dst / child.name)
            print(f"installed {dst}")
    tree = ET.parse(activation)
    root = tree.getroot()
    nodes = state_map(root)
    for mod_id in IDS.values():
        if mod_id not in nodes:
            node = ET.SubElement(root, "extension", {"id": mod_id, "enabled": "false"})
            nodes[mod_id] = node
    if args.version != "status":
        backup = activation.with_name("content.xml.bak-before-sumika-voice")
        if not backup.exists():
            shutil.copy2(activation, backup)
            print(f"backup -> {backup}")
        for lang, mod_id in IDS.items():
            nodes[mod_id].set("enabled", "true" if lang == args.version else "false")
        ET.indent(root, space="  ")
        tmp = activation.with_name("content.xml.sumika.tmp")
        tree.write(tmp, encoding="utf-8", xml_declaration=True)
        os.replace(tmp, activation)
    print(f"activation file: {activation}")
    for lang, mod_id in IDS.items():
        installed = (args.game / "extensions" / mod_id / "content.xml").is_file()
        print(f"  {lang}: id={mod_id} enabled={nodes[mod_id].get('enabled')} installed={installed}")
    print("只可同时启用一个 x4_sumika_* 版本；关闭并重启 X4 后生效。")
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    raise SystemExit(main())
