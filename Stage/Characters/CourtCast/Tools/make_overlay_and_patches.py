#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build CourtCast overlay copies and minimal unified patches, then run an in-Stage
git-apply/rollback drill. Writes only under Stage/Characters/CourtCast.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
REPO = STAGE.parents[2]
BASE_CPP = STAGE / "Baseline" / "Source" / "ThreeBody" / "ThreeBodyWorldDirector.cpp"
OVERLAY_CPP = STAGE / "Overlay" / "Source" / "ThreeBody" / "ThreeBodyWorldDirector.cpp"
OVERLAY_INL = STAGE / "Overlay" / "Source" / "ThreeBody" / "ThreeBodyCourtCast.inl"
PATCH_DIR = STAGE / "Patches"
SANDBOX = STAGE / "Sandbox"
REPORT = STAGE / "Reports" / "overlay_and_rollback_drill.json"
REL_CPP = "Source/ThreeBody/ThreeBodyWorldDirector.cpp"
REL_INL = "Source/ThreeBody/ThreeBodyCourtCast.inl"


def sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def make_cpp(base: str) -> tuple[str, list[dict]]:
    src = base
    reps = [
        ("include",
         '#include "ThreeBodyGuardPass01.inl"\n',
         '#include "ThreeBodyGuardPass01.inl"\n#include "ThreeBodyCourtCast.inl"\n'),
        ("reset",
         "\tThreeBodyGuardPass01::ResetDirector(this);\n",
         "\tThreeBodyGuardPass01::ResetDirector(this);\n\tThreeBodyCourtCast::ResetDirector(this);\n"),
        ("28_pullers",
         "\t\t\tUSceneComponent* WorkerRoot = NewSceneChild(SceneRoot, FVector(Wx, Wz, GyW), FRotator(0.0f, YawDeg, 0.0f));\n\t\t\tBuildFigureParts(WorkerRoot, 4);\n",
         "\t\t\tUSceneComponent* WorkerRoot = NewSceneChild(SceneRoot, FVector(Wx, Wz, GyW), FRotator(0.0f, YawDeg, 0.0f));\n\t\t\tThreeBodyCourtCast::AddRopeGuard(this, WorkerRoot, S, J);\n"),
        ("warehouse_guard",
         "\t// 干仓甲士\n\tconst float GyG = ThreeBody::TerrainHeightM(502.0f, -265.0f);\n\tCreateFigure(EThreeBodyFigure::Guard, 2, FVector(502.0f, -265.0f, GyG), JsYawToUeDeg(-2.3f));\n",
         "\t// 干仓守兵：CourtCast 真实资产（保留 FigureRoots[3] 与肖像光标签语义；不动纣王/洞门既有守兵）\n\tconst float GyG = ThreeBody::TerrainHeightM(502.0f, -265.0f);\n\tUSceneComponent* WarehouseRoot = NewSceneChild(SceneRoot, FVector(502.0f, -265.0f, GyG), FRotator(0.0f, JsYawToUeDeg(-2.3f), 0.0f));\n\tif (FigureRoots.Num() < 4) FigureRoots.SetNum(4);\n\tFigureRoots[3] = WarehouseRoot;\n\tThreeBodyPortraitLight::TagFigureRoot(WarehouseRoot, 3);\n\tThreeBodyCourtCast::AddWarehouseGuard(this, WarehouseRoot);\n"),
        ("tick",
         "\tThreeBodyGuardPass01::Tick(this, Time, DeltaTime, FocusCm);\n",
         "\tThreeBodyGuardPass01::Tick(this, Time, DeltaTime, FocusCm);\n\tThreeBodyCourtCast::Tick(this, Time, DeltaTime, FocusCm);\n"),
    ]
    meta = []
    for name, old, new in reps:
        n = src.count(old)
        if n != 1:
            raise RuntimeError(f"replacement {name} expected 1 occurrence, got {n}")
        src = src.replace(old, new)
        meta.append({"name": name, "old_sha_prefix": sha_bytes(old.encode("utf-8"))[:12], "new_sha_prefix": sha_bytes(new.encode("utf-8"))[:12]})
    return src, meta


def unified_new_file(path: str, text: str) -> str:
    lines = text.splitlines(keepends=True)
    out = [f"diff --git a/{path} b/{path}\n", "new file mode 100644\n", "--- /dev/null\n", f"+++ b/{path}\n"]
    out.append(f"@@ -0,0 +1,{len(lines)} @@\n")
    for l in lines:
        out.append("+" + l)
    return "".join(out)


def unified_edit(path: str, old: str, new: str) -> str:
    diff = difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True),
                                fromfile=f"a/{path}", tofile=f"b/{path}", n=3)
    return f"diff --git a/{path} b/{path}\n" + "".join(diff)


