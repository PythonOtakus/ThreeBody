#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only offline audit of the downloaded Fab "Game Animation Sample" project.

Pure Python; reads .uasset package headers only (no Unreal Editor, no engine launch).
Reuses the package-header reader from Stage/HeroArmFix/Tools/HeroArmFix/uasset_evidence.py.
Writes CSV/JSON manifests into Stage/Fab/MotionSampleAudit/.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import os
import sys
import time
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
AUDIT_DIR = os.path.dirname(HERE)
PROJECT = os.path.abspath(os.path.join(AUDIT_DIR, "..", "MotionSample"))
CONTENT = os.path.join(PROJECT, "Content")
PARSER_PATH = os.path.abspath(
    os.path.join(PROJECT, "..", "..", "..", "Stage", "HeroArmFix", "Tools", "HeroArmFix", "uasset_evidence.py")
)
# Stable fallback location if Stage layout differs
if not os.path.isfile(PARSER_PATH):
    PARSER_PATH = r"E:\Projects\ThreeBody\Stage\HeroArmFix\Tools\HeroArmFix\uasset_evidence.py"

spec = importlib.util.spec_from_file_location("ue_evidence", PARSER_PATH)
ue = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ue)

ASSET_OBJECT_CLASSES = {
    "Skeleton": "skeleton",
    "SkeletalMesh": "skeletal_mesh",
    "AnimSequence": "anim_sequence",
    "AnimMontage": "anim_montage",
    "BlendSpace": "blend_space",
    "BlendSpace1D": "blend_space_1d",
    "AimOffsetBlendSpace": "aim_offset",
    "AimOffsetBlendSpace1D": "aim_offset_1d",
    "PoseSearchDatabase": "pose_search_database",
    "PoseSearchSchema": "pose_search_schema",
    "ChooserTable": "chooser_table",
    "AnimBlueprint": "anim_blueprint",
    "ControlRigBlueprint": "control_rig",
    "ControlRig": "control_rig",
    "Rig": "control_rig",
    "PhysicsAsset": "physics_asset",
    "SkeletalMeshComponent": "skeletal_mesh_component",
}
PKG_PREFIXES = ("/Game/", "/Engine/", "/ACLPlugin/", "/AnimationWizard/", "/PoseSearch/", "/ControlRig/", "/LiveLink/", "/MetaHuman/")


def _import_class_name(imports, idx):
    if idx < 0:
        im = imports[-idx - 1]
        return im.get("class_name") or ""
    return ""


