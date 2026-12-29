#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Exact single-field metadata maintenance for Saved/GaitStudio/runtime_tuning.json.

Updates ONLY assets.idle_clip from the old MT clip name to MM_Idle using an exact
text line replacement (preserves formatting and all other fields). Backs up the
current file with SHA-256 and refuses if the expected line is missing/ambiguous.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import pathlib
import shutil

REPO = pathlib.Path(r"E:/Projects/ThreeBody")
TARGET = REPO / "Saved" / "GaitStudio" / "runtime_tuning.json"
WORK = REPO / "Stage" / "Animation" / "IdleRescue" / "Work"
OLD_LINE = '    "idle_clip": "LookAtPOI_test_relaxed_idle_loop",'
NEW_LINE = '    "idle_clip": "MM_Idle",'


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    if not TARGET.exists():
        raise SystemExit("missing " + str(TARGET))
    raw = TARGET.read_bytes()
    text = raw.decode("utf-8-sig")
    before_doc = json.loads(text)
    before_sha = sha(raw)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    if before_doc.get("assets", {}).get("idle_clip") == "MM_Idle":
        print(json.dumps({"ok": True, "already_mm_idle": True, "sha256": before_sha}, ensure_ascii=False))
        return 0
    old_count = text.count(OLD_LINE)
    new_count = text.count('    "idle_clip": "MM_Idle",')
    if old_count != 1 or new_count != 0:
        raise SystemExit("unexpected runtime_tuning.json idle_clip line state: old=%d new=%d; refusing to overwrite" % (old_count, new_count))
    bdir = WORK / "backups" / ("runtime_tuning_before_" + stamp)
    bdir.mkdir(parents=True, exist_ok=True)
    backup = bdir / "runtime_tuning.json"
    shutil.copy2(TARGET, backup)
    if sha(backup.read_bytes()) != before_sha:
        raise SystemExit("backup hash verification failed")
    new_text = text.replace(OLD_LINE, NEW_LINE, 1)
    after_doc = json.loads(new_text)
    # Verify only assets.idle_clip differs, all other nested values identical.
    b2 = json.loads(json.dumps(before_doc))
    a2 = json.loads(json.dumps(after_doc))
    b2["assets"]["idle_clip"] = "MM_Idle"
    if b2 != after_doc:
        raise SystemExit("refusing: change would alter fields other than assets.idle_clip")
    # Preserve original BOM/newline style; write utf-8 without BOM (existing file has no BOM).
    TARGET.write_bytes(new_text.encode("utf-8"))
    after_raw = TARGET.read_bytes()
    result = {
        "schema": 1,
        "ok": True,
        "target": "Saved/GaitStudio/runtime_tuning.json",
        "changed_field": "assets.idle_clip",
        "before": before_doc.get("assets", {}).get("idle_clip"),
        "after": after_doc.get("assets", {}).get("idle_clip"),
        "sha256_before": before_sha,
        "sha256_after": sha(after_raw),
        "bytes_before": len(raw),
        "bytes_after": len(after_raw),
        "backup": backup.relative_to(REPO).as_posix(),
        "all_other_fields_identical": b2 == after_doc,
    }
    out = WORK / "reports" / ("runtime_tuning_update_%s.json" % stamp)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
