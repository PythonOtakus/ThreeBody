#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Safe installer / rollback for OpeningLand content and source patch.

Default invocation is a DRY-RUN (prints the plan, touches nothing):

  python Stage/World/OpeningLand/Scripts/install_opening_land.py
  python Stage/World/OpeningLand/Scripts/install_opening_land.py --apply-content
  # then inside the resident UE 5.9 editor run Scripts/create_opening_land_assets_ue.py
  python Stage/World/OpeningLand/Scripts/install_opening_land.py --apply-source

Rollback (only removes files / hunks this package created; refuses on drift):
  python Stage/World/OpeningLand/Scripts/install_opening_land.py --rollback-source
  python Stage/World/OpeningLand/Scripts/install_opening_land.py --rollback-content

Never touches existing Content/MS scans, Config, Tools, .uproject, plugins,
Build.cs, headers, or any unrelated tracked file.  No UE launch/compile here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parents[2]
MANIFEST_PATH = STAGE / "Data/assets_manifest.json"
PATCH_PATH = STAGE / "Patches/01_ThreeBodyLandscape_OpeningLand.patch"
NEW_INL_STAGE = STAGE / "Source/OpeningLandRocks.inl"
NEW_INL_TARGET = ROOT / "Source/ThreeBody/OpeningLandRocks.inl"
LANDSCAPE_TARGET = ROOT / "Source/ThreeBody/ThreeBodyLandscape.cpp"
LANDSCAPE_BASELINE = STAGE / "Baseline/ThreeBodyLandscape.cpp"
INSTALL_MANIFEST = STAGE / "install_manifest.json"
PYTHON_EXE = sys.executable


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_manifest() -> dict:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def content_plan(manifest: dict):
    plan, errors = [], []
    for a in manifest["assets"]:
        if a["existing_in_project"]:
            continue
        src = ROOT / "Stage/Fab/DarkRuinsSample/Content" / a["sample_origin"]
        dst = ROOT / a["destination"]
        item = {"id": a["id"], "src": str(src.relative_to(ROOT)), "dst": str(dst.relative_to(ROOT)),
                "sha256": a["sha256"], "bytes": a["bytes"]}
        if not src.exists():
            errors.append("source missing: %s" % item["src"])
            item["action"] = "error"
        elif sha256_file(src) != a["sha256"]:
            errors.append("source SHA-256 changed: %s" % item["src"])
            item["action"] = "error"
        elif dst.exists():
            if sha256_file(dst) == a["sha256"]:
                item["action"] = "already_installed"
            else:
                errors.append("destination exists with different content, refusing to overwrite: %s" % item["dst"])
                item["action"] = "conflict"
        else:
            item["action"] = "copy"
        plan.append(item)
    return plan, errors


