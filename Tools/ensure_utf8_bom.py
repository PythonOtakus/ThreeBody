#!/usr/bin/env python3
"""为包含非 ASCII 字符的 UE C++ 源文件补齐 UTF-8 BOM，保证 MSVC 在中文 Windows 代码页下稳定解析 UTF-8 字符串。"""
from __future__ import annotations
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "Source"
changed = []
candidates = sorted(SRC.rglob("*")) + sorted((ROOT / "Tools").glob("*.ps1"))
for p in candidates:
    if p.suffix.lower() not in (".h", ".cpp", ".ps1"):
        continue
    raw = p.read_bytes()
    if p.suffix.lower() == ".cs":
        continue
    if any(b > 0x7F for b in raw) and not raw.startswith(b"\xEF\xBB\xBF"):
        p.write_bytes(b"\xEF\xBB\xBF" + raw)
        changed.append(str(p.relative_to(ROOT)))
print("BOM_ADDED", len(changed), changed)
