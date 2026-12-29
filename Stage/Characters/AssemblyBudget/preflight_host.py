#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only host preflight for the Wenwang assembly budget plan.

This script NEVER launches, closes, restarts or touches UnrealEditor, MCP or any window.
It only reads Windows memory counters (GlobalMemoryStatusEx), hashes protected project
files (candidate, Bo, Config, Source, uproject, Tools/OpenEditor.ps1, Stage/Characters/WenwangCast)
and checks the task-owned paths. Optional --output writes a JSON report only where asked.

Memory gate (quantitative):
  asset_compile_available = min(AvailablePhysical, AvailableCommit) - 64 MiB
  (matches FAssetCompilingManager::GetMemoryAvailableForAssetCompilation with no hard limit)

  RED    : AvailablePhysical < 2 GiB OR AvailableCommit < 2 GiB OR asset_compile_available < 2 GiB
  GREEN  : AvailablePhysical >= 4 GiB AND AvailableCommit >= 4 GiB AND asset_compile_available >= 2 GiB
  YELLOW : between RED and GREEN (only with explicit operator acknowledgement; budget profile only)

Rationale: the measured 8192x8192 VT body textures estimated 4481/4609 MiB each; the 2K
non-VT replacement is ~16x fewer pixels (~0.3-0.55 GiB transient build estimate per 2K texture)
and the build script serializes texture/asset compilation and caps async asset compilation
memory at 2 GB. Bo succeeded with ~3.5 GiB of asset-compile headroom even at 8K VT. Therefore:
  - 4 GiB physical + 4 GiB commit = recommended GREEN (~8x single 2K build estimate, >= Bo headroom)
  - 2 GiB physical + 2 GiB commit = hard floor (~4x single 2K build estimate)
  - Walter's OOM happened at 0.36 GiB commit / 0.28 GiB asset-compile headroom.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import pathlib
import sys
import time

DEFAULT_ROOT = pathlib.Path(r"E:\Projects\ThreeBody")

GIB = 1024 ** 3
MIB = 1024 ** 2

EXPECTED = {
    "candidate_rel": "Content/Chaoge/Cast/MHC_Wenwang_Candidate.uasset",
    "candidate_bytes": 146662465,
    "candidate_sha256": "b0309cc2347bdecb3e658c03d19be56fa00426eabbe10478faffd368305c3d09",
    "bo_candidate_rel": "Content/Chaoge/Cast/MHC_Bo_Candidate.uasset",
    "bo_candidate_bytes": 146489824,
    "bo_candidate_sha256": "7b0078923378b8a19287b48d71cb36ed9af7f374a9e2d6f560283013e6963e5a",
    "bo_tree_rel": "Content/Chaoge/Cast/MH_Bo_Optimized",
    "bo_tree_files": 250,
    "bo_tree_bytes": 493912128,
    "build_rel": "Content/Chaoge/Cast/MH_Wenwang_Optimized",
    "budget_rel": "Content/Chaoge/Cast/AssemblyBudget",
}

HARD_PHYS = 2 * GIB
HARD_COMMIT = 2 * GIB
HARD_ASSET = 2 * GIB
GREEN_PHYS = 4 * GIB
GREEN_COMMIT = 4 * GIB
GREEN_ASSET = 2 * GIB


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def read_memory():
    st = MEMORYSTATUSEX()
    st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    ok = ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
    if not ok:
        raise OSError("GlobalMemoryStatusEx failed: %s" % ctypes.get_last_error())
    avail_phys = int(st.ullAvailPhys)
    avail_commit = int(st.ullAvailPageFile)  # available commit charge (commit limit - committed)
    asset_avail = max(0, min(avail_phys, avail_commit) - 64 * MIB)
    return {
        "total_physical_bytes": int(st.ullTotalPhys),
        "available_physical_bytes": avail_phys,
        "commit_limit_bytes": int(st.ullTotalPageFile),
        "committed_bytes": int(st.ullTotalPageFile) - avail_commit,
        "available_commit_bytes": avail_commit,
        "memory_load_percent": int(st.dwMemoryLoad),
        "asset_compile_available_bytes": asset_avail,
        "total_physical_gib": round(st.ullTotalPhys / GIB, 3),
        "available_physical_gib": round(avail_phys / GIB, 3),
        "available_commit_gib": round(avail_commit / GIB, 3),
        "asset_compile_available_mib": round(asset_avail / MIB, 1),
    }


