#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Incremental, reversible installer for Stage/Characters/PortraitLight -> ThreeBody.

Installs only:
  * Source/ThreeBody/ThreeBodyWorldDirector.cpp        (replace if still at baseline hash)
  * Source/ThreeBody/ThreeBodyPortraitLight.inl        (new)
  * Content/Data/threebody-portrait-light.json         (new)
  * Tools/PortraitLight/*.py (7 files)                 (new)
  * docs/UE5/PORTRAIT_LIGHT.md                         (optional --with-docs)

Safety:
  * No Unreal Editor / MCP / compilation / git / network / system changes.
  * Refuses to overwrite divergent target files unless --force (still backed up).
  * Backs up every overwritten file with SHA-256 into <backup-root>/<timestamp>/,
    writes install_manifest.json; --restore-backup restores byte-exactly and removes
    newly created files/empty dirs created by this installer.
  * Never touches Config/, Content/Guard, .uproject, Tools/OpenEditor.ps1, other Stage dirs,
    existing Source headers, or unrelated files.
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

OVERLAY_FILES = [
    "Source/ThreeBody/ThreeBodyWorldDirector.cpp",
]
NEW_FILES = [
    "Source/ThreeBody/ThreeBodyPortraitLight.inl",
    "Content/Data/threebody-portrait-light.json",
    "Tools/PortraitLight/build_portrait_light.py",
    "Tools/PortraitLight/portrait_metrics.py",
    "Tools/PortraitLight/analyze_screenshots.py",
    "Tools/PortraitLight/simulate_lighting.py",
    "Tools/PortraitLight/verify_portrait_light.py",
    "Tools/PortraitLight/install_portrait_light.py",
    "Tools/PortraitLight/review_portrait_light.py",
]
DOC_SRC = "Docs/PORTRAIT_LIGHT.md"
DOC_DST = "docs/UE5/PORTRAIT_LIGHT.md"
STAGE_TAG = "PortraitLight"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: pathlib.Path) -> str:
    return sha256_bytes(path.read_bytes())


def detect_project() -> pathlib.Path:
    for p in SCRIPT.parents:
        if (p / "ThreeBody.uproject").exists():
            return p
    raise SystemExit("cannot locate ThreeBody.uproject from script path")


def detect_stage(project: pathlib.Path) -> pathlib.Path:
    for p in SCRIPT.parents:
        if p.name == "Stage" and (p / "Characters" / STAGE_TAG / "Content/Data/threebody-portrait-light.json").exists():
            return p / "Characters" / STAGE_TAG
    cand = project / "Stage" / "Characters" / STAGE_TAG
    if cand.exists():
        return cand
    # Installed location: <project>/Tools/PortraitLight/install_portrait_light.py
    if len(SCRIPT.parents) > 2 and SCRIPT.parents[2] == project:
        if cand.exists():
            return cand
    return cand


def baseline_hashes(stage: pathlib.Path) -> Dict[str, str]:
    p = stage / "Baseline" / "baseline_hashes.json"
    if not p.exists():
        return {}
    data = json.loads(p.read_text(encoding="utf-8"))
    raw = data.get("files", {})
    return {k: (v.get("sha256", "") if isinstance(v, dict) else str(v)) for k, v in raw.items()}


def build_plan(stage: pathlib.Path, project: pathlib.Path, with_docs: bool) -> List[Dict[str, Any]]:
    base = baseline_hashes(stage)
    entries: List[tuple[str, str]] = [(rel, "modified") for rel in OVERLAY_FILES] + [(rel, "new") for rel in NEW_FILES]
    if with_docs:
        entries.append((DOC_DST, "new"))
    plan: List[Dict[str, Any]] = []
    for rel, kind in entries:
        src = (stage / DOC_SRC) if rel == DOC_DST else (stage / rel)
        dst = project / rel
        entry: Dict[str, Any] = {
            "path": rel, "kind": kind, "staged": str(src), "target": str(dst),
            "stagedExists": src.exists(), "targetExists": dst.exists(),
        }
        if src.exists():
            entry["stagedHash"] = sha256_file(src)
        if dst.exists():
            entry["targetHash"] = sha256_file(dst)
        if kind == "modified":
            b = base.get(rel, "")
            if not b and (stage / "Baseline" / rel).exists():
                b = sha256_file(stage / "Baseline" / rel)
            entry["baselineHash"] = b
        if not entry["stagedExists"]:
            entry["action"] = "skip-missing-staged"
        elif not entry["targetExists"]:
            entry["action"] = "create"
        elif entry["targetHash"] == entry["stagedHash"]:
            entry["action"] = "already-installed"
        elif kind == "modified" and entry.get("baselineHash") and entry["targetHash"] == entry["baselineHash"]:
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
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"[ERROR] invalid manifest: {exc}", file=sys.stderr)
        return 2
    actions = manifest.get("actions", [])
    for item in actions:
        bf = item.get("backupFile")
        if bf:
            src = backup_dir / bf
            if not src.exists():
                print(f"[ERROR] backup file missing: {src}", file=sys.stderr)
                return 2
            want = item.get("beforeSha256")
            if want and sha256_file(src) != want:
                print(f"[ERROR] backup file hash mismatch: {src}", file=sys.stderr)
                return 2
    restored = 0
    removed = 0
    for item in actions:
        rel = item["path"]
        dst = project / rel
        bf = item.get("backupFile")
        if bf:
            src = backup_dir / bf
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            if item.get("beforeSha256") and sha256_file(dst) != item["beforeSha256"]:
                print(f"[ERROR] restored hash mismatch for {rel}", file=sys.stderr)
                return 2
            restored += 1
        elif item.get("createdNew"):
            if dst.exists():
                dst.unlink()
                removed += 1
            parent = dst.parent
            stop = project
            while parent != stop and parent.is_dir():
                try:
                    next(parent.iterdir())
                    break
                except StopIteration:
                    parent.rmdir()
                    parent = parent.parent
                except Exception:
                    break
    print(f"[OK] restore complete: restored_files={restored} removed_new_files={removed} from {backup_dir}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Incremental installer for ThreeBody PortraitLight")
    ap.add_argument("--project-root", default="", help="override target project root (sandbox testing)")
    ap.add_argument("--stage-root", default="", help="override stage root (sandbox testing)")
    ap.add_argument("--backup-dir", default="", help="override backup root directory")
    ap.add_argument("--dry-run", action="store_true", help="plan only; write nothing")
    ap.add_argument("--apply", action="store_true", help="copy staged files into project")
    ap.add_argument("--force", action="store_true", help="allow overwriting conflicting existing files (still backs up)")
    ap.add_argument("--with-docs", action="store_true", help="also install docs/UE5/PORTRAIT_LIGHT.md")
    ap.add_argument("--restore-backup", default="", help="restore a previous install_manifest backup dir")
    args = ap.parse_args()

    project = pathlib.Path(args.project_root).resolve() if args.project_root else detect_project()
    stage = pathlib.Path(args.stage_root).resolve() if args.stage_root else detect_stage(project)
    if args.restore_backup:
        return restore_backup(pathlib.Path(args.restore_backup).resolve(), project)
    if not (project / "ThreeBody.uproject").exists():
        print(f"[ERROR] invalid project root (no ThreeBody.uproject): {project}", file=sys.stderr)
        return 2
    if not (stage / "Content/Data/threebody-portrait-light.json").exists():
        print(f"[ERROR] invalid stage root (missing staged config): {stage}", file=sys.stderr)
        return 2

    plan = build_plan(stage, project, args.with_docs)
    conflicts = [p for p in plan if p["action"] == "conflict"]
    missing = [p for p in plan if p["action"] == "skip-missing-staged"]
    planned = [p for p in plan if p["action"] in ("create", "replace-baseline") or (p["action"] == "conflict" and args.force)]
    print(f"project={project}")
    print(f"stage={stage}")
    for p in plan:
        extra = ""
        if p["action"] == "conflict":
            extra = f" target={p.get('targetHash','')[:12]} baseline={p.get('baselineHash','?')[:12]} staged={p.get('stagedHash','')[:12]}"
        print(f"  [{p['action']}] {p['path']}{extra}")
    if missing:
        print("[REFUSED] some staged files are missing", file=sys.stderr)
        for p in missing:
            print(f"  missing {p['staged']}", file=sys.stderr)
        return 4
    if conflicts and not args.force:
        print("[REFUSED] conflicting target files differ from baseline/staged; use --force to back up and overwrite", file=sys.stderr)
        return 3
    if args.dry_run or not args.apply:
        print(f"[DRY-RUN] would write {len(planned)} file(s); use --apply to install (backup root: {args.backup_dir or (stage / 'Backups')})")
        return 0
    if not planned:
        print("[OK] already installed; nothing to do")
        return 0

    backup_root = pathlib.Path(args.backup_dir).resolve() if args.backup_dir else (stage / "Backups")
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = backup_root / stamp
    counter = 1
    while backup_dir.exists():
        counter += 1
        backup_dir = backup_root / f"{stamp}_{counter}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    actions: List[Dict[str, Any]] = []
    for p in plan:
        if p["action"] == "already-installed":
            actions.append({"path": p["path"], "action": "already-installed", "installedHash": p.get("targetHash")})
            continue
        if p["action"] == "conflict" and not args.force:
            continue
        src = (stage / DOC_SRC) if p["path"] == DOC_DST else (stage / p["path"])
        if not src.exists():
            continue
        dst = project / p["path"]
        backup_rel = ""
        before_hash = ""
        created_new = not dst.exists()
        if dst.exists():
            before_hash = sha256_file(dst)
            backup_rel_path = pathlib.Path("files") / p["path"]
            bp = backup_dir / backup_rel_path
            bp.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(dst, bp)
            if sha256_file(bp) != before_hash:
                print(f"[ERROR] backup verification failed for {p['path']}", file=sys.stderr)
                return 2
            backup_rel = backup_rel_path.as_posix()
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        after_hash = sha256_file(dst)
        if after_hash != p["stagedHash"]:
            print(f"[ERROR] installed hash mismatch for {p['path']}", file=sys.stderr)
            return 2
        actions.append({
            "path": p["path"],
            "action": p["action"] if p["action"] != "conflict" else "forced-overwrite",
            "backupFile": backup_rel,
            "beforeSha256": before_hash,
            "createdNew": created_new,
            "installedHash": after_hash,
        })
        print(f"[WROTE] {p['path']}")
    # Ensure tools directory path has __init__? Not needed; scripts insert their own dir on sys.path.
    manifest = {
        "timestamp": stamp,
        "tool": "PortraitLight install_portrait_light.py",
        "stage": str(stage),
        "project": str(project),
        "actions": actions,
        "restoreCommand": f'python "{project / "Tools/PortraitLight/install_portrait_light.py"}" --restore-backup "{backup_dir}"',
        "note": "Restore also works from Stage/Characters/PortraitLight/Tools/PortraitLight/install_portrait_light.py --restore-backup <this dir>",
    }
    (backup_dir / "install_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    written = sum(1 for a in actions if a["action"] != "already-installed")
    print(f"[OK] installed {written} file(s); backup manifest: {backup_dir / 'install_manifest.json'}")
    print(f"[OK] rollback: {manifest['restoreCommand']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
