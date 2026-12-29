#!/usr/bin/env python3
"""Create Exports/MANIFEST.json for all deliverables (pure stdlib, hashes only)."""
from __future__ import annotations
import datetime as dt
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def main():
    entries = []
    include_roots = ["Exports", "Blender", "Docs", "Patches", "Scripts", "Governance", "Source/metadata"]
    for d in include_roots:
        base = ROOT / d
        if not base.exists():
            continue
        for dp, dn, fn in os.walk(base):
            dn[:] = [x for x in dn if x not in ("__pycache__",)]
            for f in sorted(fn):
                p = Path(dp) / f
                if p.name == "MANIFEST.json" and p.parent == ROOT / "Exports":
                    continue
                entries.append(p)
    for f in ["README.md", "CREDITS.md", "fab_candidates.md"]:
        p = ROOT / f
        if p.exists():
            entries.append(p)
    entries = sorted(set(entries), key=lambda p: str(p.relative_to(ROOT)).lower())
    files = []
    cats = {}
    for p in entries:
        rel = str(p.relative_to(ROOT)).replace("\\", "/")
        cat = rel.split("/")[0] if "/" in rel else "root"
        if rel.startswith("Exports/Textures/"):
            cat = "Exports/Textures/" + rel.split("/")[2]
        elif rel.startswith("Exports/Previews"):
            cat = "Exports/Previews"
        entry = {"path": rel, "category": cat, "bytes": p.stat().st_size, "sha256": sha(p)}
        files.append(entry)
        c = cats.setdefault(cat, {"files": 0, "bytes": 0})
        c["files"] += 1; c["bytes"] += p.stat().st_size
    verify = json.loads((ROOT / "Build" / "verify_report.json").read_text(encoding="utf-8")) if (ROOT / "Build" / "verify_report.json").exists() else None
    place = json.loads((ROOT / "Exports" / "placement.json").read_text(encoding="utf-8")) if (ROOT / "Exports" / "placement.json").exists() else None
    manifest = {
        "schema": "palaceart_manifest_v1",
        "generated_local": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "root": "Stage/World/PalaceArt",
        "project": "E:/Projects/ThreeBody",
        "no_main_project_modifications": True,
        "ue_mcp_or_gui_touched": False,
        "summary": {
            "deliverable_files": len(files), "deliverable_bytes": sum(f["bytes"] for f in files),
            "categories": cats,
            "primary_assets": ["SM_Palace_BlackPyramid_LOD0..3.fbx", "SM_Palace_GateTunnel_LOD0..2.fbx", "SM_Palace_GateFlanks_LOD0..2.fbx", "Collision/SM_Palace_BlackPyramid_Col.fbx", "Collision/SM_Palace_GateTunnel_Col.fbx", "Chaoge_PalaceArt.blend"],
            "verify_pass": verify["pass"] if verify else None,
            "lod_totals": verify["budget"]["lod_totals"] if verify else None,
            "placement_transform_ue": place["actor_transform_ue"] if place else None,
        },
        "excluded_from_manifest": ["Build/** (logs, test-render iterations, dry-run scratch)", "Source/ambientCG/** and Source/PolyHaven/** raw downloads (see Source/metadata/sources_manifest.json for hashes)", "Governance/OWNED_ROOT.json self-reference note"],
        "files": files,
    }
    out = ROOT / "Exports" / "MANIFEST.json"
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", out, out.stat().st_size, "entries", len(files), "bytes", manifest["summary"]["deliverable_bytes"])
    for k, v in sorted(cats.items()):
        print(" ", k, v)


if __name__ == "__main__":
    main()