def sha256_file(path: pathlib.Path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def hash_file_entry(root: pathlib.Path, rel: str):
    p = root / rel
    if not p.is_file():
        return {"exists": False, "bytes": 0, "sha256": None}
    return {"exists": True, "bytes": p.stat().st_size, "sha256": sha256_file(p)}


def tree_digest(root: pathlib.Path, rel_dir: str):
    base = root / rel_dir
    if not base.is_dir():
        return {"exists": False, "files": 0, "bytes": 0, "combined_sha256": None}
    files = sorted(p for p in base.rglob("*") if p.is_file())
    h = hashlib.sha256()
    total = 0
    for p in files:
        rel = p.relative_to(base).as_posix()
        fh = sha256_file(p)
        size = p.stat().st_size
        total += size
        h.update(rel.encode("utf-8") + b"\n" + str(size).encode("ascii") + b"\n" + fh.encode("ascii") + b"\n")
    return {
        "exists": True,
        "files": len(files),
        "bytes": total,
        "combined_sha256": h.hexdigest(),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Read-only host memory/hash preflight for AssemblyBudget")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--output", default="")
    ap.add_argument("--exit-zero", action="store_true", help="always return 0 after writing report")
    ap.add_argument("--skip-tree-hashes", action="store_true", help="skip Bo tree full hash (faster)")
    args = ap.parse_args()
    root = pathlib.Path(args.root)
    report = {
        "schema": 1,
        "tool": "Stage/Characters/AssemblyBudget/preflight_host.py",
        "read_only": True,
        "at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime()),
        "root": str(root),
        "note": "No UE/MCP/process action is performed by this script.",
    }

    try:
        report["memory"] = read_memory()
        mem = report["memory"]
        hard_ok = (
            mem["available_physical_bytes"] >= HARD_PHYS
            and mem["available_commit_bytes"] >= HARD_COMMIT
            and mem["asset_compile_available_bytes"] >= HARD_ASSET
        )
        green_ok = (
            mem["available_physical_bytes"] >= GREEN_PHYS
            and mem["available_commit_bytes"] >= GREEN_COMMIT
            and mem["asset_compile_available_bytes"] >= GREEN_ASSET
        )
        if not hard_ok:
            decision = "RED_DO_NOT_BUILD"
        elif green_ok:
            decision = "GREEN_RECOMMENDED"
        else:
            decision = "YELLOW_OPERATOR_ACK_REQUIRED"
        report["memory_gate"] = {
            "decision": decision,
            "hard_floor": {
                "available_physical_gib": HARD_PHYS / GIB,
                "available_commit_gib": HARD_COMMIT / GIB,
                "asset_compile_available_gib": HARD_ASSET / GIB,
                "pass": hard_ok,
            },
            "recommended_green": {
                "available_physical_gib": GREEN_PHYS / GIB,
                "available_commit_gib": GREEN_COMMIT / GIB,
                "asset_compile_available_gib": GREEN_ASSET / GIB,
                "pass": green_ok,
            },
            "formula": "asset_compile_available = min(AvailablePhysical, AvailableCommit) - 64 MiB",
        }
    except Exception as exc:
        report["memory_error"] = repr(exc)
        report["memory_gate"] = {"decision": "RED_DO_NOT_BUILD", "error": repr(exc)}

    files = {}
    for key, rel in (
        ("candidate", EXPECTED["candidate_rel"]),
        ("bo_candidate", EXPECTED["bo_candidate_rel"]),
    ):
        files[key] = hash_file_entry(root, rel)
    files["uproject"] = hash_file_entry(root, "ThreeBody.uproject")
    files["open_editor_ps1"] = hash_file_entry(root, "Tools/OpenEditor.ps1")
    config_files = sorted((root / "Config").rglob("*")) if (root / "Config").is_dir() else []
    no_config_expected = set()
    files["config_files"] = {
        p.relative_to(root / "Config").as_posix(): {
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
        }
        for p in config_files
        if p.is_file()
    }
    files["source_tree"] = tree_digest(root, "Source")
    files["stage_wenwangcast_tree"] = tree_digest(root, "Stage/Characters/WenwangCast")
    report["protected"] = files

    bo_tree = {"exists": False, "files": 0, "bytes": 0, "combined_sha256": None}
    if not args.skip_tree_hashes:
        bo_tree = tree_digest(root, EXPECTED["bo_tree_rel"])
    else:
        base = root / EXPECTED["bo_tree_rel"]
        if base.is_dir():
            ff = [p for p in base.rglob("*") if p.is_file()]
            bo_tree = {
                "exists": True,
                "files": len(ff),
                "bytes": sum(p.stat().st_size for p in ff),
                "combined_sha256": "SKIPPED",
            }
    report["bo_tree"] = bo_tree

    build_dir = root / EXPECTED["build_rel"]
    budget_dir = root / EXPECTED["budget_rel"]
    report["task_paths"] = {
        "build_root_abs": str(build_dir),
        "build_root_exists": build_dir.exists(),
        "budget_root_abs": str(budget_dir),
        "budget_root_exists": budget_dir.exists(),
        "budget_asset_files": sorted(
            p.relative_to(budget_dir).as_posix() for p in budget_dir.rglob("*") if p.is_file()
        ) if budget_dir.is_dir() else [],
    }

    checks = {
        "candidate_exists_bytes_match": (
            files["candidate"]["exists"]
            and files["candidate"]["bytes"] == EXPECTED["candidate_bytes"]
        ),
        "candidate_sha256_match": files["candidate"]["sha256"] == EXPECTED["candidate_sha256"],
        "bo_candidate_exists_bytes_match": (
            files["bo_candidate"]["exists"]
            and files["bo_candidate"]["bytes"] == EXPECTED["bo_candidate_bytes"]
        ),
        "bo_candidate_sha256_match": files["bo_candidate"]["sha256"] == EXPECTED["bo_candidate_sha256"],
        "bo_tree_count_bytes_match": (
            bo_tree.get("exists")
            and bo_tree.get("files") == EXPECTED["bo_tree_files"]
            and bo_tree.get("bytes") == EXPECTED["bo_tree_bytes"]
        ),
        "uproject_exists": files["uproject"]["exists"],
        "open_editor_ps1_exists": files["open_editor_ps1"]["exists"],
        "build_root_absent": not report["task_paths"]["build_root_exists"],
    }
    report["checks"] = checks
    report["all_protected_checks_ok"] = all(
        checks[k] for k in (
            "candidate_exists_bytes_match",
            "candidate_sha256_match",
            "bo_candidate_exists_bytes_match",
            "bo_candidate_sha256_match",
            "bo_tree_count_bytes_match",
            "uproject_exists",
            "open_editor_ps1_exists",
        )
    )
    report["budget_assets_prepared"] = len(report["task_paths"]["budget_asset_files"]) >= 3
    report["ready_for_budget_build"] = bool(
        report.get("memory_gate", {}).get("decision") in ("GREEN_RECOMMENDED", "YELLOW_OPERATOR_ACK_REQUIRED")
        and report["all_protected_checks_ok"]
        and checks["build_root_absent"]
        and report["budget_assets_prepared"]
    )

    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        out = pathlib.Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n", encoding="utf-8")
    if args.json or not args.output:
        print(text)
    else:
        print("wrote", args.output)
    if args.exit_zero:
        return 0
    decision = report.get("memory_gate", {}).get("decision")
    if decision == "GREEN_RECOMMENDED" and report["ready_for_budget_build"]:
        return 0
    if decision == "YELLOW_OPERATOR_ACK_REQUIRED":
        return 2
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
