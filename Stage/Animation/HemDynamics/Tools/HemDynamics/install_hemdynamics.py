#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Incremental installer/restorer for Stage/Animation/HemDynamics deliverables.

Default mode is dry-run: nothing is written. --apply merges:
  * Source/ThreeBody/ThreeBodyHemDynamics.inl (new)
  * Content/Data/threebody-hem-dynamics.json (new)
  * Source/ThreeBody/ThreeBodyHeroGuardPass.inl (adds exactly 1 include + 1 call; optional +1 diagnostic call)

All backups are written under Stage/Animation/HemDynamics/Backups/<timestamp>/ (or --backup-root).
Never touches Tools/OpenEditor.ps1, Config, other Source/Content files, or .uproject.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

ALLOWED_TARGETS = {
    "Source/ThreeBody/ThreeBodyHemDynamics.inl",
    "Content/Data/threebody-hem-dynamics.json",
    "Source/ThreeBody/ThreeBodyHeroGuardPass.inl",
}
SOURCE_REL = "Source/ThreeBody/ThreeBodyHeroGuardPass.inl"
INCLUDE_ANCHOR = '#include "GameFramework/PlayerController.h"\n'
INCLUDE_LINE = '#include "ThreeBodyHemDynamics.inl"\n'
CALL_ANCHOR = '\t\t\tconst int32 BodyForced = ApplyForcedLod(Body, Config.Perf.BodyForcedLod, TEXT("Body"));\n'
CALL_LINE = '\t\t\tThreeBodyHemDynamics::Apply(Body);\n'
DIAG_ANCHOR = '\t\t\tUpdateExpression(TimeSeconds);\n'
DIAG_LINE = '\t\t\tThreeBodyHemDynamics::Sample(Body, Dt, TimeSeconds);\n'


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def find_project_root(script: pathlib.Path) -> pathlib.Path:
    for parent in [script.parent, *script.parents]:
        if (parent / "ThreeBody.uproject").exists():
            return parent
    return script.parents[4]


def find_stage_root(script: pathlib.Path) -> pathlib.Path:
    for parent in [script.parent, *script.parents]:
        if (parent / "Source" / "ThreeBody" / "ThreeBodyHemDynamics.inl").exists() and (parent / "Content" / "Data" / "threebody-hem-dynamics.json").exists():
            return parent
    raise FileNotFoundError("Stage/Animation/HemDynamics overlay root not found from %s" % script)


def insert_after_once(text: str, anchor: str, insert: str, label: str) -> Tuple[str, bool]:
    if insert in text:
        return text, False
    count = text.count(anchor)
    if count != 1:
        raise ValueError("anchor for %s found %d times (expected 1)" % (label, count))
    return text.replace(anchor, anchor + insert, 1), True


def build_hook_text(text: str, with_diag: bool) -> Tuple[str, Dict[str, bool]]:
    changed = {"include": False, "call": False, "diag": False}
    text, changed["include"] = insert_after_once(text, INCLUDE_ANCHOR, INCLUDE_LINE, "include")
    text, changed["call"] = insert_after_once(text, CALL_ANCHOR, CALL_LINE, "call")
    if with_diag:
        text, changed["diag"] = insert_after_once(text, DIAG_ANCHOR, DIAG_LINE, "diagnostic call")
    return text, changed


