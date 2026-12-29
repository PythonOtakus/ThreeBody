#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline rollback rehearsal for IdleRescue (no UE/MCP/PIE/asset mutation).

Part A: byte-level backup restore drill using the real current asset files copied to a
        temp sandbox (simulate a post-apply change, restore from backup, verify SHA-256).
Part B: run the existing ue_idle_rescue_apply.py apply/rollback/idempotent/concurrency
        mock test in an isolated Work/ sandbox by redirecting its STAGE/SANDBOX/REPORTS
        globals, so the offline group's existing Reports/mock_apply_selftest.json is untouched.
"""
from __future__ import annotations

import datetime
import hashlib
import importlib.util
import json
import pathlib
import shutil

REPO = pathlib.Path(r"E:/Projects/ThreeBody")
WORK = REPO / "Stage" / "Animation" / "IdleRescue" / "Work"
BACKUP_DIR = WORK / "backups" / "pre_relay_20261222"
REHEARSAL_DIR = WORK / "rollback_rehearsal"
OUT = REHEARSAL_DIR / "rollback_rehearsal_result.json"


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    if REHEARSAL_DIR.exists():
        shutil.rmtree(REHEARSAL_DIR)
    REHEARSAL_DIR.mkdir(parents=True, exist_ok=True)
    result = {
        "schema": 1,
        "tool": "Stage/Animation/IdleRescue/Work/rollback_rehearsal.py",
        "offline_only": True,
        "real_assets_touched": False,
        "created": datetime.datetime.now().isoformat(timespec="seconds"),
        "backup_dir": BACKUP_DIR.relative_to(REPO).as_posix(),
        "parts": {},
    }
    manifest = json.loads((BACKUP_DIR / "backup_manifest.json").read_text(encoding="utf-8"))
    # ---------------- Part A: real-byte backup restore drill
    drill_dir = REHEARSAL_DIR / "file_restore_drill"
    drill_checks = []
    for rec in manifest.get("backed_up", []):
        if not rec.get("exists"):
            continue
        rel = rec["rel"]
        backup = REPO / rec["backup"]
        live = REPO / rel
        copy = drill_dir / "mutated" / rel
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(backup, copy)
        orig_sha = sha256(copy)
        # Simulate a post-apply change in the sandbox copy only.
        with copy.open("ab") as f:
            f.write(b"__REHEARSAL_MUTATION__")
        mutated_sha = sha256(copy)
        # Simulate rollback by restoring from the verified backup copy.
        shutil.copy2(backup, copy)
        restored_sha = sha256(copy)
        drill_checks.append({
            "rel": rel,
            "backup_sha256": sha256(backup),
            "live_sha256": sha256(live) if live.exists() else None,
            "live_matches_backup_at_rehearsal": live.exists() and sha256(live) == sha256(backup),
            "orig_sha256": orig_sha,
            "simulated_mutated_sha256": mutated_sha,
            "restored_sha256": restored_sha,
            "restore_byte_identical": restored_sha == orig_sha and sha256(backup) == orig_sha,
        })
    result["parts"]["file_restore_drill"] = {
        "pass": all(c["restore_byte_identical"] for c in drill_checks),
        "checks": drill_checks,
        "note": "Real .uasset/.json bytes were backed up and restored only in a temp Work sandbox; originals untouched.",
    }

    # ---------------- Part B: existing apply/rollback mock selftest in isolated sandbox
    mock_test_path = REPO / "Stage" / "Animation" / "IdleRescue" / "Tools" / "test_apply_with_mock.py"
    spec = importlib.util.spec_from_file_location("idle_rescue_mock_test_rehearsal", mock_test_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # defines functions only; main() guarded
    sb = REHEARSAL_DIR / "mock_sandbox_root"
    sb.mkdir(parents=True, exist_ok=True)
    mod.STAGE = sb
    mod.REPORTS = sb / "reports"
    mod.SANDBOX = sb / "mock_sandbox"
    rc = mod.main()
    mock_report_path = mod.REPORTS / "mock_apply_selftest.json"
    mock_report = json.loads(mock_report_path.read_text(encoding="utf-8")) if mock_report_path.exists() else {}
    result["parts"]["mock_apply_rollback_selftest"] = {
        "pass": rc == 0 and bool(mock_report.get("ok")),
        "passed": mock_report.get("passed"),
        "total": mock_report.get("total"),
        "report": mock_report_path.relative_to(REPO).as_posix(),
        "checks": [
            {"name": c.get("name"), "pass": c.get("pass")}
            for c in mock_report.get("checks", [])
        ],
    }
    result["ok"] = bool(
        result["parts"]["file_restore_drill"]["pass"]
        and result["parts"]["mock_apply_rollback_selftest"]["pass"]
    )
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "ok": result["ok"],
        "file_restore_drill_pass": result["parts"]["file_restore_drill"]["pass"],
        "file_restore_checks": len(result["parts"]["file_restore_drill"]["checks"]),
        "mock_apply_rollback_selftest": {
            "pass": result["parts"]["mock_apply_rollback_selftest"]["pass"],
            "passed": result["parts"]["mock_apply_rollback_selftest"]["passed"],
            "total": result["parts"]["mock_apply_rollback_selftest"]["total"],
        },
        "report": OUT.relative_to(REPO).as_posix(),
    }, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