def analyze_file(path, rel_root, base):
    data = open(path, "rb").read()
    try:
        pkg = ue.parse_package(data)
    except Exception as e:  # pragma: no cover
        return {
            "file_rel": os.path.relpath(path, PROJECT).replace("\\", "/"),
            "asset_name": base,
            "asset_path": "",
            "class": f"<parse_error:{type(e).__name__}:{e}>",
            "skeleton_path": "",
            "skeleton_object": "",
            "deps": [],
            "refs": [],
            "size_bytes": len(data),
        }
    imports = pkg["imports"]
    exports = pkg["exports"]

    def export_class(e):
        ci = e["class"]
        if ci < 0 and -ci - 1 < len(imports):
            im = imports[-ci - 1]
            # UClass/Object imports: the object name is the actual class (AnimSequence, Skeleton, ...).
            if im.get("class_name") in ("Class", "Package", "ScriptStruct"):
                return im.get("name") or im.get("class_name") or ""
            return im.get("class_name") or im.get("name") or ""
        if ci > 0 and ci - 1 < len(exports):
            return export_class(exports[ci - 1])
        return ""

    # primary export: exact name match, else largest non-auxiliary export
    primary = None
    for e in exports:
        if e["name"] == base:
            primary = e
            break
    if primary is None:
        cands = [e for e in exports if export_class(e) not in ("AnimationModifiersAssetUserData", "AnimationSequencerDataModel")]
        if cands:
            primary = max(cands, key=lambda e: e["size"])
    if primary is None and exports:
        primary = exports[0]
    cls = export_class(primary) if primary is not None else ""

    skeleton_path = ""
    skeleton_object = ""
    pkgs = set()
    refs = set()
    for i, im in enumerate(imports):
        cname = im.get("class_name") or ""
        cpack = im.get("class_package") or ""
        nm = im.get("name") or ""
        if cname == "Package":
            if nm.startswith(PKG_PREFIXES) and nm != pkg.get("pkg"):
                pkgs.add(nm)
            continue
        # object import
        if cname == "Skeleton":
            skeleton_object = nm
            outer = im.get("outer", 0)
            if outer < 0 and -outer - 1 < len(imports):
                op = imports[-outer - 1]
                if op.get("class_name") == "Package":
                    skeleton_path = op.get("name") or ""
            if not skeleton_path:
                # search package imports for matching base name
                for p2 in pkgs:
                    if p2.endswith("/" + nm):
                        skeleton_path = p2
                        break
        if cname in ASSET_OBJECT_CLASSES and cname != "Skeleton":
            refs.add(f"{cname}:{nm}")
        # blueprint generated classes / notifies are represented by package imports in pkgs, skip Class/Object noise
    deps = sorted(pkgs)
    return {
        "file_rel": os.path.relpath(path, PROJECT).replace("\\", "/"),
        "asset_name": base,
        "asset_path": pkg.get("pkg", ""),
        "class": cls,
        "skeleton_path": skeleton_path,
        "skeleton_object": skeleton_object,
        "deps": deps,
        "refs": sorted(refs),
        "size_bytes": len(data),
    }


def main():
    t0 = time.time()
    rows = []
    errors = []
    for root, dirs, files in os.walk(CONTENT):
        dirs.sort()
        for fn in sorted(files):
            if not fn.lower().endswith(".uasset"):
                continue
            p = os.path.join(root, fn)
            base = os.path.splitext(fn)[0]
            try:
                rows.append(analyze_file(p, CONTENT, base))
            except Exception as e:  # pragma: no cover
                errors.append({"file": p, "error": f"{type(e).__name__}: {e}"})
    # write all-assets CSV
    all_csv = os.path.join(AUDIT_DIR, "assets_inventory_all.csv")
    with open(all_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["asset_path", "asset_name", "class", "skeleton_path", "size_bytes", "file_rel", "deps_count", "deps", "refs"])
        for r in rows:
            w.writerow([
                r["asset_path"], r["asset_name"], r["class"], r["skeleton_path"], r["size_bytes"],
                r["file_rel"], len(r["deps"]), ";".join(r["deps"]), ";".join(r["refs"]),
            ])
    with open(os.path.join(AUDIT_DIR, "assets_inventory_all.json"), "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)

    dist = Counter(r["class"] for r in rows)
    skel = Counter(r["skeleton_path"] for r in rows if r["skeleton_path"])
    print("scanned uassets:", len(rows), "errors:", len(errors), "elapsed_sec:", round(time.time() - t0, 1))
    print("--- class distribution:")
    for k, v in dist.most_common():
        print(f"  {v:5d}  {k}")
    print("--- skeleton_path distribution:")
    for k, v in skel.most_common():
        print(f"  {v:5d}  {k}")
    err_cls = Counter(r["class"] for r in rows if r["class"].startswith("<parse_error"))
    if err_cls:
        print("--- parse error categories:", dict(err_cls))
        err_dirs = Counter(os.path.dirname(r["file_rel"]).replace("Content/", "", 1) for r in rows if r["class"].startswith("<parse_error"))
        print("--- parse error dirs:", dict(err_dirs.most_common(12)))
    by_dir = Counter(os.path.dirname(r["file_rel"]).replace("Content/", "", 1) for r in rows)
    print("--- files per content dir (top 30):")
    for k, v in by_dir.most_common(30):
        print(f"  {v:5d}  {k}")
    if errors:
        print("ERRORS:", errors[:10])


if __name__ == "__main__":
    main()