def build_plan(project_root: pathlib.Path, stage_root: pathlib.Path, with_diag: bool, force: bool) -> Tuple[List[Dict[str, Any]], List[str], List[str]]:
    plan: List[Dict[str, Any]] = []
    errors: List[str] = []
    warnings: List[str] = []

    overlay_files = {
        "Source/ThreeBody/ThreeBodyHemDynamics.inl": stage_root / "Source" / "ThreeBody" / "ThreeBodyHemDynamics.inl",
        "Content/Data/threebody-hem-dynamics.json": stage_root / "Content" / "Data" / "threebody-hem-dynamics.json",
    }
    for rel, src in overlay_files.items():
        if not src.exists():
            errors.append("stage overlay missing: %s" % src)
            continue
        new_bytes = src.read_bytes()
        dst = project_root / rel
        old_bytes = dst.read_bytes() if dst.exists() else None
        if old_bytes == new_bytes:
            action = "unchanged"
        elif old_bytes is None:
            action = "create"
        else:
            action = "overwrite"
            if not force:
                errors.append("conflict: %s already exists with different content (use --force after reviewing)" % rel)
        plan.append({
            "rel": rel, "action": action, "existed": old_bytes is not None,
            "old_sha256": sha256_bytes(old_bytes) if old_bytes is not None else None,
            "new_sha256": sha256_bytes(new_bytes), "new_bytes": new_bytes,
        })

    src_rel = SOURCE_REL
    src_path = project_root / src_rel
    if not src_path.exists():
        errors.append("missing project file: %s" % src_path)
    else:
        old_bytes = src_path.read_bytes()
        try:
            old_text = old_bytes.decode("utf-8")
        except Exception as exc:
            errors.append("cannot decode %s as utf-8: %s" % (src_rel, exc))
            old_text = ""
        try:
            new_text, changed = build_hook_text(old_text, with_diag)
        except Exception as exc:
            errors.append("cannot build hook text: %s" % exc)
            new_text = old_text
            changed = {}
        new_bytes = new_text.encode("utf-8")
        if new_bytes == old_bytes:
            action = "unchanged"
        else:
            action = "modify"
        # baseline hash check is informational only; anchors are authoritative.
        baseline = stage_root / "Baseline" / "control_hashes.json"
        if baseline.exists():
            try:
                bdoc = json.loads(baseline.read_text(encoding="utf-8"))
                expect = (bdoc.get("files") or {}).get(src_rel, {}).get("sha256")
                if expect and sha256_bytes(old_bytes) != expect:
                    warnings.append("note: %s hash differs from captured stage baseline (other session may have edited it); anchors still match." % src_rel)
            except Exception:
                pass
        plan.append({
            "rel": src_rel, "action": action, "existed": True,
            "old_sha256": sha256_bytes(old_bytes), "new_sha256": sha256_bytes(new_bytes),
            "new_bytes": new_bytes, "hook_changes": changed,
        })
    return plan, errors, warnings


def print_plan(plan: List[Dict[str, Any]], errors: List[str], warnings: List[str]) -> None:
    print(json.dumps({
        "mode": "dry-run/plan",
        "actions": [{
            "rel": p["rel"], "action": p["action"], "existed": p["existed"],
            "old_sha256": p["old_sha256"], "new_sha256": p["new_sha256"],
            "hook_changes": p.get("hook_changes"),
        } for p in plan],
        "warnings": warnings,
        "errors": errors,
    }, ensure_ascii=False, indent=2))


