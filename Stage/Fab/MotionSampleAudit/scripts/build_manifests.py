#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build filtered manifests from assets_inventory_all.json (offline, read-only)."""
from __future__ import annotations

import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
AUDIT = os.path.dirname(HERE)
PROJECT = os.path.abspath(os.path.join(AUDIT, "..", "MotionSample"))
CONTENT = os.path.join(PROJECT, "Content")
rows = json.load(open(os.path.join(AUDIT, "assets_inventory_all.json"), encoding="utf-8"))


def disk_from_game(game_path: str) -> str:
    """Convert /Game/... package path to the real project file path (best effort)."""
    if not game_path:
        return ""
    if game_path.startswith("/Game/"):
        rel = game_path[len("/Game/"):]
        return os.path.join(PROJECT, "Content", rel.replace("/", os.sep) + ".uasset")
    return game_path


def package_file(r) -> str:
    return os.path.join(PROJECT, r["file_rel"].replace("/", os.sep))


SEP = ";"

ANIM_ROOT = "/Game/Characters/UEFN_Mannequin/Animations/"

STYLE_RE = re.compile(r"^M_(Neutral|Relaxed|relaxed|Additive|ragdoll|interaction|LookAtPOI)_")
GRID_TOKENS = ("Box", "Diamond", "Quad", "Hourglass", "Arc", "Shuffle", "Prism", "Strafe")


def classify(name: str, folder: str, path: str):
    """Return category, style, role, tags for an asset."""
    low = name.lower()
    toks = name.split("_")
    tags = set()

    # style
    m = STYLE_RE.match(name)
    style = m.group(1) if m else ""
    if style == "relaxed":
        style = "Relaxed"

    # category = top animation content family
    folder_map = {
        "Walk": "walk", "Run": "run", "Sprint": "sprint", "Crouch": "crouch", "Idle": "idle",
        "Jump": "jump", "Slide": "slide", "Avoidance": "avoidance", "Poses": "poses",
        "Traversal": "traversal", "Ragdoll": "ragdoll", "Interactions": "interaction",
        "LookAtPOI": "lookatpoi", "AimOffset": "aim_offset",
        "ExperimentalStateMachineData": "state_machine_data",
    }
    category = folder_map.get(folder, folder.lower())

    # keyword tags
    if "walk" in low: tags.add("walk")
    if "run" in low: tags.add("run")
    if "sprint" in low: tags.add("sprint")
    if "crouch" in low: tags.add("crouch")
    if "jump" in low: tags.add("jump")
    if "land" in low: tags.add("land")
    if "turn" in low: tags.add("turn")
    if "pivot" in low: tags.add("pivot")
    if "reface" in low: tags.add("reface")
    if "spin" in low: tags.add("spin")
    if "start" in low: tags.add("start")
    if "stop" in low: tags.add("stop")
    if "loop" in low: tags.add("loop")
    if "transition" in low or " to " in low: tags.add("transition")
    if "switch" in low or "_trans_" in low: tags.add("transition")
    if "slide" in low: tags.add("slide")
    if "avoid" in low: tags.add("avoid")
    if "idle" in low: tags.add("idle")
    if "ragdoll" in low: tags.add("ragdoll")
    if "lean" in low or "pose" in low: tags.add("pose")
    if "shuffle" in low: tags.add("shuffle")
    for g in GRID_TOKENS:
        if g.lower() in low:
            tags.add("grid_" + g.lower())
    if "lfoot" in low: tags.add("Lfoot")
    if "rfoot" in low: tags.add("Rfoot")
    # locomotion umbrella tag
    if category in ("walk", "run", "sprint", "crouch", "idle", "jump", "slide", "avoidance", "poses"):
        tags.add("locomotion")

    # role within category (most specific first)
    role = "other"
    if "transition" in toks or re.search(r"_Transition_", name):
        role = "transition"
    elif "Switch" in toks or "trans" in toks:
        role = "transition"
    elif "Turn" in toks or "turn" in toks:
        role = "turn"
    elif "Pivot" in toks:
        role = "pivot"
    elif "Reface" in toks:
        role = "reface"
    elif "Spin" in toks:
        role = "spin"
    elif "Start" in toks:
        role = "start"
    elif "Stop" in toks:
        role = "stop"
    elif "Land" in toks:
        role = "land"
    elif "Loop" in toks or "loop" in toks:
        role = "loop"
    elif any(g in toks for g in GRID_TOKENS):
        role = "grid_step"
    elif "Break" in toks:
        role = "break"
    elif "Off" in toks:
        role = "off"
    elif "Fall" in toks:
        role = "fall"
    elif "Into" in toks:
        role = "into"
    elif "Out" in toks:
        role = "out"
    elif "turn" in toks:
        role = "turn"
    return category, style, role, SEP.join(sorted(tags))


