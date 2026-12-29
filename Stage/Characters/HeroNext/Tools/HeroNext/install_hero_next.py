#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Incremental, reversible installer for Stage/Characters/HeroNext -> ThreeBody project.

Only copies the staged overlay files listed below after verifying the target
project files still match the pre-change Baseline (or are already installed).
Never touches UE, git, Source/ThreeBody/ThreeBodyCharacter.cpp, Config, uproject,
Tools/OpenEditor.ps1, GuardPass01 or any /Game/Guard asset.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import pathlib
import shutil
import sys
from typing import Any, Dict, List

SCRIPT = pathlib.Path(__file__).resolve()


def sha256_file(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def detect_stage() -> pathlib.Path | None:
    if len(SCRIPT.parents) > 3 and SCRIPT.parents[1].name == "Tools" and SCRIPT.parents[2].parent.parent.name == "Stage":
        return SCRIPT.parents[2]
    return None


def detect_project() -> pathlib.Path:
    for p in SCRIPT.parents:
        if (p / "ThreeBody.uproject").exists():
            return p
    raise SystemExit("cannot locate ThreeBody.uproject")


# (relative path, kind, baseline-relative path if any)
OVERLAY_FILES: List[tuple[str, str, str]] = [
    ("Source/ThreeBody/ThreeBodyHeroAppearance.cpp", "modified", "Source/ThreeBody/ThreeBodyHeroAppearance.cpp"),
    ("Source/ThreeBody/ThreeBodyHeroGuardPass.inl", "new", ""),
    ("Content/Data/threebody-hero-next.json", "new", ""),
]
TOOL_FILES = [
    "Tools/HeroNext/build_hero_next.py",
    "Tools/HeroNext/verify_hero_next.py",
    "Tools/HeroNext/simulate_motion.py",
    "Tools/HeroNext/review_hero_next.py",
    "Tools/HeroNext/install_hero_next.py",
]
DOC_FILES = ["docs/UE5/HERO_NEXT.md"]


def build_plan(stage: pathlib.Path, project: pathlib.Path, with_tools: bool, with_docs: bool) -> List[Dict[str, Any]]:
    baseline = stage / "Baseline"
    plan: List[Dict[str, Any]] = []
    items: List[tuple[str, str, str]] = list(OVERLAY_FILES)
    if with_tools:
        items += [(rel, "new", "") for rel in TOOL_FILES if (stage / rel).exists() or (project / rel).exists()]
    if with_docs:
        items += [(rel, "new", "") for rel in DOC_FILES if (stage / rel).exists()]
    for rel, kind, base_rel in items:
        src = stage / rel
        dst = project / rel
        entry: Dict[str, Any] = {
            "path": rel,
            "kind": kind,
            "staged": str(src),
            "target": str(dst),
            "stagedExists": src.exists(),
            "targetExists": dst.exists(),
        }
        if src.exists():
            entry["stagedHash"] = sha256_file(src)
        if dst.exists():
            entry["targetHash"] = sha256_file(dst)
        base = baseline / base_rel if base_rel else None
        if base is not None and base.exists():
            entry["baselineHash"] = sha256_file(base)
        # action
        if not entry["stagedExists"]:
            entry["action"] = "skip-missing-staged"
        elif not entry["targetExists"]:
            entry["action"] = "create"
        elif entry["targetHash"] == entry["stagedHash"]:
            entry["action"] = "already-installed"
        elif base is not None and base.exists() and entry["targetHash"] == entry["baselineHash"]:
            entry["action"] = "replace-baseline"
        else:
            entry["action"] = "conflict"
        plan.append(entry)
    return plan


def restore_backup(backup_dir: pathlib.Path, project: pathlib.Path) -> int:
    manifest_path = backup_dir / "install_manifest.json"
    if not manifest_path.exists():
        print(f"[ERROR] backup manifest missing: {manifest_path}", file=sys.stderr)
        return 2
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    restored = 0
    for item in manifest.get("actions", []):
        rel = item["path"]
        dst = project / rel
        if item.get("backupFile"):
            src = backup_dir / item["backupFile"]
            if not src.exists():
                print(f"[ERROR] backup file missing: {src}", file=sys.stderr)
                return 2
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            restored += 1
        elif item.get("createdNew") and dst.exists():
            dst.unlink()
            restored += 1
    print(f"[OK] restored {restored} path(s) from {backup_dir}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Incremental installer for ThreeBody HeroNext")
    ap.add_argument("--project-root", default="", help="override target project root (sandbox testing)")
    ap.add_argument("--backup-dir", default="", help="override backup root directory")
    ap.add_argument("--dry-run", action="store_true", help="plan only; write nothing")
    ap.add_argument("--apply", action="store_true", help="copy staged files into project")
    ap.add_argument("--force", action="store_true", help="allow overwriting conflicting existing files (still backs up)")
    ap.add_argument("--with-tools", dest="with_tools", action="store_true", default=True)
    ap.add_argument("--no-tools", dest="with_tools", action="store_false")
    ap.add_argument("--with-docs", action="store_true", help="also install docs/UE5/HERO_NEXT.md")
    ap.add_argument("--restore-backup", default="", help="restore a previous install_manifest backup dir")
    args = ap.parse_args()

    stage = detect_stage()
    project = pathlib.Path(args.project_root).resolve() if args.project_root else detect_project()
    if args.restore_backup:
        return restore_backup(pathlib.Path(args.restore_backup).resolve(), project)
    if stage is None:
        print("[ERROR] install_hero_next.py must be run from Stage/Characters/HeroNext/Tools/HeroNext", file=sys.stderr)
        return 2
    if not (project / "ThreeBody.uproject").exists():
        print(f"[ERROR] invalid project root: {project}", file=sys.stderr)
        return 2

    plan = build_plan(stage, project, args.with_tools, args.with_docs)
    conflicts = [p for p in plan if p["action"] == "conflict"]
    missing = [p for p in plan if p["action"] == "skip-missing-staged"]
    planned_writes = [p for p in plan if p["action"] in ("create", "replace-baseline") or (p["action"] == "conflict" and args.force)]

    print(f"project={project}")
    print(f"stage={stage}")
    for p in plan:
        print(f"  [{p['action']}] {p['path']}")
    if conflicts and not args.force:
        print("[REFUSED] conflicting target files differ from baseline and staged content; use --force to back up and overwrite", file=sys.stderr)
        for p in conflicts:
            print(f"  conflict {p['path']} target={p['targetHash'][:16]} baseline={p.get('baselineHash','?')[:16]} staged={p['stagedHash'][:16]}", file=sys.stderr)
        return 3
    if missing:
        print("[REFUSED] some staged files are missing", file=sys.stderr)
        for p in missing:
            print(f"  missing {p['staged']}", file=sys.stderr)
        return 4

    if args.dry_run or not args.apply:
        print(f"[DRY-RUN] would write {len(planned_writes)} file(s); use --apply to install")
        return 0
    if not planned_writes:
        print("[OK] already installed; nothing to do")
        return 0

    backup_root = pathlib.Path(args.backup_dir).resolve() if args.backup_dir else (stage / "Backup")
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = backup_root / stamp
    backup_dir.mkdir(parents=True, exist_ok=True)
    actions: List[Dict[str, Any]] = []
    for p in plan:
        if p["action"] == "already-installed":
            actions.append({"path": p["path"], "action": "already-installed", "targetHash": p.get("targetHash")})
            continue
        if p["action"] == "conflict" and not args.force:
            continue
        if not p["stagedExists"]:
            continue
        dst = project / p["path"]
        src = stage / p["path"]
        backup_file = ""
        created_new = not dst.exists()
        if dst.exists():
            backup_rel = pathlib.Path("files") / p["path"]
            backup_path = backup_dir / backup_rel
            backup_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(dst, backup_path)
            backup_file = backup_rel.as_posix()
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        actions.append({
            "path": p["path"],
            "action": p["action"] if p["action"] != "conflict" else "forced-overwrite",
            "backupFile": backup_file,
            "createdNew": created_new,
            "installedHash": sha256_file(dst),
        })
        print(f"[WROTE] {p['path']}")
    manifest = {
        "timestamp": stamp,
        "stage": str(stage),
        "project": str(project),
        "actions": actions,
        "note": "Restore with: python install_hero_next.py --restore-backup <this dir> [--project-root <project>]",
    }
    (backup_dir / "install_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[OK] installed {sum(1 for a in actions if a['action'] != 'already-installed')} file(s); backup manifest: {backup_dir / 'install_manifest.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
