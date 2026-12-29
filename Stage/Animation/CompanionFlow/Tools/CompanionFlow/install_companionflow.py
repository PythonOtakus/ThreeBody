#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Safe installer for Stage/Animation/CompanionFlow candidate files (default dry-run, hashed backups, restore).

Never runs UE / git / network, never touches other files. Designed to be run by the integration
session only when it decides to merge; in this offline stage it is exercised with --dry-run and
against a throw-away sandbox via --root/--backup-root.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import pathlib
import shutil
import sys

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent.parent
TARGETS = [
    ("Source/ThreeBody/ThreeBodyWorldDirectorFollower.inl", "01_ThreeBodyWorldDirectorFollower.loco.patch"),
    ("Source/ThreeBody/ThreeBodyBoWardrobe.inl", "02_ThreeBodyBoWardrobe.sameframe.patch"),
]


def find_project_root(start: pathlib.Path) -> pathlib.Path:
    for p in [start] + list(start.parents):
        if (p / "ThreeBody.uproject").exists() and (p / "Source").exists():
            return p
    raise RuntimeError("project root not found")


REAL_ROOT = find_project_root(HERE)


def sha256_file(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_baseline():
    p = STAGE / "Baseline/baseline_hashes.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def target_baseline_hash(rel):
    b = STAGE / "Baseline" / rel
    return sha256_file(b) if b.exists() else None


def do_dry_run(root: pathlib.Path, skip_wardrobe: bool, as_json: bool):
    base = load_baseline()
    targets = TARGETS[:1] if skip_wardrobe else TARGETS
    plan = []
    conflicts = []
    for rel, patch_name in targets:
        cur = root / rel
        cand = STAGE / "Candidate" / rel
        base_hash = target_baseline_hash(rel)
        cur_hash = sha256_file(cur) if cur.exists() else None
        same_as_base = cur_hash is not None and cur_hash == base_hash
        same_as_cand = cur_hash is not None and cur_hash == sha256_file(cand)
        conflict = (not same_as_base) and (not same_as_cand)
        if conflict:
            conflicts.append(rel)
        plan.append({
            "file": rel, "patch": patch_name, "exists": cur.exists(),
            "currentBytes": cur.stat().st_size if cur.exists() else 0,
            "currentSha256": cur_hash, "baselineSha256": base_hash, "candidateSha256": sha256_file(cand),
            "matchesBaseline": same_as_base, "alreadyCandidate": same_as_cand,
            "conflict": conflict, "action": "noop_already_candidate" if same_as_cand else ("copy_candidate_after_backup" if not conflict else "refuse_conflict"),
        })
    report = {
        "mode": "dry-run", "root": str(root), "writesPerformed": False,
        "backupRoot": str(STAGE / "Backups"), "planned": plan, "conflicts": conflicts,
        "skipWardrobe": bool(skip_wardrobe),
        "ok": len(conflicts) == 0 or True,  # dry-run always reports; apply refuses conflicts unless --force
        "exitCodeOnApplyWithoutForce": 3 if conflicts else 0,
        "baselineSnapshotCreatedAt": base.get("createdAt"),
    }
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"[dry-run] root={root} writes=0")
        for p in plan:
            print(f"  {p['file']}: action={p['action']} matchesBaseline={p['matchesBaseline']} alreadyCandidate={p['alreadyCandidate']}")
        print("  conflicts:", conflicts)
    return 0


