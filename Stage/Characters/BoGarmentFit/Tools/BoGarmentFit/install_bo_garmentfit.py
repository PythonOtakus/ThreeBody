#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Safe installer / rollback for Stage/Characters/BoGarmentFit.

Default is --dry-run (no writes). --apply:
  1. verifies current Source/ThreeBody/ThreeBodyBoWardrobe.inl matches a supported base state:
       baseline (BO_FIT_FINAL)                -> Candidate/Source/ThreeBody/ThreeBodyBoWardrobe.inl
       CompanionFlow sameframe candidate      -> Candidate/WithCompanionFlowSameframe/...inl
       already-installed candidate            -> source is left untouched
     otherwise exits 3 (conflict, nothing changed).
  2. backs up any overwritten/removed existing file under Stage/Characters/BoGarmentFit/Backups/<stamp>/
     (files preserved + manifest.json) BEFORE writing.
  3. installs the dedicated weight-override data file:
       Content/Chaoge/Wardrobe/BoGarmentFit/bo_garment_weights_v1.bin
--restore-backup <dir> restores all files recorded in that backup (deletes files that did not exist before).

Never launches/operates UE; writes only Source/ThreeBody/ThreeBodyBoWardrobe.inl, the data file above,
and Stage/Characters/BoGarmentFit/Backups/. Run offline; scheduler session then triggers one Live Coding compile
and re-enters PIE. Removing/renaming the data file reverts to embedded baseline weights without recompile.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import pathlib
import shutil
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent.parent
TARGET_REL = "Source/ThreeBody/ThreeBodyBoWardrobe.inl"
DATA_REL = "Source/ThreeBody/ThreeBodyBoWardrobeData.inl"
DATA_TARGET_REL = "Content/Chaoge/Wardrobe/BoGarmentFit/bo_garment_weights_v1.bin"
STAGE_DATA = STAGE / "Content/Chaoge/Wardrobe/BoGarmentFit/bo_garment_weights_v1.bin"
CF_WARDROBE_REL = "Stage/Animation/CompanionFlow/Candidate/Source/ThreeBody/ThreeBodyBoWardrobe.inl"


