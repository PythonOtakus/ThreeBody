#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Delete-new-only rollback for the AssemblyBudget task.

Default is dry-run (no deletes). Only paths created by this task are candidates:
  Content/Chaoge/Cast/AssemblyBudget/**   (dedicated pipeline + baking settings copies)
  Content/Chaoge/Cast/MH_Wenwang_Optimized/** (budget build output)
It REFUSES to delete anything present in the pre-change baseline manifest, and always
refuses Bo / candidate / Config / Source / uproject / engine paths.
Optional --include-logs removes Saved/AssemblyBudget logs only after explicit --execute.

Run only when the operator has decided to restore; this script never touches UE processes.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import time

DEFAULT_ROOT = pathlib.Path(r"E:\Projects\ThreeBody")
TARGETS = {
    "pipeline": ("Content/Chaoge/Cast/AssemblyBudget",),
    "build": ("Content/Chaoge/Cast/MH_Wenwang_Optimized",),
    "logs": ("Saved/AssemblyBudget",),
}
FORBIDDEN_PREFIXES = (
    "Content/Chaoge/Cast/MHC_Wenwang_Candidate.uasset",
    "Content/Chaoge/Cast/MHC_Bo_Candidate.uasset",
    "Content/Chaoge/Cast/MH_Bo_Optimized",
    "Config",
    "Source",
    "Tools/OpenEditor.ps1",
    "Stage/Characters/WenwangCast",
    "Stage/Characters/AssemblyBudget",  # never delete the prepared scripts/reports themselves
    "ThreeBody.uproject",
)


def main() -> int:
    ap = argparse.ArgumentParser(description="Dry-run/execute delete-new-only rollback for AssemblyBudget")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--baseline", default="Saved/WenwangMHC/baseline_manifest.json",
                    help="protected baseline manifest path relative to root")
    ap.add_argument("--targets", choices=("pipeline", "build", "all", "pipeline+build"),
                    default="all")
    ap.add_argument("--include-logs", action="store_true")
    ap.add_argument("--execute", action="store_true", help="actually delete; default dry-run")
    ap.add_argument("--output", default="")
    args = ap.parse_args()
    root = pathlib.Path(args.root)
    baseline_path = pathlib.Path(args.baseline)
    if not baseline_path.is_absolute():
        baseline_path = root / baseline_path
    baseline_files = set()
    if baseline_path.is_file():
        try:
            b = json.loads(baseline_path.read_text(encoding="utf-8"))
            for tree in b.get("protected_trees", {}).values():
                baseline_files.update(k.replace("\\", "/") for k in tree.keys())
        except Exception:
            pass
    if args.targets == "all":
        selected = ("pipeline", "build")
    elif args.targets == "pipeline+build":
        selected = ("pipeline", "build")
    else:
        selected = (args.targets,)
    if args.include_logs:
        selected = tuple(selected) + ("logs",)

    report = {
        "at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime()),
        "root": str(root),
        "mode": "execute" if args.execute else "dry_run",
        "baseline_used": baseline_path.is_file(),
        "selected_targets": list(selected),
        "actions": [],
        "refused": [],
        "ok": True,
    }
    for name in selected:
        for rel in TARGETS[name]:
            norm = rel.replace("\\", "/")
            if any(norm == f.split()[0] or norm.startswith(f.rstrip("/") + "/") or f.startswith(norm + "/")
                   for f in FORBIDDEN_PREFIXES):
                report["refused"].append({"path": rel, "reason": "forbidden protected path"})
                report["ok"] = False
                continue
            if norm in baseline_files or any(bf.startswith(norm + "/") for bf in baseline_files):
                report["refused"].append({"path": rel, "reason": "present in baseline manifest; refusing deletion"})
                report["ok"] = False
                continue
            p = root / rel
            if not p.exists():
                report["actions"].append({"path": rel, "action": "absent"})
                continue
            if p.is_file():
                report["actions"].append({"path": rel, "action": "delete" if args.execute else "would_delete",
                                          "bytes": p.stat().st_size})
                if args.execute:
                    p.unlink()
            elif p.is_dir():
                files = [f for f in p.rglob("*") if f.is_file()]
                total = sum(f.stat().st_size for f in files)
                report["actions"].append({
                    "path": rel,
                    "action": "delete_tree" if args.execute else "would_delete_tree",
                    "files": len(files),
                    "bytes": total,
                })
                if args.execute:
                    shutil.rmtree(p)
            else:
                report["actions"].append({"path": rel, "action": "unknown_type_skipped"})
                report["ok"] = False
    if args.output:
        out = pathlib.Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
