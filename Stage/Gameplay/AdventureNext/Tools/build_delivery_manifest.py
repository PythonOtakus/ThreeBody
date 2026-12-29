#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 Baseline 与 Overlay 重新生成 install_manifest.json 与 Patches/*.patch。

只写 Stage/Gameplay/AdventureNext 下文件；不修改工程 Source/Content/Tools。
"""
from __future__ import annotations

import difflib
import hashlib
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent


def sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest().upper()


def unified(a_text: str, b_text: str, rel: str) -> str:
    a_lines = a_text.splitlines(keepends=True)
    b_lines = b_text.splitlines(keepends=True)
    diff = difflib.unified_diff(a_lines, b_lines, fromfile="a/" + rel, tofile="b/" + rel, n=3)
    out = "".join(diff)
    if out and not out.endswith("\n"):
        out += "\n"
    return out


def main() -> int:
    targets = []
    # 两个基于改前内容的替换文件
    for rel in ["Source/ThreeBody/ThreeBodyGameMode.cpp", "Source/ThreeBody/ThreeBodyGameModeBox.inl"]:
        base = STAGE / "Baseline" / rel
        over = STAGE / rel
        targets.append({
            "dest": rel,
            "overlay": rel,
            "kind": "replace",
            "baseline_sha256": sha_bytes(base.read_bytes()),
            "overlay_sha256": sha_bytes(over.read_bytes()),
        })
    # 两个新增文件
    for rel in ["Source/ThreeBody/ThreeBodyAdventureNext.inl", "Content/Data/threebody-adventure-next.json"]:
        over = STAGE / rel
        targets.append({
            "dest": rel,
            "overlay": rel,
            "kind": "new",
            "baseline_sha256": None,
            "overlay_sha256": sha_bytes(over.read_bytes()),
        })
    manifest = {
        "schema": 1,
        "pass": "ADVENTURE_NEXT",
        "applicable": "基于改前 ThreeBodyGameMode.cpp/ThreeBodyGameModeBox.inl 基线哈希；若其他会话已改动这两文件，请人工三方合并或显式 --force（先备份）。",
        "naming": "ThreeBody",
        "targets": targets,
    }
    (STAGE / "install_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    patches = STAGE / "Patches"
    patches.mkdir(parents=True, exist_ok=True)
    for f in patches.glob("*.patch"):
        f.unlink()
    # 替换文件补丁（保留原始 BOM，按字节解码 utf-8）
    for idx, rel in enumerate(["Source/ThreeBody/ThreeBodyGameMode.cpp", "Source/ThreeBody/ThreeBodyGameModeBox.inl"], 1):
        a = (STAGE / "Baseline" / rel).read_bytes().decode("utf-8")
        b = (STAGE / rel).read_bytes().decode("utf-8")
        name = ("01_" if idx == 1 else "02_") + pathlib.Path(rel).stem + ".patch"
        (patches / name).write_text(unified(a, b, rel), encoding="utf-8")
    # 新增文件补丁
    for idx, rel in enumerate(["Source/ThreeBody/ThreeBodyAdventureNext.inl", "Content/Data/threebody-adventure-next.json"], 3):
        b = (STAGE / rel).read_bytes().decode("utf-8")
        name = ("03_" if idx == 3 else "04_") + pathlib.Path(rel).name.replace(".", "_") + ".patch"
        lines = b.splitlines(keepends=True)
        diff = difflib.unified_diff([], lines, fromfile="/dev/null", tofile="b/" + rel, n=3)
        out = "".join(diff)
        if out and not out.endswith("\n"):
            out += "\n"
        (patches / name).write_text(out, encoding="utf-8")
    print("manifest targets:", len(targets))
    for t in targets:
        print(" ", t["kind"], t["dest"], t["overlay_sha256"][:12])
    print("patches:", sorted(p.name for p in patches.glob("*.patch")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
