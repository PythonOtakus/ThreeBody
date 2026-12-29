#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline rollback rehearsal in a sandbox copy inside Stage/Animation/ContactMotion/Work/rollback_rehearsal.
Never modifies formal project files. Verifies apply_patch.py backup/apply/rollback and byte equality.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
REPO = STAGE.parents[2]
WORK = STAGE / "Work" / "rollback_rehearsal"
SANDBOX = WORK / "repo"
BACKUP = WORK / "backup"
REPORT = STAGE / "Reports" / "rollback_rehearsal.json"
MANIFEST = STAGE / "Patches" / "rollback_manifest.json"


def sha(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    if WORK.exists():
        shutil.rmtree(WORK)
    SANDBOX.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    baseline = {}
    for rec in manifest["files"]:
        rel = rec["target"]
        src = REPO / rel
        dst = SANDBOX / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        baseline[rel] = sha(dst)
        assert baseline[rel] == rec["pre_sha256"], rel
    tool = HERE / "apply_patch.py"
    def run(args):
        p = subprocess.run([sys.executable, str(tool)] + args, cwd=str(REPO), capture_output=True, text=True)
        return p.returncode, p.stdout, p.stderr
    steps = {}
    rc, out, err = run(["--apply", "--sandbox", "Work/rollback_rehearsal/repo", "--backup-dir", "Work/rollback_rehearsal/backup"])
    steps["apply"] = {"rc": rc, "stdout": out[-2000:], "stderr": err[-1000:]}
    applied_ok = rc == 0
    post_ok = True
    for rec in manifest["files"]:
        got = sha(SANDBOX / rec["target"])
        if got != rec["post_sha256"]:
            post_ok = False
    rc2, out2, err2 = run(["--rollback", "Work/rollback_rehearsal/backup", "--sandbox", "Work/rollback_rehearsal/repo"])
    steps["rollback"] = {"rc": rc2, "stdout": out2[-2000:], "stderr": err2[-1000:]}
    restored_ok = rc2 == 0
    for rel, exp in baseline.items():
        if sha(SANDBOX / rel) != exp:
            restored_ok = False
    report = {"schema": 1, "kind": "contact_motion_rollback_rehearsal",
              "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
              "sandbox_only": True, "formal_files_touched": False,
              "baseline_hashes": baseline, "steps": steps,
              "apply_ok": bool(applied_ok and post_ok), "post_hashes_ok": post_ok,
              "rollback_ok": bool(restored_ok), "restored_hashes_ok": restored_ok,
              "ok": bool(applied_ok and post_ok and restored_ok)}
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"ok": report["ok"], "apply_ok": report["apply_ok"], "rollback_ok": report["rollback_ok"],
                      "report": str(REPORT)}, ensure_ascii=False, indent=1))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