def sha256_file(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def find_project_root(start: pathlib.Path) -> pathlib.Path:
    for p in [start] + list(start.parents):
        if (p / "ThreeBody.uproject").exists():
            return p
    raise RuntimeError("project root not found (ThreeBody.uproject missing)")


def plan_install(project_root: pathlib.Path) -> dict:
    baseline = STAGE / "Baseline" / TARGET_REL
    cand_standalone = STAGE / "Candidate/Source/ThreeBody/ThreeBodyBoWardrobe.inl"
    cand_merged = STAGE / "Candidate/WithCompanionFlowSameframe/Source/ThreeBody/ThreeBodyBoWardrobe.inl"
    for p in (baseline, cand_standalone, cand_merged, STAGE_DATA):
        if not p.exists():
            raise FileNotFoundError(f"stage artifact missing: {p} (run build_garment_fit.py first)")
    cf_candidate = project_root / CF_WARDROBE_REL
    target = project_root / TARGET_REL
    data_target = project_root / DATA_TARGET_REL
    if not target.exists():
        raise FileNotFoundError(f"target missing: {target}")
    if not (project_root / DATA_REL).exists():
        raise FileNotFoundError(f"embedded wardrobe data missing: {project_root / DATA_REL}")
    cur_sha = sha256_file(target)
    base_sha = sha256_file(baseline)
    cf_sha = sha256_file(cf_candidate) if cf_candidate.exists() else None
    cand_standalone_sha = sha256_file(cand_standalone)
    cand_merged_sha = sha256_file(cand_merged)
    data_sha = sha256_file(STAGE_DATA)
    plan = {
        "projectRoot": str(project_root),
        "target": str(target), "targetRel": TARGET_REL, "currentSha256": cur_sha,
        "baselineSha256": base_sha, "companionFlowSameframeSha256": cf_sha,
        "dataTarget": str(data_target), "dataRel": DATA_TARGET_REL,
        "dataStageSha256": data_sha, "dataTargetExists": data_target.exists(),
        "dataTargetSha256": sha256_file(data_target) if data_target.exists() else None,
    }
    if cur_sha == base_sha:
        plan["state"] = "baseline"; plan["sourceAction"] = "install_standalone"; plan["candidate"] = str(cand_standalone)
        plan["candidateSha256"] = cand_standalone_sha
    elif cf_sha is not None and cur_sha == cf_sha:
        plan["state"] = "companionflow_sameframe"; plan["sourceAction"] = "install_merged"; plan["candidate"] = str(cand_merged)
        plan["candidateSha256"] = cand_merged_sha
    elif cur_sha == cand_standalone_sha:
        plan["state"] = "installed_standalone"; plan["sourceAction"] = "keep_source"; plan["candidate"] = None
        plan["candidateSha256"] = cand_standalone_sha
    elif cur_sha == cand_merged_sha:
        plan["state"] = "installed_merged"; plan["sourceAction"] = "keep_source"; plan["candidate"] = None
        plan["candidateSha256"] = cand_merged_sha
    else:
        plan["state"] = "conflict"; plan["sourceAction"] = "refuse"; plan["candidate"] = None
        plan["candidateSha256"] = None
    if data_target.exists() and plan["dataTargetSha256"] == data_sha:
        plan["dataAction"] = "keep_data"
    elif data_target.exists():
        plan["dataAction"] = "replace_data"
    else:
        plan["dataAction"] = "add_data"
    return plan


def restore_backup(backup_dir: pathlib.Path, project_root: pathlib.Path | None, dry_run: bool) -> dict:
    manifest_path = backup_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"backup manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    root = project_root or pathlib.Path(manifest["projectRoot"])
    results = []
    for ent in manifest["entries"]:
        rel = ent["rel"]
        current = root / rel
        backup_file = backup_dir / "files" / rel
        item = {"rel": rel, "existedBefore": ent["existedBefore"], "action": None}
        if dry_run:
            item["action"] = "would_restore" if ent["existedBefore"] else "would_delete"
        else:
            if ent["existedBefore"]:
                current.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(backup_file, current)
                item["action"] = "restored"
                item["sha256"] = sha256_file(current)
            else:
                if current.exists():
                    current.unlink()
                    item["action"] = "deleted"
                else:
                    item["action"] = "absent_already"
        results.append(item)
    return {"backupDir": str(backup_dir), "projectRoot": str(root), "dryRun": dry_run, "entries": results}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="BoGarmentFit safe installer (default dry-run)")
    ap.add_argument("--dry-run", action="store_true", help="explicit dry run (default behaviour)")
    ap.add_argument("--apply", action="store_true", help="actually install (backup first)")
    ap.add_argument("--restore-backup", metavar="DIR")
    ap.add_argument("--project-root", metavar="DIR")
    ap.add_argument("--backup-root", metavar="DIR", help="override backup directory root (default Stage/Characters/BoGarmentFit/Backups; used by sandbox checks)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    # Default = dry-run. --dry-run always wins over --apply.
    do_apply = bool(args.apply) and not bool(args.dry_run)

    # --restore-backup performs the rollback by default; --dry-run previews it.
    if args.restore_backup:
        try:
            res = restore_backup(pathlib.Path(args.restore_backup), pathlib.Path(args.project_root) if args.project_root else None, bool(args.dry_run))
        except Exception as ex:
            print(f"RESTORE_ERROR: {ex}", file=sys.stderr)
            return 4
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(("RESTORE_DRYRUN" if args.dry_run else "RESTORE_OK"), res["backupDir"], "project", res["projectRoot"])
            for e in res["entries"]:
                print(" ", e["rel"], "->", e["action"], e.get("sha256", ""))
        return 0

    try:
        root = pathlib.Path(args.project_root).resolve() if args.project_root else find_project_root(HERE)
        plan = plan_install(root)
    except Exception as ex:
        print(f"INSTALL_ERROR: {ex}", file=sys.stderr)
        return 4

    if plan["state"] == "conflict":
        if args.json:
            print(json.dumps({"ok": False, "state": "conflict", "plan": plan}, ensure_ascii=False, indent=2))
        else:
            print("CONFLICT: current ThreeBodyBoWardrobe.inl matches neither baseline, CompanionFlow sameframe candidate,")
            print("          nor an already-installed BoGarmentFit candidate. Nothing changed.")
            print("  current     :", plan["currentSha256"])
            print("  baseline    :", plan["baselineSha256"])
            print("  companionflw:", plan["companionFlowSameframeSha256"])
            print("  standalone  :", sha256_file(STAGE / 'Candidate/Source/ThreeBody/ThreeBodyBoWardrobe.inl'))
            print("  merged      :", sha256_file(STAGE / 'Candidate/WithCompanionFlowSameframe/Source/ThreeBody/ThreeBodyBoWardrobe.inl'))
        return 3
    if plan["state"] == "installed_standalone" and plan["dataAction"] == "keep_data":
        plan["alreadyInstalled"] = True
    elif plan["state"] == "installed_merged" and plan["dataAction"] == "keep_data":
        plan["alreadyInstalled"] = True
    else:
        plan["alreadyInstalled"] = False

    if not do_apply:
        if args.json:
            print(json.dumps({"ok": True, "dryRun": True, "alreadyInstalled": plan["alreadyInstalled"], "plan": plan}, ensure_ascii=False, indent=2))
        else:
            print("DRYRUN (no files written):", "alreadyInstalled=", plan["alreadyInstalled"])
            print("  state       :", plan["state"])
            print("  sourceAction:", plan["sourceAction"], "candidateSha=", plan["candidateSha256"])
            print("  dataAction  :", plan["dataAction"], "target=", plan["dataTarget"])
            print("  backup dir  : Stage/Characters/BoGarmentFit/Backups/<timestamp>/ (created only on --apply)")
        return 0

    if plan["alreadyInstalled"]:
        if args.json:
            print(json.dumps({"ok": True, "alreadyInstalled": True, "plan": plan}, ensure_ascii=False, indent=2))
        else:
            print("ALREADY_INSTALLED: source and data already match stage artifacts; nothing changed.")
        return 0

    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_root = pathlib.Path(args.backup_root).resolve() if args.backup_root else (STAGE / "Backups")
    backup_dir = backup_root / stamp
    n = 1
    while backup_dir.exists():
        backup_dir = backup_root / f"{stamp}_{n}"; n += 1
    entries = []
    writes = []
    if plan["sourceAction"] in ("install_standalone", "install_merged"):
        writes.append((pathlib.Path(plan["target"]), pathlib.Path(plan["candidate"]), TARGET_REL))
    if plan["dataAction"] in ("add_data", "replace_data"):
        writes.append((pathlib.Path(plan["dataTarget"]), STAGE_DATA, DATA_TARGET_REL))
    # backup first (all files that will be written)
    for dst, src, rel in writes:
        ent = {"rel": rel, "existedBefore": dst.exists(), "beforeSha256": sha256_file(dst) if dst.exists() else None,
               "afterSha256": sha256_file(src), "afterBytes": src.stat().st_size}
        if dst.exists():
            bf = backup_dir / "files" / rel
            bf.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(dst, bf)
        entries.append(ent)
    manifest = {
        "tool": "BoGarmentFit/install_bo_garmentfit.py", "createdAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "projectRoot": str(root), "stateBefore": plan["state"], "sourceAction": plan["sourceAction"],
        "dataAction": plan["dataAction"], "entries": entries,
    }
    backup_dir.mkdir(parents=True, exist_ok=True)
    (backup_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    # write files
    for dst, src, rel in writes:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
    # verify post hashes
    for ent in entries:
        cur = root / ent["rel"]
        ent["verifiedSha256"] = sha256_file(cur)
        if ent["verifiedSha256"] != ent["afterSha256"]:
            print(f"INSTALL_ERROR: post-write hash mismatch for {ent['rel']}", file=sys.stderr)
            return 4
    result = {"ok": True, "alreadyInstalled": False, "backupDir": str(backup_dir), "plan": plan, "entries": entries}
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("INSTALL_OK backup=", backup_dir)
        for ent in entries:
            print("  ", ent["rel"], "existedBefore=", ent["existedBefore"], "sha256=", ent["verifiedSha256"], "bytes=", ent["afterBytes"])
        print("  Next: exit PIE; run ONE official Live Coding compile in the resident editor; re-enter PIE.")
        print("  Rollback: python Stage/Characters/BoGarmentFit/Tools/BoGarmentFit/install_bo_garmentfit.py --restore-backup", backup_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