def main():
    base = BASE_CPP.read_text(encoding="utf-8")
    overlay, meta = make_cpp(base)
    OVERLAY_CPP.parent.mkdir(parents=True, exist_ok=True)
    OVERLAY_CPP.write_text(overlay, encoding="utf-8", newline="")
    inl_text = OVERLAY_INL.read_text(encoding="utf-8")
    PATCH_DIR.mkdir(parents=True, exist_ok=True)
    p_cpp = unified_edit(REL_CPP, base, overlay)
    p_inl = unified_new_file(REL_INL, inl_text)
    (PATCH_DIR / "01_ThreeBodyCourtCast.inl.patch").write_text(p_inl, encoding="utf-8", newline="")
    (PATCH_DIR / "02_ThreeBodyWorldDirector.cpp.patch").write_text(p_cpp, encoding="utf-8", newline="")
    (PATCH_DIR / "CourtCast_combined.patch").write_text(p_inl + p_cpp, encoding="utf-8", newline="")

    # In-Stage apply + rollback drill (never touches the real repo). Unique run dir avoids Windows read-only .git cleanup.
    run_dir = SANDBOX / ("drill_" + time.strftime("%Y%m%d_%H%M%S"))
    if run_dir.exists():
        run_dir = SANDBOX / ("drill_" + time.strftime("%Y%m%d_%H%M%S") + "_b")
    (run_dir / "A").mkdir(parents=True)
    (run_dir / "A" / "Source" / "ThreeBody").mkdir(parents=True)
    shutil.copy2(BASE_CPP, run_dir / "A" / REL_CPP)
    shutil.copy2(BASE_CPP, run_dir / "Original_cpp.bin")
    base_sha = sha_bytes(base.encode("utf-8"))
    # Use python difflib patcher? git apply is more authoritative: init a throwaway git repo inside Sandbox/A.
    def run(cmd, cwd):
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    code, msg_init = run(["git", "init", "-q"], run_dir / "A")
    code_add, msg_add = run(["git", "add", "-A"], run_dir / "A")
    code_check, msg_check = run(["git", "apply", "--check", str(PATCH_DIR / "CourtCast_combined.patch")], run_dir / "A")
    code_apply, msg_apply = run(["git", "apply", str(PATCH_DIR / "CourtCast_combined.patch")], run_dir / "A")
    applied_ok = False
    applied_sha_cpp = ""
    applied_sha_inl = ""
    if code_apply == 0:
        applied_cpp = (run_dir / "A" / REL_CPP).read_text(encoding="utf-8")
        applied_inl = (run_dir / "A" / REL_INL).read_text(encoding="utf-8")
        applied_ok = (applied_cpp == overlay and applied_inl == inl_text)
        applied_sha_cpp = sha_bytes(applied_cpp.encode("utf-8"))
        applied_sha_inl = sha_bytes(applied_inl.encode("utf-8"))
    # Rollback drill: restore CPP from baseline copy, remove newly added inl.
    shutil.copy2(run_dir / "Original_cpp.bin", run_dir / "A" / REL_CPP)
    inl_sandbox = run_dir / "A" / REL_INL
    if inl_sandbox.exists():
        inl_sandbox.unlink()
    rolled_back_ok = (sha_bytes((run_dir / "A" / REL_CPP).read_bytes()) == base_sha) and (not inl_sandbox.exists())
    report = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "stage": "CourtCast",
        "baseline_cpp_sha256": base_sha,
        "overlay_cpp_sha256": sha_bytes(overlay.encode("utf-8")),
        "overlay_inl_sha256": sha_bytes(inl_text.encode("utf-8")),
        "overlay_cpp_bytes": len(overlay.encode("utf-8")),
        "overlay_inl_bytes": len(inl_text.encode("utf-8")),
        "replacements": meta,
        "cpp_changed_lines": sum(1 for l in p_cpp.splitlines() if l.startswith(("+", "-")) and not l.startswith(("+++", "---"))),
        "patch_files": {
            "01_ThreeBodyCourtCast.inl.patch": sha_bytes(p_inl.encode("utf-8")),
            "02_ThreeBodyWorldDirector.cpp.patch": sha_bytes(p_cpp.encode("utf-8")),
            "CourtCast_combined.patch": sha_bytes((p_inl + p_cpp).encode("utf-8")),
        },
        "sandbox": {
            "path": str(run_dir.relative_to(REPO)).replace("\\", "/"),
            "git_init_ok": code == 0,
            "git_add_ok": code_add == 0,
            "git_apply_check_rc": code_check,
            "git_apply_check_msg": msg_check.strip(),
            "git_apply_rc": code_apply,
            "git_apply_msg": msg_apply.strip(),
            "applied_matches_overlay": applied_ok,
            "applied_cpp_sha256": applied_sha_cpp,
            "applied_inl_sha256": applied_sha_inl,
            "rollback_restored_baseline_hash": rolled_back_ok,
        },
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))
    if not (code_check == 0 and code_apply == 0 and applied_ok and rolled_back_ok):
        sys.exit(1)


if __name__ == "__main__":
    main()