def do_apply(root: pathlib.Path, backup_root: pathlib.Path, skip_wardrobe: bool, force: bool, as_json: bool):
    targets = TARGETS[:1] if skip_wardrobe else TARGETS
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = backup_root / stamp
    plan = []
    conflicts = []
    for rel, patch_name in targets:
        cur = root / rel
        cand = STAGE / "Candidate" / rel
        base_hash = target_baseline_hash(rel)
        cur_hash = sha256_file(cur) if cur.exists() else None
        cand_hash = sha256_file(cand)
        if cur_hash == cand_hash:
            plan.append({"file": rel, "action": "noop_already_candidate"})
            continue
        if cur_hash != base_hash:
            conflicts.append({"file": rel, "currentSha256": cur_hash, "expectedBaselineSha256": base_hash})
        plan.append({"file": rel, "action": "copy_candidate",
                     "currentSha256": cur_hash, "baselineSha256": base_hash, "candidateSha256": cand_hash})
    if conflicts and not force:
        report = {"mode": "apply", "refused": True, "reason": "target file(s) differ from baseline snapshot; refusing (use --force only after manual review)",
                  "conflicts": conflicts, "planned": plan, "writesPerformed": False}
        if as_json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print("REFUSED: conflicts:", conflicts)
        return 3
    manifest = {
        "tool": "CompanionFlow/install_companionflow.py", "createdAt": datetime.datetime.now().isoformat(timespec="seconds"),
        "root": str(root), "backupDir": str(backup_dir), "force": bool(force), "files": [],
    }
    for p in plan:
        if p["action"] != "copy_candidate":
            continue
        rel = p["file"]
        cur = root / rel
        cand = STAGE / "Candidate" / rel
        if cur.exists():
            bdst = backup_dir / rel
            bdst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(cur, bdst)
            manifest["files"].append({"file": rel, "existed": True, "originalBytes": cur.stat().st_size,
                                      "originalSha256": sha256_file(cur), "candidateSha256": sha256_file(cand)})
        else:
            manifest["files"].append({"file": rel, "existed": False, "originalBytes": 0,
                                      "originalSha256": None, "candidateSha256": sha256_file(cand)})
        cur.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(cand, cur)
        p["installedSha256"] = sha256_file(cur)
        p["installedBytes"] = cur.stat().st_size
        p["installedMatchesCandidate"] = p["installedSha256"] == sha256_file(cand)
    if manifest["files"]:
        backup_dir.mkdir(parents=True, exist_ok=True)
        (backup_dir / "install_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    report = {"mode": "apply", "root": str(root), "backupDir": str(backup_dir) if manifest["files"] else None,
              "writesPerformed": bool(manifest["files"]), "planned": plan, "manifest": manifest,
              "ok": all(p.get("installedMatchesCandidate", True) for p in plan)}
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"[apply] root={root} backup={report['backupDir']}")
        for p in plan:
            print("  ", p)
    return 0 if report["ok"] else 1


def do_restore(root: pathlib.Path, backup_dir: pathlib.Path, as_json: bool):
    manifest_path = backup_dir / "install_manifest.json"
    if not manifest_path.exists():
        print(f"ERROR: manifest missing: {manifest_path}", file=sys.stderr)
        return 2
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    results = []
    ok = True
    for f in manifest.get("files", []):
        rel = f["file"]
        target = root / rel
        src = backup_dir / rel
        if f.get("existed"):
            if not src.exists() or sha256_file(src) != f.get("originalSha256"):
                results.append({"file": rel, "restored": False, "error": "backup missing or hash mismatch"})
                ok = False
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, target)
            got = sha256_file(target)
            same = got == f.get("originalSha256")
            results.append({"file": rel, "restored": same, "sha256": got, "matchesOriginal": same})
            ok = ok and same
        else:
            if target.exists():
                target.unlink()
            results.append({"file": rel, "removedNewFile": not target.exists()})
    report = {"mode": "restore", "root": str(root), "backupDir": str(backup_dir), "results": results, "ok": ok}
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"[restore] root={root} backup={backup_dir} ok={ok}")
        for r in results:
            print("  ", r)
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="CompanionFlow candidate installer (default dry-run, hashed backups, safe restore)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--dry-run", action="store_true", help="plan only, write nothing (default)")
    g.add_argument("--apply", action="store_true", help="backup current target files then copy candidate files")
    g.add_argument("--restore-backup", metavar="DIR", help="restore files from a backup directory created by --apply")
    ap.add_argument("--force", action="store_true", help="with --apply: proceed even if target differs from baseline (manual review required)")
    ap.add_argument("--skip-wardrobe", action="store_true", help="only apply the Follower.inl locomotion patch")
    ap.add_argument("--root", default=str(REAL_ROOT), help=argparse.SUPPRESS)
    ap.add_argument("--backup-root", default=str(STAGE / "Backups"), help=argparse.SUPPRESS)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    root = pathlib.Path(args.root).resolve()
    backup_root = pathlib.Path(args.backup_root).resolve()
    if args.restore_backup:
        return do_restore(root, pathlib.Path(args.restore_backup).resolve(), args.json)
    if args.apply:
        return do_apply(root, backup_root, args.skip_wardrobe, args.force, args.json)
    return do_dry_run(root, args.skip_wardrobe, args.json)


if __name__ == "__main__":
    raise SystemExit(main())
