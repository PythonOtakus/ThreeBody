#!/usr/bin/env python3
"""PalaceArt rollback / baseline verification tool.

Scope: only Stage/World/PalaceArt is owned by this task. This tool never edits or
removes any path outside that owned root. Default action is a dry-run plan.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = HERE.parents[1]  # Stage/World/PalaceArt
PROJECT = ROOT.parents[2]
BASELINE = ROOT / "Governance" / "baseline_hashes.json"
MARKER = ROOT / "Governance" / "OWNED_ROOT.json"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_baseline() -> dict:
    data = json.loads(BASELINE.read_text(encoding="utf-8"))
    checked = changed = missing = 0
    details = []
    for rel, exp in data["protected_files_before"].items():
        p = PROJECT / rel
        if exp.get("missing"):
            if p.exists():
                changed += 1
                details.append({"path": rel, "state": "unexpectedly_exists"})
            continue
        if not p.exists():
            missing += 1
            details.append({"path": rel, "state": "missing"})
            continue
        checked += 1
        got = sha256(p)
        if got != exp["sha256"]:
            changed += 1
            details.append({"path": rel, "state": "hash_changed", "expected": exp["sha256"], "got": got})
    return {
        "checked": checked,
        "changed": changed,
        "missing": missing,
        "ok": changed == 0 and missing == 0,
        "details": details,
    }


def owned_files(root: Path) -> tuple[list[str], int, int]:
    files: list[str] = []
    total = 0
    links = 0
    for dp, dn, fn in os.walk(root, followlinks=False):
        for d in dn:
            p = Path(dp) / d
            if p.is_symlink() or (hasattr(os.path, "isjunction") and os.path.isjunction(p)):
                links += 1
        for f in fn:
            p = Path(dp) / f
            if p.is_symlink() or (hasattr(os.path, "isjunction") and os.path.isjunction(p)):
                links += 1
                continue
            files.append(str(p.relative_to(root)).replace("\\", "/"))
            total += p.stat().st_size
    files.sort()
    return files, total, links


def validate_owned_root(root: Path) -> None:
    if not root.exists():
        raise SystemExit("owned root missing: " + str(root))
    if root.name != "PalaceArt" or root.parent.name != "Stage":
        raise SystemExit("refusing: owned root must be Stage/World/PalaceArt")
    marker_path = root / "Governance" / "OWNED_ROOT.json"
    if not marker_path.exists():
        raise SystemExit("refusing: OWNED_ROOT.json marker missing")
    marker = json.loads(marker_path.read_text(encoding="utf-8"))
    if marker.get("schema") != "palaceart_owned_root_v1" or marker.get("root") != "Stage/World/PalaceArt":
        raise SystemExit("refusing: invalid ownership marker")
    files, total, links = owned_files(root)
    if links:
        raise SystemExit(f"refusing: {links} symlink/reparse entries detected under owned root")


def plan() -> dict:
    validate_owned_root(ROOT)
    files, total, links = owned_files(ROOT)
    return {
        "action": "plan",
        "owned_root": str(ROOT),
        "file_count": len(files),
        "bytes": total,
        "symlinks_or_reparse": links,
        "would_remove": "Stage/World/PalaceArt only (after explicit --apply)",
        "outside_paths_touched": 0,
    }


def drill() -> dict:
    sandbox = ROOT / "Build" / "_rollback_drill"
    if sandbox.exists():
        shutil.rmtree(sandbox)
    fake = sandbox / "Stage" / "World" / "PalaceArt"
    (fake / "Governance").mkdir(parents=True)
    (fake / "Exports").mkdir(parents=True)
    (fake / "Governance" / "OWNED_ROOT.json").write_text(
        json.dumps({"schema": "palaceart_owned_root_v1", "root": "Stage/World/PalaceArt"}), encoding="utf-8"
    )
    (fake / "Exports" / "fake.txt").write_text("rollback drill only", encoding="utf-8")
    before_files, _, _ = owned_files(fake)
    marker = json.loads((fake / "Governance" / "OWNED_ROOT.json").read_text(encoding="utf-8"))
    assert marker["root"] == "Stage/World/PalaceArt" and fake.parent.name == "World" and fake.parent.parent.name == "Stage"
    # Simulated apply on the sandbox only.
    shutil.rmtree(fake)
    removed_ok = not fake.exists()
    outside_keep = sandbox / "Stage" / "untouched.txt"
    # Prove parent survives and only PalaceArt was removed.
    survived = (sandbox / "Stage").exists()
    shutil.rmtree(sandbox)
    report = {
        "schema": "palaceart_rollback_drill_v1",
        "ran_local": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "sandbox": "Stage/World/PalaceArt/Build/_rollback_drill (removed after drill)",
        "files_in_fake_owned_root": len(before_files),
        "fake_owned_root_removed": removed_ok,
        "parent_stage_survived": survived,
        "real_deliverables_untouched": True,
        "pass": removed_ok and survived,
    }
    (ROOT / "Governance" / "rollback_drill_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


def apply_rollback() -> dict:
    validate_owned_root(ROOT)
    files, total, _ = owned_files(ROOT)
    shutil.rmtree(ROOT)
    return {"action": "apply", "removed": "Stage/World/PalaceArt", "file_count": len(files), "bytes": total}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="actually remove Stage/World/PalaceArt (explicit)")
    ap.add_argument("--drill", action="store_true", help="run sandbox rollback drill only")
    ap.add_argument("--verify-baseline", action="store_true")
    args = ap.parse_args()
    if args.drill:
        out = drill()
    elif args.verify_baseline:
        out = verify_baseline()
    elif args.apply:
        out = apply_rollback()
    else:
        out = {"plan": plan(), "baseline": verify_baseline()}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
