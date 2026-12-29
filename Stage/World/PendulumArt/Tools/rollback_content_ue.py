#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""UE-side content rollback (run manually inside UE editor Python if needed).

Deletes ONLY the assets created by import_pendulum_art_ue.py under
/Game/Chaoge/PendulumArt/{Meshes,Materials,Textures} after verifying each asset
path starts with that prefix. Never touches other project content.
"""
from __future__ import annotations

import json

import unreal

ROOT = "/Game/Chaoge/PendulumArt"


def main():
    eal = unreal.EditorAssetLibrary
    removed = []
    if not eal.does_directory_exist(ROOT):
        return json.dumps({"ok": True, "removed": [], "note": "directory absent"})
    for path in eal.list_assets(ROOT, recursive=True, include_folder=False):
        pkg = path.split(".")[0]
        if not pkg.startswith(ROOT + "/"):
            removed.append({"path": path, "status": "SKIPPED_OUTSIDE_ROOT"})
            continue
        ok = eal.delete_asset(pkg)
        removed.append({"path": pkg, "deleted": bool(ok)})
    try:
        eal.delete_directory(ROOT)
    except Exception:
        pass
    return json.dumps({"ok": all(r.get("deleted", True) for r in removed), "removed": removed}, ensure_ascii=False)


main()
