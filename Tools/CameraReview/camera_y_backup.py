#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Exact backup / rollback / rollback-drill helper for the CameraReview Y-axis fix.

Only standard library. Writes only under Saved/CameraReview (or an explicit
--drill-root) unless `restore` is asked to target a real project copy.

Commands:
  backup  Create a timestamped backup directory with exact byte copies,
          SHA-256 hashes, MCP status snapshot and a rollback manifest.
  verify  Verify backup copies against the manifest (optionally compare current).
  restore Restore the backup files into --target-root (default: project root).
  drill   Copy the backup into a sandbox, simulate the planned/actual edit,
          then run the same restore logic on the sandbox and prove that every
          file returns to its exact original SHA-256. Never touches the project.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parent.parent
OUT_ROOT = PROJECT_ROOT / "Saved" / "CameraReview"
DEFAULT_TARGETS = ["Config/DefaultInput.ini", "README.md", "Tools/verify_ue_static.py"]
DEFAULT_NEW_FILES = ["Tools/CameraReview/camera_y_backup.py",
                     "Tools/CameraReview/camera_y_review.py",
                     "Tools/CameraReview/camera_y_runtime_mapping.py",
                     "docs/UE5/CAMERA_Y_RESULT.md"]


def iso_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_rel(rel: str) -> Path:
    p = Path(rel)
    if p.is_absolute() or any(part == ".." for part in p.parts):
        raise ValueError("unsafe relative path: %s" % rel)
    return p


def mcp_status(project_root: Path, expected_pid: int, timeout: float = 30.0) -> Dict[str, Any]:
    rr = str(project_root / "Tools" / "ResidentReview")
    if rr not in sys.path:
        sys.path.insert(0, rr)
    from resident_mcp import ResidentMcpClient, worlds_summary  # type: ignore
    client = ResidentMcpClient("http://127.0.0.1:8000/mcp", expected_pid, timeout).connect()
    return {
        "editorPid": int(client.instance_meta.get("processId")),
        "projectDirectory": client.instance_meta.get("projectDirectory"),
        "engineVersion": client.instance_meta.get("engineVersion"),
        "serverInfo": client.server_info,
        "pieRunning": bool(client.is_pie_running()),
        "worlds": worlds_summary(client.list_worlds()),
    }


