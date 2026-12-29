#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Safe installer / rollback for the minimal ElderGarments C++ hook (default dry-run).

Usage:
  python -B Stage/Characters/ElderGarments/Tools/install_elder_garments.py            # dry-run (no writes outside Stage/Characters/ElderGarments)
  python -B Stage/Characters/ElderGarments/Tools/install_elder_garments.py --apply    # only after user/session approval, outside PIE
  python -B Stage/Characters/ElderGarments/Tools/install_elder_garments.py --restore-backup Stage/Characters/ElderGarments/Backups/<stamp>

Prerequisite: Stage/Characters/WenwangCast overlay (`ThreeBodyWenwang.inl`) is already installed (its patch 01).
If missing, refuses with exit code 3 and does not write anything.  Backups are byte-exact; rollback does not
depend on git reverse-apply (CRLF conversion is avoided by restoring saved bytes).
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parents[2]
SRC = ROOT / "Source" / "ThreeBody"
PATCH = STAGE / "Patches" / "01_ThreeBodyWenwang.elder_garments.patch"
OVERLAY = STAGE / "Overlay" / "Source" / "ThreeBody" / "ThreeBodyWenwangElderGarments.inl"
BASELINE = STAGE / "Baseline" / "WenwangCastOverlay" / "ThreeBodyWenwang.inl"
CANDIDATE = STAGE / "Candidate" / "WenwangCastOverlay" / "ThreeBodyWenwang.inl"
TARGET_WENWANG = SRC / "ThreeBodyWenwang.inl"
TARGET_NEW = SRC / "ThreeBodyWenwangElderGarments.inl"
REPORTS = STAGE / "Reports"
SANDBOX = STAGE / "Sandbox"


def sha(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else ""


def git_apply(args, cwd: pathlib.Path, ceiling: pathlib.Path | None = None):
    env = dict(os.environ)
    if ceiling is not None:
        env["GIT_CEILING_DIRECTORIES"] = str(ceiling)
    cmd = ["git", "-c", "core.autocrlf=false", "-c", "core.safecrlf=false", "apply"] + args
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)


def dry_run() -> dict:
    rep = {"mode": "dry-run", "time": time.strftime("%Y-%m-%d %H:%M:%S"), "patch": str(PATCH),
           "patch_sha256": sha(PATCH), "baseline_sha256": sha(BASELINE), "candidate_sha256": sha(CANDIDATE),
           "overlay_sha256": sha(OVERLAY), "target_wenwang_exists": TARGET_WENWANG.exists(),
           "target_new_exists": TARGET_NEW.exists(), "writes_to_source": 0, "checks": [], "ok": False}
    if not TARGET_WENWANG.exists():
        rep["checks"].append({"name": "wenwangcast_prerequisite", "ok": False,
                              "detail": "Source/ThreeBody/ThreeBodyWenwang.inl missing; apply Stage/Characters/WenwangCast/Patches/01_real_wenwang_runtime.patch first"})
        rep["exit_code"] = 3
        return rep
    rep["checks"].append({"name": "wenwangcast_prerequisite", "ok": True, "detail": "ThreeBodyWenwang.inl present"})
    cur = sha(TARGET_WENWANG)
    rep["current_wenwang_sha256"] = cur
    if TARGET_NEW.exists():
        rep["checks"].append({"name": "new_file_absent", "ok": sha(TARGET_NEW) == sha(OVERLAY),
                              "detail": "ThreeBodyWenwangElderGarments.inl already exists"})
    else:
        rep["checks"].append({"name": "new_file_absent", "ok": True, "detail": "not installed yet"})
    # sandbox apply check using current target bytes
    sb = SANDBOX / "installer_dryrun"
    if sb.exists():
        shutil.rmtree(sb)
    (sb / "Source" / "ThreeBody").mkdir(parents=True, exist_ok=True)
    shutil.copy2(TARGET_WENWANG, sb / "Source" / "ThreeBody" / "ThreeBodyWenwang.inl")
    r = git_apply(["--check", str(PATCH)], sb, STAGE)
    rep["checks"].append({"name": "git_apply_check_on_current_bytes", "ok": r.returncode == 0,
                          "detail": (r.stderr or r.stdout).strip()[:400]})
    if r.returncode == 0:
        r2 = git_apply([str(PATCH)], sb, STAGE)
        cand_ok = (sb / "Source" / "ThreeBody" / "ThreeBodyWenwangElderGarments.inl").exists()
        rep["checks"].append({"name": "sandbox_apply_creates_new_file", "ok": r2.returncode == 0 and cand_ok,
                              "detail": (r2.stderr or r2.stdout).strip()[:400]})
    rep["ok"] = all(c["ok"] for c in rep["checks"])
    rep["exit_code"] = 0 if rep["ok"] else 4
    return rep


