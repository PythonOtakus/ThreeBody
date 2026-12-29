#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Safe incremental installer / rollback for Stage/Animation/MotionAudit deliverables.

Default mode is --dry-run (writes nothing). --apply backs up every overwritten
file under <root>/Stage/Animation/MotionAudit/Backups/<timestamp>/ and writes only:
  Source/ThreeBody/ThreeBodyHeroGuardPass.inl (must match recorded baseline)
  Content/Data/threebody-hero-motion.json (new file; idempotent if already identical)
Optional --install-tools copies Tools/MotionAudit/*.py into <root>/Tools/MotionAudit.

Never invokes git, UE, editor MCP, or touches any other file.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import sys
import time
from typing import Any, Dict, List

HERE = pathlib.Path(__file__).resolve()


def find_project_root() -> pathlib.Path:
    for p in HERE.parents:
        if (p / "ThreeBody.uproject").exists():
            return p
    raise RuntimeError("cannot locate ThreeBody.uproject from script path")


def find_stage(project: pathlib.Path) -> pathlib.Path:
    cand = project / "Stage" / "Animation" / "MotionAudit"
    if cand.exists():
        return cand
    # when installed, allow --stage override or sibling location
    return cand


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_exact(src: pathlib.Path, dst: pathlib.Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    if sha256(src) != sha256(dst):
        raise RuntimeError(f"copy hash mismatch {src} -> {dst}")


def plan_items(project: pathlib.Path, stage: pathlib.Path) -> List[Dict[str, Any]]:
    cand = stage / "Candidate"
    base = stage / "Baseline"
    items = [
        {
            "kind": "modify",
            "src": cand / "Source/ThreeBody/ThreeBodyHeroGuardPass.inl",
            "dst": project / "Source/ThreeBody/ThreeBodyHeroGuardPass.inl",
            "baseline_rel": "Source/ThreeBody/ThreeBodyHeroGuardPass.inl",
            "baseline": base / "Source/ThreeBody/ThreeBodyHeroGuardPass.inl",
        },
        {
            "kind": "new",
            "src": cand / "Content/Data/threebody-hero-motion.json",
            "dst": project / "Content/Data/threebody-hero-motion.json",
            "baseline_rel": None,
            "baseline": None,
        },
    ]
    for it in items:
        it["src_sha"] = sha256(it["src"])
        it["dst_exists"] = it["dst"].exists()
        it["dst_sha"] = sha256(it["dst"]) if it["dst"].exists() else None
        it["baseline_sha"] = sha256(it["baseline"]) if it["baseline"] and it["baseline"].exists() else None
    return items


def validate_plan(items: List[Dict[str, Any]], force: bool) -> List[str]:
    errors: List[str] = []
    for it in items:
        if not it["src"].exists():
            errors.append(f"missing candidate {it['src']}")
            continue
        if it["kind"] == "modify":
            if not it["dst_exists"]:
                errors.append(f"target missing {it['dst']}")
            elif it["dst_sha"] == it["src_sha"]:
                pass  # idempotent already installed
            elif it["dst_sha"] != it["baseline_sha"] and not force:
                errors.append(f"target differs from baseline and candidate (conflict): {it['dst']}")
        elif it["kind"] == "new":
            if it["dst_exists"] and it["dst_sha"] != it["src_sha"] and not force:
                errors.append(f"new-file target already exists with different content: {it['dst']}")
    return errors


def apply(project: pathlib.Path, items: List[Dict[str, Any]], stage: pathlib.Path,
          install_tools: bool, force: bool) -> int:
    stamp = time.strftime("%Y%m%d_%H%M%S")
    backup_dir = project / "Stage" / "Animation" / "MotionAudit" / "Backups" / stamp
    backup_dir.mkdir(parents=True, exist_ok=True)
    manifest: Dict[str, Any] = {
        "timestamp": stamp, "project": str(project), "backup_dir": str(backup_dir),
        "items": [], "created_files": [], "installed_tools": [], "force": bool(force),
    }
    # Preflight all validations before any write.
    errors = validate_plan(items, force)
    if errors:
        for e in errors:
            print("REFUSED:", e)
        return 2
    files_dir = backup_dir / "files"
    for it in items:
        entry = {"kind": it["kind"], "rel": str(it["dst"].relative_to(project)).replace("\\", "/"),
                 "src_sha": it["src_sha"], "backup": None}
        if it["dst_exists"]:
            if it["dst_sha"] == it["src_sha"] and it["kind"] == "modify":
                entry["already_installed"] = True
            else:
                rel = str(it["dst"].relative_to(project)).replace("\\", "/")
                bpath = files_dir / rel
                copy_exact(it["dst"], bpath)
                entry["backup"] = str(bpath)
                entry["backup_sha"] = sha256(bpath)
        if it["kind"] == "new" and not it["dst_exists"]:
            manifest["created_files"].append(str(it["dst"].relative_to(project)).replace("\\", "/"))
        manifest["items"].append(entry)
    if install_tools:
        tool_src = HERE.parent
        tool_dst = project / "Tools" / "MotionAudit"
        for f in sorted(tool_src.glob("*.py")):
            manifest["installed_tools"].append({"src": str(f), "dst": str(tool_dst / f.name), "sha": sha256(f)})
    # Write manifest before modifying targets.
    (backup_dir / "install_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    for it in items:
        if it["dst_exists"] and it["dst_sha"] == it["src_sha"]:
            print("SKIP identical", it["dst"])
            continue
        copy_exact(it["src"], it["dst"])
        print("WROTE", it["dst"], sha256(it["dst"])[:16])
    if install_tools:
        tool_dst = project / "Tools" / "MotionAudit"
        tool_dst.mkdir(parents=True, exist_ok=True)
        for f in sorted((HERE.parent).glob("*.py")):
            copy_exact(f, tool_dst / f.name)
            print("WROTE", tool_dst / f.name)
    (backup_dir / "install_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("BACKUP", backup_dir)
    print("RESTORE COMMAND: python", HERE, "--restore-backup", backup_dir)
    return 0


def restore(backup_dir: pathlib.Path, force: bool) -> int:
    manifest_p = backup_dir / "install_manifest.json"
    if not manifest_p.exists():
        print("REFUSED: missing install_manifest.json in", backup_dir)
        return 2
    manifest = json.loads(manifest_p.read_text(encoding="utf-8"))
    project = pathlib.Path(manifest["project"])
    # Validate backups first.
    for entry in manifest["items"]:
        if entry.get("backup"):
            bp = pathlib.Path(entry["backup"])
            if not bp.exists() or sha256(bp) != entry.get("backup_sha"):
                print("REFUSED: backup missing/hash mismatch", bp)
                return 2
    restored = 0
    for entry in manifest["items"]:
        target = project / entry["rel"]
        if entry.get("backup"):
            if target.exists() and not force and sha256(target) != entry.get("src_sha"):
                print("REFUSED: target changed since install (use --force):", target)
                return 2
            copy_exact(pathlib.Path(entry["backup"]), target)
            restored += 1
            print("RESTORED", target)
        elif entry["rel"] in manifest.get("created_files", []):
            if target.exists():
                if not force and sha256(target) != entry.get("src_sha"):
                    print("REFUSED: created file changed since install (use --force):", target)
                    return 2
                target.unlink()
                print("REMOVED created", target)
    for t in manifest.get("installed_tools", []):
        dst = pathlib.Path(t["dst"])
        if dst.exists():
            if not force and sha256(dst) != t.get("sha"):
                print("SKIP modified tool during restore (use --force to remove):", dst)
                continue
            dst.unlink()
            print("REMOVED tool", dst)
    print("RESTORE_OK restored", restored)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="MotionAudit safe installer (default dry-run)")
    ap.add_argument("--root", default="", help="project root override (for Stage sandbox testing)")
    ap.add_argument("--stage", default="", help="Stage/Animation/MotionAudit dir override")
    ap.add_argument("--dry-run", action="store_true", help="default: show plan, write nothing")
    ap.add_argument("--apply", action="store_true", help="apply candidate patch files with backup")
    ap.add_argument("--install-tools", action="store_true", help="also copy Tools/MotionAudit/*.py")
    ap.add_argument("--force", action="store_true", help="override conflict checks (backup still created)")
    ap.add_argument("--restore-backup", default="", help="restore from a backup directory created by --apply")
    args = ap.parse_args()
    if args.restore_backup:
        return restore(pathlib.Path(args.restore_backup).resolve(), args.force)
    project = pathlib.Path(args.root).resolve() if args.root else find_project_root()
    if not (project / "ThreeBody.uproject").exists():
        print("REFUSED: project root lacks ThreeBody.uproject:", project)
        return 2
    stage = pathlib.Path(args.stage).resolve() if args.stage else (project / "Stage/Animation/MotionAudit")
    if not stage.exists():
        # if script installed under Tools/MotionAudit, still use project/Stage/Animation/MotionAudit
        stage = project / "Stage/Animation/MotionAudit"
    if not (stage / "Candidate").exists():
        print("REFUSED: missing Stage/Animation/MotionAudit/Candidate in", project)
        return 2
    items = plan_items(project, stage)
    errors = validate_plan(items, args.force)
    for it in items:
        print(f"[{it['kind']}] {it['src']} -> {it['dst']}")
        print(f"   src_sha={it['src_sha'][:16]} baseline={str(it['baseline_sha'])[:16]} target={str(it['dst_sha'])[:16]} exists={it['dst_exists']}")
    if errors:
        for e in errors:
            print("CONFLICT:", e)
    if not args.apply:
        print("DRY-RUN: no files written" + (" (conflicts above)" if errors else " (ready)"))
        return 0 if not errors else 2
    if errors:
        print("REFUSED: resolve conflicts first")
        return 2
    return apply(project, items, stage, args.install_tools, args.force)


if __name__ == "__main__":
    raise SystemExit(main())