def apply_content(manifest: dict, apply: bool) -> int:
    plan, errors = content_plan(manifest)
    for it in plan:
        print("[content] %-16s %-18s %s" % (it["id"], it["action"], it["dst"]))
    if errors:
        for e in errors:
            print("[content][ERROR]", e)
        return 2
    if not apply:
        print("[content] dry-run only (%d to copy); pass --apply-content to execute." %
              sum(1 for i in plan if i["action"] == "copy"))
        return 0
    created = []
    try:
        for it in plan:
            if it["action"] != "copy":
                continue
            src, dst = ROOT / it["src"], ROOT / it["dst"]
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            if sha256_file(dst) != it["sha256"]:
                raise RuntimeError("post-copy hash mismatch: %s" % it["dst"])
            created.append(it)
    except Exception as exc:
        print("[content][ERROR]", exc)
        # Best-effort remove only files created in this invocation.
        for it in created:
            try:
                (ROOT / it["dst"]).unlink()
            except Exception:
                pass
        return 3
    manifest_out = {"schema": 1, "pass": "OpeningLand", "copied": created,
                    "note": "Only additive scan mesh packages; existing project assets untouched."}
    INSTALL_MANIFEST.write_text(json.dumps(manifest_out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("[content] copied %d new scan mesh packages; manifest: %s" % (len(created), INSTALL_MANIFEST.relative_to(ROOT)))
    print("[content] NEXT: run Scripts/create_opening_land_assets_ue.py in the resident UE editor.")
    return 0


def rollback_content(apply: bool) -> int:
    errors = []
    targets = []
    if INSTALL_MANIFEST.exists():
        data = json.loads(INSTALL_MANIFEST.read_text(encoding="utf-8"))
        for it in data.get("copied", []):
            targets.append((it["dst"], it["sha256"]))
    else:
        # Fall back to manifest plan: only files whose current hash equals the source hash.
        manifest = load_manifest()
        for it in manifest["assets"]:
            if not it["existing_in_project"]:
                targets.append((it["destination"], it["sha256"]))
    todo = []
    for rel, expected in targets:
        p = ROOT / rel
        if not p.exists():
            todo.append((rel, "absent", expected))
        elif sha256_file(p) == expected:
            todo.append((rel, "remove", expected))
        else:
            errors.append("modified since install, refusing to delete: %s" % rel)
            todo.append((rel, "conflict", expected))
    for rel, action, _ in todo:
        print("[rollback-content] %-9s %s" % (action, rel))
    if errors:
        for e in errors:
            print("[rollback-content][ERROR]", e)
        return 2
    if not apply:
        print("[rollback-content] dry-run only; add --apply to confirm removal.")
        return 0
    for rel, action, _ in todo:
        if action == "remove":
            (ROOT / rel).unlink()
    if INSTALL_MANIFEST.exists():
        INSTALL_MANIFEST.unlink()
    print("[rollback-content] removed %d additive mesh files." % sum(1 for _, a, _ in todo if a == "remove"))
    return 0


def run_git(args):
    return subprocess.run(["git"] + args, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")


def source_state():
    return {
        "target_exists": LANDSCAPE_TARGET.exists(),
        "target_sha": sha256_file(LANDSCAPE_TARGET) if LANDSCAPE_TARGET.exists() else None,
        "baseline_sha": sha256_file(LANDSCAPE_BASELINE),
        "inl_stage_sha": sha256_file(NEW_INL_STAGE) if NEW_INL_STAGE.exists() else None,
        "inl_target_exists": NEW_INL_TARGET.exists(),
        "inl_target_sha": sha256_file(NEW_INL_TARGET) if NEW_INL_TARGET.exists() else None,
        "patch_exists": PATCH_PATH.exists(),
    }


def apply_source(apply: bool) -> int:
    st = source_state()
    print("[source] baseline sha256 :", st["baseline_sha"])
    print("[source] target   sha256 :", st["target_sha"])
    print("[source] patch exists    :", st["patch_exists"], PATCH_PATH.relative_to(ROOT))
    if not st["patch_exists"] or not st["inl_stage_sha"]:
        print("[source][ERROR] patch or new .inl missing in Stage/World/OpeningLand")
        return 2
    if not st["target_exists"] or st["target_sha"] != st["baseline_sha"]:
        print("[source][ERROR] current ThreeBodyLandscape.cpp differs from the recorded baseline.")
        print("[source][ERROR] Another session changed it; regenerate/rebase the patch instead of applying blindly.")
        return 2
    if st["inl_target_exists"] and st["inl_target_sha"] != st["inl_stage_sha"]:
        print("[source][ERROR] Source/ThreeBody/OpeningLandRocks.inl already exists with different content.")
        return 2
    chk = run_git(["apply", "--check", str(PATCH_PATH)])
    if chk.returncode != 0:
        print("[source][ERROR] git apply --check failed:\n" + (chk.stderr or chk.stdout))
        return 2
    print("[source] git apply --check: OK")
    if not apply:
        print("[source] dry-run only; pass --apply-source to copy the .inl and apply the patch.")
        return 0
    wrote_inl = False
    try:
        if not st["inl_target_exists"]:
            shutil.copyfile(NEW_INL_STAGE, NEW_INL_TARGET)
            if sha256_file(NEW_INL_TARGET) != st["inl_stage_sha"]:
                raise RuntimeError("post-copy hash mismatch for OpeningLandRocks.inl")
            wrote_inl = True
        res = run_git(["apply", str(PATCH_PATH)])
        if res.returncode != 0:
            raise RuntimeError("git apply failed: %s" % (res.stderr or res.stdout))
        txt = LANDSCAPE_TARGET.read_text(encoding="utf-8-sig")
        if "M_OpeningLand_Terrain" not in txt or 'OpeningLandRocks.inl"' not in txt:
            raise RuntimeError("post-apply marker validation failed")
    except Exception as exc:
        print("[source][ERROR]", exc)
        # Roll back only our in-flight changes.
        if run_git(["apply", "-R", str(PATCH_PATH)]).returncode != 0:
            print("[source][ERROR] reverse apply failed; manual inspection required.")
        if wrote_inl and NEW_INL_TARGET.exists():
            NEW_INL_TARGET.unlink()
        return 3
    print("[source] applied patch and installed Source/ThreeBody/OpeningLandRocks.inl")
    print("[source] NEXT: compile in the resident editor (Live Coding) and PIE; no restart is required by this package.")
    return 0


def rollback_source(apply: bool) -> int:
    st = source_state()
    if not st["target_exists"]:
        print("[rollback-source][ERROR] target source missing")
        return 2
    # Detect whether patch is currently applied by checking a reverse dry-run.
    chk = run_git(["apply", "-R", "--check", str(PATCH_PATH)])
    if chk.returncode != 0:
        print("[rollback-source][ERROR] reverse git apply --check failed (source drifted since merge?):\n" + (chk.stderr or chk.stdout))
        return 2
    remove_inl = False
    if st["inl_target_exists"]:
        if st["inl_target_sha"] != st["inl_stage_sha"]:
            print("[rollback-source][ERROR] OpeningLandRocks.inl was modified since install; refusing to delete.")
            return 2
        remove_inl = True
    print("[rollback-source] git apply -R --check: OK; remove inl:", remove_inl)
    if not apply:
        print("[rollback-source] dry-run only; pass --rollback-source --apply to execute.")
        return 0
    res = run_git(["apply", "-R", str(PATCH_PATH)])
    if res.returncode != 0:
        print("[rollback-source][ERROR] reverse apply failed:", res.stderr or res.stdout)
        return 3
    if remove_inl and NEW_INL_TARGET.exists():
        NEW_INL_TARGET.unlink()
    if sha256_file(LANDSCAPE_TARGET) != st["baseline_sha"]:
        print("[rollback-source][WARN] restored source sha differs from baseline unexpectedly.")
        return 3
    print("[rollback-source] restored ThreeBodyLandscape.cpp to baseline and removed OpeningLandRocks.inl")
    print("[rollback-source] NOTE: generated material/MI/texture assets and copied meshes are removed separately")
    print("[rollback-source]       via the editor (or leave unused) and --rollback-content; see INTEGRATION.md.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="OpeningLand safe installer (dry-run by default)")
    ap.add_argument("--apply-content", action="store_true")
    ap.add_argument("--apply-source", action="store_true")
    ap.add_argument("--rollback-content", action="store_true")
    ap.add_argument("--rollback-source", action="store_true")
    ap.add_argument("--apply", action="store_true", help="confirm rollback actions (apply-source/content already imply execute)")
    ap.add_argument("--status", action="store_true")
    args = ap.parse_args()

    if args.status:
        manifest = load_manifest()
        plan, errors = content_plan(manifest)
        print(json.dumps({"content": plan, "source": source_state(), "errors": errors}, ensure_ascii=False, indent=2))
        return 0 if not errors else 2
    if args.rollback_source:
        return rollback_source(args.apply)
    if args.rollback_content:
        return rollback_content(args.apply)
    if args.apply_source:
        return apply_source(True)
    if args.apply_content:
        return apply_content(load_manifest(), True)
    # Default dry-run summary
    manifest = load_manifest()
    plan, errors = content_plan(manifest)
    for it in plan:
        print("[dry-run][content] %-16s %-18s %s" % (it["id"], it["action"], it["dst"]))
    if errors:
        for e in errors:
            print("[dry-run][content][ERROR]", e)
    to_copy = sum(1 for i in plan if i["action"] == "copy")
    st = source_state()
    print("[dry-run][content] %d to copy, %d already installed, %d conflicts/errors" %
          (to_copy, sum(1 for i in plan if i["action"] == "already_installed"), len(errors)))
    print("[dry-run][source] baseline_match=%s inl_target_exists=%s patch_exists=%s" %
          (st["target_sha"] == st["baseline_sha"], st["inl_target_exists"], st["patch_exists"]))
    if st["patch_exists"]:
        chk = run_git(["apply", "--check", str(PATCH_PATH)])
        print("[dry-run][source] git apply --check:", "OK" if chk.returncode == 0 else (chk.stderr or chk.stdout).strip())
    print("[dry-run] nothing written. Use --apply-content / --apply-source (and --rollback-* --apply).")
    return 0 if not errors and (not st["patch_exists"] or chk.returncode == 0) else 2


if __name__ == "__main__":
    raise SystemExit(main())
