#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline, add-or-replace installer for Stage/Animation/GaitStudio source deliverables.

Writes into the live project ONLY when called with --apply (or --restore-backup).
Default is --dry-run (prints plan, writes nothing). It backs up any replaced file into
Stage/Animation/GaitStudio/Backups/<timestamp>/ and records sha256 in a ledger.

Installed files (minimal merge surface):
  Source/ThreeBody/ThreeBodyHeroGuardPass.inl   (modified, exact baseline required by default)
  Source/ThreeBody/ThreeBodyHeroGait.inl        (new, non-reflected include file)
Optional:
  --with-docs   docs/UE5/GAITSTUDIO.md
  --with-tools  Tools/GaitStudio/*.py

Does NOT touch Content assets (those are generated later inside the resident editor by
Tools/GaitStudio/build_gait_assets.py), Config, .uproject, other Tools or docs.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import pathlib
import shutil
import sys
from typing import Any, Dict, List, Optional

STAGE = pathlib.Path(__file__).resolve().parents[2]
DEFAULT_REPO = STAGE.parents[2]
BACKUPS = STAGE / "Backups"

SRC_FILES = [
    ("Source/ThreeBody/ThreeBodyHeroGuardPass.inl", "Candidate/Source/ThreeBody/ThreeBodyHeroGuardPass.inl", "replace-baseline"),
    ("Source/ThreeBody/ThreeBodyHeroGait.inl", "Candidate/Source/ThreeBody/ThreeBodyHeroGait.inl", "add"),
]
DOC_FILES = [
    ("docs/UE5/GAITSTUDIO.md", "Docs/GaitStudio.md", "add"),
]
QA_COMPAT_FILES = [
    ("Tools/LocomotionQA/locomotion_qa.py", "QACompat/Tools/LocomotionQA/locomotion_qa.py", "replace-baseline-qa"),
    ("Tools/LocomotionQA/qa_analysis.py", "QACompat/Tools/LocomotionQA/qa_analysis.py", "replace-baseline-qa"),
]
TOOL_FILES = [
    "gait_plan.py",
    "build_gait_assets.py",
    "install_extra_sources.py",
    "gait_analyze.py",
    "verify_gaitstudio.py",
    "test_gait_plan.py",
    "prepare_stage.py",
    "make_candidate.py",
    "make_qa_compat.py",
]


def sha(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def write_json(p: pathlib.Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def baseline_hashes() -> Dict[str, Any]:
    p = STAGE / "Baseline" / "baseline_hashes.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def collect_plan(with_docs: bool, with_tools: bool, with_qa_compat: bool, repo: pathlib.Path) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for rel, cand_rel, mode in SRC_FILES:
        cand = STAGE / cand_rel
        out.append({"rel": rel, "candidate": cand, "mode": mode})
    if with_docs:
        for rel, cand_rel, mode in DOC_FILES:
            out.append({"rel": rel, "candidate": STAGE / cand_rel, "mode": mode})
    if with_tools:
        for name in TOOL_FILES:
            out.append({"rel": "Tools/GaitStudio/" + name, "candidate": STAGE / "Tools" / "GaitStudio" / name, "mode": "add"})
    if with_qa_compat:
        for rel, cand_rel, mode in QA_COMPAT_FILES:
            out.append({"rel": rel, "candidate": STAGE / cand_rel, "mode": mode})
    return out


def cmd_install(repo: pathlib.Path, apply: bool, with_docs: bool, with_tools: bool, with_qa_compat: bool,
                force: bool, backup_root_dir: Optional[pathlib.Path] = None) -> int:
    base = baseline_hashes()
    baseline_inl_sha = (base.get("baseline_inl") or {}).get("sha256")
    protected = base.get("protected_hashes") or {}
    plan = collect_plan(with_docs, with_tools, with_qa_compat, repo)
    errors: List[str] = []
    actions: List[Dict[str, Any]] = []
    for item in plan:
        src = item["candidate"]
        dst = repo / item["rel"]
        if not src.exists():
            errors.append(f"missing candidate: {src}")
            continue
        src_sha = sha(src)
        exists = dst.exists()
        dst_sha = sha(dst) if exists else None
        rec = {"rel": item["rel"], "mode": item["mode"], "src_sha256": src_sha, "exists": exists, "old_sha256": dst_sha}
        if dst_sha == src_sha:
            rec["action"] = "noop_identical"
        elif exists:
            rec["action"] = "replace"
            if item["rel"] == "Source/ThreeBody/ThreeBodyHeroGuardPass.inl":
                if dst_sha != baseline_inl_sha and not force:
                    errors.append("live ThreeBodyHeroGuardPass.inl differs from Stage baseline (rebase patch or pass --force to back up and replace)")
            elif item["mode"] == "replace-baseline-qa":
                expect = protected.get(item["rel"])
                if expect and dst_sha != expect and not force:
                    errors.append(f"live {item['rel']} differs from recorded QA baseline (rebase QACompat or pass --force to back up and replace)")
            elif item["mode"] == "add" and not force:
                errors.append(f"target exists with different content: {item['rel']} (pass --force to back up and replace)")
        else:
            rec["action"] = "create"
            if item["rel"] == "Source/ThreeBody/ThreeBodyHeroGuardPass.inl":
                errors.append("live ThreeBodyHeroGuardPass.inl missing")
        actions.append(rec)
    report: Dict[str, Any] = {"ok": not errors, "dry_run": not apply, "repo_root": str(repo),
                              "with_docs": with_docs, "with_tools": with_tools, "with_qa_compat": with_qa_compat,
                              "errors": errors, "actions": actions}
    if errors:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2
    if not apply:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_dir = (backup_root_dir or BACKUPS) / stamp
    backup_root = backup_dir / "Backup"
    ledger: Dict[str, Any] = {"schema": 1, "utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                              "stamp": stamp, "repo_root": str(repo), "backup_dir": str(backup_dir), "files": []}
    for item, rec in zip(plan, actions):
        if rec["action"] == "noop_identical":
            continue
        src = item["candidate"]
        dst = repo / item["rel"]
        entry = {"rel": item["rel"], "action": rec["action"], "installed_sha256": rec["src_sha256"],
                 "old_sha256": rec["old_sha256"], "backup": None}
        if dst.exists():
            bpath = backup_root / item["rel"]
            bpath.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dst, bpath)
            if sha(bpath) != rec["old_sha256"]:
                report["ok"] = False
                report["errors"].append(f"backup hash mismatch: {item['rel']}")
                print(json.dumps(report, ensure_ascii=False, indent=2))
                return 3
            entry["backup"] = str(bpath.relative_to(backup_dir)).replace("\\", "/")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        if sha(dst) != rec["src_sha256"]:
            report["ok"] = False
            report["errors"].append(f"post-copy hash mismatch: {item['rel']}")
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 4
        ledger["files"].append(entry)
    write_json(backup_dir / "ledger.json", ledger)
    report["backup_dir"] = str(backup_dir)
    report["ledger"] = str(backup_dir / "ledger.json")
    report["installed"] = len(ledger["files"])
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def cmd_restore(backup_dir: pathlib.Path, repo: pathlib.Path, force: bool) -> int:
    ledger_path = backup_dir / "ledger.json"
    if not ledger_path.exists():
        print(json.dumps({"ok": False, "error": f"ledger missing: {ledger_path}"}, ensure_ascii=False, indent=2))
        return 2
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    errors: List[str] = []
    actions: List[Dict[str, Any]] = []
    for entry in reversed(ledger.get("files", [])):
        dst = repo / entry["rel"]
        cur_sha = sha(dst) if dst.exists() else None
        if cur_sha is not None and cur_sha != entry["installed_sha256"] and not force:
            errors.append(f"modified since install, refusing restore: {entry['rel']}")
            continue
        if entry["action"] == "create":
            if dst.exists():
                dst.unlink()
            actions.append({"rel": entry["rel"], "action": "removed_created"})
        else:
            bpath = backup_dir / entry["backup"]
            if not bpath.exists():
                errors.append(f"backup file missing: {bpath}")
                continue
            if sha(bpath) != entry["old_sha256"]:
                errors.append(f"backup hash mismatch: {entry['rel']}")
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(bpath, dst)
            actions.append({"rel": entry["rel"], "action": "restored"})
    # Remove empty parent dirs of created files (only under Source/ThreeBody, docs/UE5, Tools/GaitStudio).
    for name in ("Tools/GaitStudio", "docs/UE5"):
        d = repo / name
        try:
            if d.exists() and not any(d.iterdir()):
                d.rmdir()
        except Exception:
            pass
    report = {"ok": not errors, "backup_dir": str(backup_dir), "errors": errors, "actions": actions}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not errors else 3


def main() -> int:
    ap = argparse.ArgumentParser(description="Stage/Animation/GaitStudio offline installer (dry-run default)")
    ap.add_argument("--apply", action="store_true", help="actually write files (default is dry-run)")
    ap.add_argument("--dry-run", action="store_true", help="explicit dry-run (default)")
    ap.add_argument("--with-docs", action="store_true", help="also install docs/UE5/GAITSTUDIO.md")
    ap.add_argument("--with-tools", action="store_true", help="also install Tools/GaitStudio/*.py")
    ap.add_argument("--with-qa-compat", action="store_true", help="also install optional LocomotionQA ABP-compat pair (backed up, reversible)")
    ap.add_argument("--force", action="store_true", help="back up and replace conflicting existing files")
    ap.add_argument("--repo-root", default=str(DEFAULT_REPO), help="target project root (for sandbox tests)")
    ap.add_argument("--backup-root", default=str(BACKUPS), help="backup root (for sandbox tests)")
    ap.add_argument("--restore-backup", default="", help="restore from a Backups/<stamp> directory")
    args = ap.parse_args()
    repo = pathlib.Path(args.repo_root).resolve()
    if args.restore_backup:
        return cmd_restore(pathlib.Path(args.restore_backup).resolve(), repo, args.force)
    return cmd_install(repo, bool(args.apply and not args.dry_run), args.with_docs, args.with_tools, args.with_qa_compat,
                       args.force, pathlib.Path(args.backup_root).resolve())


if __name__ == "__main__":
    raise SystemExit(main())
