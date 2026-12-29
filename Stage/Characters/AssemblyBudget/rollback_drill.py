#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline sandbox drill for rollback_assembly_budget.py (no project paths touched).

Creates a fake project root under a temporary directory and writes:
  - task-new pipeline/build files and logs
  - protected candidate/Bo/Config/Stage files
Then dry-runs and executes rollback and verifies only the task-new files were removed.
Writes Stage/Characters/AssemblyBudget/Reports/rollback_drill.json when --output is given.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
ROLLBACK = HERE / "rollback_assembly_budget.py"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", default="")
    args = ap.parse_args()
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="assembly_budget_drill_"))
    root = tmp / "fake_project"
    try:
        fake = {
            "Content/Chaoge/Cast/MHC_Wenwang_Candidate.uasset": b"candidate",
            "Content/Chaoge/Cast/MHC_Bo_Candidate.uasset": b"bo-candidate",
            "Content/Chaoge/Cast/MH_Bo_Optimized/Bo.uasset": b"bo",
            "Content/Chaoge/Cast/AssemblyBudget/BP_Wenwang_BudgetLow2K.uasset": b"budget-pipeline",
            "Content/Chaoge/Cast/AssemblyBudget/Wenwang_BodyBaking_2K_NoVT.uasset": b"body-settings",
            "Content/Chaoge/Cast/AssemblyBudget/Wenwang_FaceBaking_2K_NoVT.uasset": b"face-settings",
            "Content/Chaoge/Cast/MH_Wenwang_Optimized/Wenwang_UE_Optimized_Low/BP_Wenwang_UE_Optimized_Low.uasset": b"built-bp",
            "Content/Chaoge/Cast/MH_Wenwang_Optimized/Common/Foo.uasset": b"common",
            "Saved/AssemblyBudget/build_budget_low_latest.json": b"{}",
            "Saved/WenwangMHC/baseline_manifest.json": json.dumps({
                "protected_trees": {
                    "Content": {
                        "Content/Chaoge/Cast/MHC_Wenwang_Candidate.uasset": {},
                        "Content/Chaoge/Cast/MHC_Bo_Candidate.uasset": {},
                        "Content/Chaoge/Cast/MH_Bo_Optimized/Bo.uasset": {},
                    }
                }
            }).encode("utf-8"),
            "Config/DefaultEngine.ini": b"config",
            "Stage/Characters/AssemblyBudget/README.md": b"prepared",
            "ThreeBody.uproject": b"{}",
        }
        for rel, data in fake.items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        report = {"at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime()), "sandbox": str(root), "steps": []}

        def run_rollback(extra):
            cp = subprocess.run(
                [sys.executable, str(ROLLBACK), "--root", str(root), "--targets", "pipeline+build"] + extra,
                capture_output=True, text=True, encoding="utf-8")
            return cp.returncode, json.loads(cp.stdout)

        rc, dry = run_rollback([])
        report["steps"].append({"step": "dry_run", "rc": rc, "report": dry})
        same_after_dry = all((root / rel).exists() for rel in fake)
        report["dry_run_deleted_nothing"] = bool(same_after_dry)

        rc2, exe = run_rollback(["--execute"])
        report["steps"].append({"step": "execute", "rc": rc2, "report": exe})
        new_gone = not (root / "Content/Chaoge/Cast/AssemblyBudget").exists() and not (root / "Content/Chaoge/Cast/MH_Wenwang_Optimized").exists()
        protected_kept = all((root / rel).exists() for rel in (
            "Content/Chaoge/Cast/MHC_Wenwang_Candidate.uasset",
            "Content/Chaoge/Cast/MHC_Bo_Candidate.uasset",
            "Content/Chaoge/Cast/MH_Bo_Optimized/Bo.uasset",
            "Saved/AssemblyBudget/build_budget_low_latest.json",
            "Saved/WenwangMHC/baseline_manifest.json",
            "Config/DefaultEngine.ini",
            "Stage/Characters/AssemblyBudget/README.md",
            "ThreeBody.uproject",
        ))
        report["new_outputs_deleted"] = new_gone
        report["protected_preserved"] = protected_kept
        report["source_scripts_present"] = ROLLBACK.is_file()
        report["success"] = bool(rc == 0 and rc2 == 0 and same_after_dry and new_gone and protected_kept)
        text = json.dumps(report, ensure_ascii=False, indent=2)
        if args.output:
            out = pathlib.Path(args.output)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text + "\n", encoding="utf-8")
        print(text)
        return 0 if report["success"] else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