def cmd_backup(args: argparse.Namespace) -> int:
    root = Path(args.project_root).resolve()
    targets = [safe_rel(t).as_posix() for t in args.targets]
    out_root = root / "Saved" / "CameraReview"
    out_root.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    backup_dir = out_root / ("backup_%s" % stamp)
    suffix = 1
    while backup_dir.exists():
        backup_dir = out_root / ("backup_%s_%d" % (stamp, suffix))
        suffix += 1
    backup_dir.mkdir(parents=True)

    status: Optional[Dict[str, Any]] = None
    if not args.skip_mcp_status:
        try:
            status = mcp_status(root, args.expected_pid, args.timeout)
        except Exception as exc:
            print(json.dumps({"ok": False, "error": "MCP status check failed: %s" % exc}, ensure_ascii=False))
            return 1
        if args.require_pie_stopped and status.get("pieRunning"):
            print(json.dumps({"ok": False, "error": "PIE is active; refusing backup for a write step",
                              "status": status}, ensure_ascii=False, indent=2))
            return 2
        (backup_dir / "mcp_status_before.json").write_text(
            json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")

    entries: List[Dict[str, Any]] = []
    hash_lines: List[str] = []
    for rel in targets:
        src = root / rel
        if not src.is_file():
            print(json.dumps({"ok": False, "error": "missing target: %s" % rel}, ensure_ascii=False))
            return 1
        raw = src.read_bytes()
        dst = backup_dir / "originals" / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(raw)
        copied = dst.read_bytes()
        src_hash = sha256_bytes(raw)
        if copied != raw or sha256_bytes(copied) != src_hash:
            print(json.dumps({"ok": False, "error": "backup copy mismatch: %s" % rel}, ensure_ascii=False))
            return 1
        entries.append({
            "relativePath": rel,
            "original": "originals/" + rel,
            "bytes": len(raw),
            "sha256": src_hash,
            "mtimeUnix": int(src.stat().st_mtime),
        })
        hash_lines.append("%s  originals/%s" % (src_hash, rel))

    manifest = {
        "schema": 1,
        "kind": "ThreeBody CameraReview exact backup",
        "createdAt": iso_now(),
        "projectRoot": str(root),
        "editorPidExpected": int(args.expected_pid),
        "mcpStatusBefore": status,
        "targets": entries,
        "plannedNewFiles": DEFAULT_NEW_FILES,
        "rollback": {
            "tool": "Tools/CameraReview/camera_y_backup.py",
            "command": "python Tools\\CameraReview\\camera_y_backup.py restore --backup <this backup dir>",
            "note": "Restores only the files listed in targets to their exact original bytes and verifies SHA-256. "
                    "New files listed in plannedNewFiles are not deleted automatically; remove only the ones actually created.",
        },
    }
    (backup_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (backup_dir / "HASHES.sha256").write_text("\n".join(hash_lines) + "\n", encoding="utf-8")
    print(json.dumps({
        "ok": True,
        "backupDir": str(backup_dir),
        "manifest": str(backup_dir / "manifest.json"),
        "targets": entries,
        "mcpStatus": status,
    }, ensure_ascii=False, indent=2))
    return 0


def load_manifest(backup_dir: Path) -> Dict[str, Any]:
    mp = backup_dir / "manifest.json"
    if not mp.is_file():
        raise RuntimeError("manifest.json not found in %s" % backup_dir)
    return json.loads(mp.read_text(encoding="utf-8"))


def verify_backup_copy(backup_dir: Path, manifest: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows = []
    for t in manifest.get("targets", []):
        rel = safe_rel(t["relativePath"]).as_posix()
        src = backup_dir / "originals" / rel
        if not src.is_file():
            raise RuntimeError("backup copy missing: %s" % src)
        data = src.read_bytes()
        h = sha256_bytes(data)
        if h != t["sha256"]:
            raise RuntimeError("backup copy hash mismatch for %s: %s != %s" % (rel, h, t["sha256"]))
        rows.append({"relativePath": rel, "bytes": len(data), "sha256": h})
    return rows


def restore_into(backup_dir: Path, manifest: Dict[str, Any], target_root: Path) -> List[Dict[str, Any]]:
    backup_rows = verify_backup_copy(backup_dir, manifest)
    target_root = target_root.resolve()
    results = []
    for t, b in zip(manifest["targets"], backup_rows):
        rel = safe_rel(t["relativePath"])
        src = backup_dir / "originals" / rel.as_posix()
        dst = target_root / rel
        before_hash = sha256_file(dst) if dst.is_file() else None
        dst.parent.mkdir(parents=True, exist_ok=True)
        # Exact byte write, then re-read and verify.
        data = src.read_bytes()
        tmp = dst.with_name(dst.name + ".camera_restore_tmp")
        tmp.write_bytes(data)
        os.replace(tmp, dst)
        after_hash = sha256_file(dst)
        ok = after_hash == t["sha256"] and dst.read_bytes() == src.read_bytes()
        results.append({
            "relativePath": rel.as_posix(),
            "target": str(dst),
            "beforeSha256": before_hash,
            "afterSha256": after_hash,
            "expectedSha256": t["sha256"],
            "changed": before_hash != after_hash,
            "ok": bool(ok),
        })
        if not ok:
            raise RuntimeError("restore verification failed for %s" % rel.as_posix())
    return results


def cmd_verify(args: argparse.Namespace) -> int:
    backup_dir = Path(args.backup).resolve()
    manifest = load_manifest(backup_dir)
    rows = verify_backup_copy(backup_dir, manifest)
    current = []
    if args.compare_current:
        root = Path(args.target_root).resolve() if args.target_root else PROJECT_ROOT
        for t in manifest["targets"]:
            rel = safe_rel(t["relativePath"])
            p = root / rel
            cur = sha256_file(p) if p.is_file() else None
            current.append({"relativePath": rel.as_posix(), "currentSha256": cur,
                            "matchesOriginal": cur == t["sha256"]})
    print(json.dumps({"ok": True, "backupDir": str(backup_dir), "backupCopies": rows,
                      "currentComparison": current}, ensure_ascii=False, indent=2))
    return 0


def cmd_restore(args: argparse.Namespace) -> int:
    backup_dir = Path(args.backup).resolve()
    manifest = load_manifest(backup_dir)
    target_root = Path(args.target_root).resolve() if args.target_root else PROJECT_ROOT.resolve()
    results = restore_into(backup_dir, manifest, target_root)
    report = {
        "ok": True,
        "action": "restore",
        "timestamp": iso_now(),
        "backupDir": str(backup_dir),
        "targetRoot": str(target_root),
        "results": results,
    }
    if args.report:
        rp = Path(args.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        report["report"] = str(rp)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def cmd_drill(args: argparse.Namespace) -> int:
    backup_dir = Path(args.backup).resolve()
    manifest = load_manifest(backup_dir)
    verify_backup_copy(backup_dir, manifest)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    drill_root = (Path(args.drill_root).resolve() if args.drill_root
                  else (PROJECT_ROOT / "Saved" / "CameraReview" / ("rollback_drill_%s" % stamp)).resolve())
    sandbox = drill_root / "sandbox"
    sandbox.mkdir(parents=True, exist_ok=True)

    # Real project files before drill (must remain untouched by the sandbox restore).
    real_before = {}
    for t in manifest["targets"]:
        rel = safe_rel(t["relativePath"])
        p = PROJECT_ROOT / rel
        real_before[rel.as_posix()] = sha256_file(p) if p.is_file() else None

    # 1) Seed sandbox with exact originals.
    for t in manifest["targets"]:
        rel = safe_rel(t["relativePath"])
        dst = sandbox / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes((backup_dir / "originals" / rel).read_bytes())

    # 2) Produce a mutated copy, either from --mutated-root (actual current project)
    #    or a fabricated mutation of Config/DefaultInput.ini.
    mutation_notes: List[Dict[str, Any]] = []
    mutated_root = Path(args.mutated_root).resolve() if args.mutated_root else None
    if mutated_root:
        for t in manifest["targets"]:
            rel = safe_rel(t["relativePath"])
            src = mutated_root / rel
            if not src.is_file():
                raise RuntimeError("mutated source missing: %s" % src)
            (sandbox / rel).write_bytes(src.read_bytes())
        mutation_notes.append({"source": "copied actual files from %s" % mutated_root})
    else:
        for t in manifest["targets"]:
            rel = safe_rel(t["relativePath"])
            p = sandbox / rel
            data = p.read_bytes()
            if rel.as_posix() == "Config/DefaultInput.ini":
                old = b"+AxisMappings=(AxisName=\"LookUp\",Scale=-1.000000,Key=MouseY)"
                new = b"+AxisMappings=(AxisName=\"LookUp\",Scale=1.000000,Key=MouseY)"
                if old in data:
                    p.write_bytes(data.replace(old, new, 1))
                    mutation_notes.append({"relativePath": rel.as_posix(),
                                           "simulatedEdit": "LookUp MouseY Scale -1.000000 -> 1.000000"})
                else:
                    p.write_bytes(data + b"\n; camera_y rollback drill marker\n")
                    mutation_notes.append({"relativePath": rel.as_posix(),
                                           "simulatedEdit": "appended drill marker"})
        if not any(True for _ in mutation_notes):
            raise RuntimeError("no mutation simulated")

    mutated = []
    for t in manifest["targets"]:
        rel = safe_rel(t["relativePath"])
        h = sha256_file(sandbox / rel)
        mutated.append({"relativePath": rel.as_posix(), "sandboxSha256": h,
                        "originalSha256": t["sha256"], "differsFromOriginal": h != t["sha256"]})
    if not any(m["differsFromOriginal"] for m in mutated):
        raise RuntimeError("drill mutation did not change any file")

    # 3) Run the real restore logic against the sandbox only.
    restore_results = restore_into(backup_dir, manifest, sandbox)

    # 4) Verify sandbox equals originals byte-for-byte, and real project untouched.
    restored_checks = []
    all_ok = True
    for t in manifest["targets"]:
        rel = safe_rel(t["relativePath"])
        dst = sandbox / rel
        orig = backup_dir / "originals" / rel
        same_bytes = dst.read_bytes() == orig.read_bytes()
        h = sha256_file(dst)
        ok = same_bytes and h == t["sha256"]
        all_ok = all_ok and ok
        restored_checks.append({"relativePath": rel.as_posix(), "restoredSha256": h,
                                "expectedSha256": t["sha256"], "bytesMatch": same_bytes, "ok": ok})
    real_after = {}
    for t in manifest["targets"]:
        rel = safe_rel(t["relativePath"])
        p = PROJECT_ROOT / rel
        real_after[rel.as_posix()] = sha256_file(p) if p.is_file() else None
    real_untouched = real_before == real_after
    all_ok = all_ok and real_untouched

    report = {
        "ok": bool(all_ok),
        "action": "rollback-drill",
        "timestamp": iso_now(),
        "backupDir": str(backup_dir),
        "drillRoot": str(drill_root),
        "sandbox": str(sandbox),
        "mutatedRoot": str(mutated_root) if mutated_root else None,
        "mutationNotes": mutation_notes,
        "sandboxBeforeRestore": mutated,
        "restoreResults": restore_results,
        "sandboxAfterRestore": restored_checks,
        "realProjectHashesBefore": real_before,
        "realProjectHashesAfter": real_after,
        "realProjectUntouched": bool(real_untouched),
    }
    rp = drill_root / "drill_result.json"
    rp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    report["report"] = str(rp)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if all_ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="CameraReview exact backup / rollback / drill")
    sub = parser.add_subparsers(dest="cmd", required=True)

    pb = sub.add_parser("backup")
    pb.add_argument("--project-root", default=str(PROJECT_ROOT))
    pb.add_argument("--targets", nargs="+", default=DEFAULT_TARGETS)
    pb.add_argument("--expected-pid", type=int, default=11876)
    pb.add_argument("--timeout", type=float, default=30.0)
    pb.add_argument("--require-pie-stopped", action="store_true")
    pb.add_argument("--skip-mcp-status", action="store_true")
    pb.set_defaults(func=cmd_backup)

    pv = sub.add_parser("verify")
    pv.add_argument("--backup", required=True)
    pv.add_argument("--compare-current", action="store_true")
    pv.add_argument("--target-root", default=None)
    pv.set_defaults(func=cmd_verify)

    pr = sub.add_parser("restore")
    pr.add_argument("--backup", required=True)
    pr.add_argument("--target-root", default=None)
    pr.add_argument("--report", default=None)
    pr.set_defaults(func=cmd_restore)

    pd = sub.add_parser("drill")
    pd.add_argument("--backup", required=True)
    pd.add_argument("--drill-root", default=None)
    pd.add_argument("--mutated-root", default=None)
    pd.set_defaults(func=cmd_drill)

    args = parser.parse_args()
    try:
        return int(args.func(args))
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