def apply() -> dict:
    rep = dry_run()
    rep["mode"] = "apply"
    if not rep["ok"]:
        rep["error"] = "precheck failed; refusing to write Source"
        return rep
    stamp = time.strftime("%Y%m%d-%H%M%S")
    bdir = STAGE / "Backups" / stamp
    bdir.mkdir(parents=True, exist_ok=True)
    backup_file = bdir / "ThreeBodyWenwang.inl"
    shutil.copy2(TARGET_WENWANG, backup_file)
    manifest = {"time": stamp, "target": str(TARGET_WENWANG), "backup_sha256": sha(backup_file),
                "pre_sha256": sha(TARGET_WENWANG), "new_file": str(TARGET_NEW), "new_file_existed": TARGET_NEW.exists(),
                "patch_sha256": sha(PATCH), "overlay_sha256": sha(OVERLAY)}
    # install: apply patch to target using git apply with autocrlf off.
    # The patch itself creates ThreeBodyWenwangElderGarments.inl as a new file; pre-copying OVERLAY
    # to TARGET_NEW makes git apply fail ("already exists in working directory").
    r = git_apply([str(PATCH)], ROOT, None)
    if r.returncode != 0:
        # restore immediately
        shutil.copy2(backup_file, TARGET_WENWANG)
        if not manifest["new_file_existed"] and TARGET_NEW.exists():
            TARGET_NEW.unlink()
        manifest["error"] = (r.stderr or r.stdout).strip()[:800]
        (bdir / "backup_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        rep.update({"error": "git apply failed; restored backup", "backup_dir": str(bdir)})
        return rep
    manifest["installed_sha256"] = sha(TARGET_WENWANG)
    manifest["installed_new_sha256"] = sha(TARGET_NEW)
    (bdir / "backup_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    rep.update({"backup_dir": str(bdir), "backup_manifest": manifest})
    return rep


def restore(bdir: pathlib.Path) -> dict:
    rep = {"mode": "restore-backup", "backup_dir": str(bdir), "ok": False, "writes": 0}
    man = json.loads((bdir / "backup_manifest.json").read_text(encoding="utf-8"))
    bfile = bdir / "ThreeBodyWenwang.inl"
    if sha(bfile) != man["backup_sha256"]:
        rep["error"] = "backup file hash mismatch; refusing restore"
        return rep
    target = pathlib.Path(man["target"])
    newf = pathlib.Path(man["new_file"])
    cur = sha(target)
    if cur not in (man.get("installed_sha256"), man.get("pre_sha256")):
        rep["error"] = "current target hash differs from installed/pre state; refusing restore"
        rep["current_sha256"] = cur
        return rep
    shutil.copy2(bfile, target)
    rep["writes"] += 1
    if not man.get("new_file_existed", False) and newf.exists():
        if sha(newf) == man.get("installed_new_sha256") or sha(newf) == man.get("overlay_sha256"):
            newf.unlink()
            rep["writes"] += 1
        else:
            rep["error"] = "new file hash mismatch; kept new file, restored main target"
            return rep
    rep["ok"] = sha(target) == man["pre_sha256"]
    rep["restored_sha256"] = sha(target)
    return rep


def main() -> int:
    args = sys.argv[1:]
    REPORTS.mkdir(exist_ok=True)
    if "--restore-backup" in args:
        bdir = pathlib.Path(args[args.index("--restore-backup") + 1])
        if not bdir.is_absolute():
            bdir = (ROOT / bdir).resolve()
        rep = restore(bdir)
        (REPORTS / "installer_restore.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        return 0 if rep.get("ok") else 5
    rep = apply() if "--apply" in args else dry_run()
    out = REPORTS / ("installer_apply.json" if "--apply" in args else "installer_dryrun.json")
    out.write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(rep, indent=2, ensure_ascii=False))
    if rep.get("ok") or rep.get("installed_sha256"):
        return 0
    return int(rep.get("exit_code", 4))


if __name__ == "__main__":
    raise SystemExit(main())