# ---------------- AnimSequence manifest ----------------
seq_rows = []
for r in rows:
    if r["class"] != "AnimSequence" or ANIM_ROOT not in r["asset_path"]:
        continue
    after = r["asset_path"].split(ANIM_ROOT, 1)[1]
    parts = after.split("/")
    folder = parts[0] if len(parts) > 1 else ""
    sub = parts[1] if len(parts) > 2 else ""
    category, style, role, tags = classify(r["asset_name"], folder, r["asset_path"])
    seq_rows.append({
        "category": category,
        "subcategory": sub,
        "style": style,
        "role": role,
        "tags": tags,
        "asset_name": r["asset_name"],
        "asset_path": r["asset_path"],
        "package_file": package_file(r),
        "skeleton_path": r["skeleton_path"],
        "skeleton_file": disk_from_game(r["skeleton_path"]),
        "dependencies_count": len(r["deps"]),
        "dependencies": SEP.join(r["deps"]),
        "object_refs": SEP.join(r["refs"]),
        "size_bytes": r["size_bytes"],
        "size_mb": round(r["size_bytes"] / 1048576, 2),
        "content_rel_file": r["file_rel"],
    })
seq_rows.sort(key=lambda x: (x["category"], x["role"], x["style"], x["asset_name"]))

with open(os.path.join(AUDIT, "anim_sequences_all.csv"), "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(seq_rows[0].keys()))
    w.writeheader()
    w.writerows(seq_rows)

# ---------------- Related (non-AnimSequence) assets manifest ----------------
REL_CLASSES = {
    "AnimMontage", "BlendSpace", "BlendSpace1D", "AimOffsetBlendSpace", "AimOffsetBlendSpace1D",
    "ChooserTable", "PoseSearchDatabase", "PoseSearchSchema", "PoseSearchNormalizationSet",
    "PoseSearchInteractionAsset", "AnimBlueprint", "Skeleton", "SkeletalMesh", "IKRetargeter",
    "ControlRigBlueprint", "ControlRigRuntimeAsset", "PhysicsAsset", "CurveFloat", "Material",
    "MaterialInstanceConstant", "UserDefinedStruct", "UserDefinedEnum",
}
rel_rows = []
for r in rows:
    cls = r["class"]
    if cls not in REL_CLASSES:
        continue
    # keep animation-related assets: under UEFN animations, or rigs/meshes/blueprints/notifies/movement modes
    p = r["asset_path"]
    if not (ANIM_ROOT in p or "/Characters/UEFN_Mannequin/" in p or p.startswith("/Game/Blueprints/")
            or p.startswith("/Game/Characters/Echo/") or p.startswith("/Game/Characters/Paragon/")
            or p.startswith("/Game/Characters/UE4_Mannequin/") or p.startswith("/Game/Characters/UE5_Mannequins/")
            or p.startswith("/Game/IsolatedExamples/Locomotor/")):
        continue
    folder = ""
    if ANIM_ROOT in p:
        after = p.split(ANIM_ROOT, 1)[1]
        folder = after.split("/")[0]
    rel_rows.append({
        "class": cls,
        "folder": folder,
        "asset_name": r["asset_name"],
        "asset_path": p,
        "package_file": package_file(r),
        "skeleton_path": r["skeleton_path"],
        "skeleton_file": disk_from_game(r["skeleton_path"]) if r["skeleton_path"] else "",
        "dependencies_count": len(r["deps"]),
        "dependencies": SEP.join(r["deps"]),
        "object_refs": SEP.join(r["refs"]),
        "size_bytes": r["size_bytes"],
        "size_mb": round(r["size_bytes"] / 1048576, 2),
        "content_rel_file": r["file_rel"],
    })
rel_rows.sort(key=lambda x: (x["class"], x["asset_path"]))
with open(os.path.join(AUDIT, "anim_related_assets.csv"), "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(rel_rows[0].keys()))
    w.writeheader()
    w.writerows(rel_rows)

# ---------------- Summary ----------------
summary = {
    "project": PROJECT,
    "anim_sequences_total": len(seq_rows),
    "anim_sequences_with_uefn_skeleton": sum(1 for x in seq_rows if x["skeleton_path"] == "/Game/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin"),
    "skeletons": sorted({x["skeleton_path"] for x in seq_rows}),
    "by_category": dict(Counter(x["category"] for x in seq_rows).most_common()),
    "by_category_style": {f"{c}|{s}": n for (c, s), n in sorted(Counter((x["category"], x["style"]) for x in seq_rows).items())},
    "by_category_role": {f"{c}|{r}": n for (c, r), n in sorted(Counter((x["category"], x["role"]) for x in seq_rows).items())},
    "tag_counts": dict(Counter(t for x in seq_rows for t in x["tags"].split(SEP) if t).most_common()),
    "related_assets_total": len(rel_rows),
    "related_by_class": dict(Counter(x["class"] for x in rel_rows).most_common()),
    "dependency_packages": dict(Counter(d for x in seq_rows for d in x["dependencies"].split(SEP) if d).most_common()),
}
json.dump(summary, open(os.path.join(AUDIT, "summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("anim sequences:", len(seq_rows), "| related assets:", len(rel_rows))
print("by_category:", summary["by_category"])
print("by_category_style:", summary["by_category_style"])
print("by_category_role:", summary["by_category_role"])
print("tag_counts:", summary["tag_counts"])
print("related_by_class:", summary["related_by_class"])