def apply_plan(project_root: pathlib.Path, stage_root: pathlib.Path, plan: List[Dict[str, Any]], backup_root: pathlib.Path, with_diag: bool) -> int:
    todo = [p for p in plan if p["action"] != "unchanged"]
    if not todo:
        print("already installed / no changes needed")
        return 0
    stamp = time.strftime("%Y%m%d_%H%M%S")
    bdir = backup_root / stamp
    suffix = 1
    while bdir.exists():
        suffix += 1
        bdir = backup_root / ("%s_%d" % (stamp, suffix))
    bdir.mkdir(parents=True, exist_ok=False)
    manifest: Dict[str, Any] = {
        "schema": 1, "created": time.strftime("%Y-%m-%dT%H:%M:%S"), "project_root": str(project_root),
        "with_diagnostics": bool(with_diag), "files": [],
    }
    for p in todo:
        rel = p["rel"]
        if rel not in ALLOWED_TARGETS:
            raise RuntimeError("refusing target outside allow-list: %s" % rel)
        dst = project_root / rel
        backup_path = None
        if p["existed"]:
            src_backup = bdir / "files" / rel
            src_backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(dst, src_backup)
            got = sha256_bytes(src_backup.read_bytes())
            if got != p["old_sha256"]:
                raise RuntimeError("backup hash mismatch for %s" % rel)
            backup_path = str(src_backup.relative_to(bdir)).replace("\\", "/")
        manifest["files"].append({
            "rel": rel, "existed": p["existed"], "backup_path": backup_path,
            "old_sha256": p["old_sha256"], "new_sha256": p["new_sha256"],
        })
    (bdir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for p in todo:
        rel = p["rel"]
        dst = project_root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_name(dst.name + ".hem_new")
        tmp.write_bytes(p["new_bytes"])
        if sha256_bytes(tmp.read_bytes()) != p["new_sha256"]:
            tmp.unlink(missing_ok=True)
            raise RuntimeError("write hash mismatch for %s" % rel)
        tmp.replace(dst)
    print(json.dumps({
        "result": "APPLIED", "backup_dir": str(bdir),
        "restore_command": "python %s --restore-backup %s" % (pathlib.Path(__file__).as_posix(), bdir.as_posix()),
        "files": [{"rel": p["rel"], "action": p["action"], "new_sha256": p["new_sha256"]} for p in todo],
    }, ensure_ascii=False, indent=2))
    return 0


def restore_backup(project_root: pathlib.Path, backup_dir: pathlib.Path, force: bool) -> int:
    manifest_path = backup_dir / "manifest.json"
    if not manifest_path.exists():
        print("ERROR: manifest not found: %s" % manifest_path, file=sys.stderr)
        return 4
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = manifest.get("files") or []
    errors: List[str] = []
    for e in entries:
        rel = str(e.get("rel") or "")
        if rel not in ALLOWED_TARGETS:
            errors.append("refusing path outside allow-list: %s" % rel)
            continue
        dst = project_root / rel
        if dst.exists():
            cur = sha256_bytes(dst.read_bytes())
            if cur != e.get("new_sha256"):
                if e.get("existed"):
                    errors.append("conflict: %s current hash differs from installed hash (use --force to restore anyway)" % rel)
                elif not force:
                    errors.append("conflict: new file %s was modified after install (use --force to remove anyway)" % rel)
        if e.get("existed"):
            bp = backup_dir / str(e.get("backup_path") or "")
            if not bp.exists():
                errors.append("missing backup file for %s" % rel)
                continue
            if sha256_bytes(bp.read_bytes()) != e.get("old_sha256"):
                errors.append("backup hash mismatch for %s" % rel)
                continue
    if errors:
        print(json.dumps({"result": "REFUSED", "errors": errors}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 3
    restored = []
    for e in entries:
        rel = str(e.get("rel"))
        dst = project_root / rel
        if e.get("existed"):
            bp = backup_dir / str(e.get("backup_path"))
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(bp, dst)
            ok = sha256_bytes(dst.read_bytes()) == e.get("old_sha256")
            restored.append({"rel": rel, "action": "restored", "ok": ok})
            if not ok:
                errors.append("restore hash mismatch for %s" % rel)
        else:
            if dst.exists():
                dst.unlink()
            restored.append({"rel": rel, "action": "removed_new_file"})
    print(json.dumps({"result": "RESTORED" if not errors else "ERROR", "files": restored, "errors": errors}, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


def main(argv: Optional[List[str]] = None) -> int:
    script = pathlib.Path(__file__).resolve()
    ap = argparse.ArgumentParser(description="Install/restore Stage/Animation/HemDynamics (default: dry-run).")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--with-diagnostics", action="store_true", help="Also add the inert optional Sample() call in Update()")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--project-root", default="", help="Advanced/testing override; default is discovered project root")
    ap.add_argument("--backup-root", default="", help="Advanced/testing override; default Stage/Animation/HemDynamics/Backups")
    ap.add_argument("--restore-backup", default="")
    args = ap.parse_args(argv)

    if args.restore_backup:
        project_root = pathlib.Path(args.project_root).resolve() if args.project_root else find_project_root(script)
        return restore_backup(project_root, pathlib.Path(args.restore_backup).resolve(), args.force)

    stage_root = find_stage_root(script)
    project_root = pathlib.Path(args.project_root).resolve() if args.project_root else find_project_root(script)
    plan, errors, warnings = build_plan(project_root, stage_root, args.with_diagnostics, args.force)
    print_plan(plan, errors, warnings)
    if errors:
        return 3
    if not args.apply or args.dry_run:
        return 0
    backup_root = pathlib.Path(args.backup_root).resolve() if args.backup_root else (stage_root / "Backups")
    return apply_plan(project_root, stage_root, plan, backup_root, args.with_diagnostics)


if __name__ == "__main__":
    raise SystemExit(main())
