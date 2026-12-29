#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Post-recovery finalizer (run ONLY after Saved/RecoveryWen/RESTORED.md exists,
Stage/Characters/AssemblyBudget/ASSEMBLY_ACTIVE.flag is absent and no other Blender is busy).

Refreshes per-asset blends/FBX with the final material params, saves the master
blend, renders the 7 final 1280x720 Cycles previews, then reruns static verify
and delivery manifest. Uses background Blender factory-startup, CPU 6 threads.
"""
from __future__ import annotations

import datetime as dt
import os
import pathlib
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parents[2]
BLENDER = r"E:\Blender\blender.exe"
LOG = STAGE / "Evidence" / "finalize_log.txt"


def log(msg):
    line = "[%s] %s" % (dt.datetime.now().strftime("%H:%M:%S"), msg)
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def blender_running():
    import subprocess as sp
    try:
        out = sp.check_output(["tasklist", "/FI", "IMAGENAME eq blender.exe", "/NH"], creationflags=0x08000000).decode("mbcs", errors="ignore")
    except Exception:
        return False
    return "blender.exe" in out.lower()


def run_blender(script: str, extra=None, timeout=900):
    cmd = [BLENDER, "-b", "--factory-startup", "-t", "6", "--python", str(HERE / script)]
    if extra:
        cmd += ["--"] + extra
    log("RUN " + " ".join(cmd))
    t0 = time.time()
    p = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    tail = "\n".join((p.stdout or "").splitlines()[-4:])
    log("DONE rc=%d %.1fs tail=%s" % (p.returncode, time.time() - t0, tail.replace("\n", " | ")))
    if p.returncode != 0:
        log("STDERR tail: " + "\n".join((p.stderr or "").splitlines()[-10:]))
        raise RuntimeError("blender failed: " + script + " rc=" + str(p.returncode))


def main() -> int:
    restored = ROOT / "Saved" / "RecoveryWen" / "RESTORED.md"
    flag = ROOT / "Stage" / "Characters" / "AssemblyBudget" / "ASSEMBLY_ACTIVE.flag"
    if not restored.is_file() or flag.exists():
        log("REFUSED: recovery window not open (RESTORED=%s ACTIVE_FLAG=%s)" % (restored.is_file(), flag.exists()))
        return 10
    # wait up to 5 min for other Blender tasks to finish
    for _ in range(30):
        if not blender_running():
            break
        time.sleep(10)
    else:
        log("REFUSED: another blender process still running")
        return 11
    if flag.exists() or not restored.is_file():
        log("REFUSED: window closed again")
        return 10
    try:
        for sc in ("01_prep_bob.py", "02_build_towers.py", "03_build_lintel.py", "04_build_swing.py", "05_build_pulley.py"):
            run_blender(sc, timeout=900)
        run_blender("06_assemble_preview.py", ["--all"], timeout=1800)
    finally:
        pass
    # remove intermediate quick previews (own stage files)
    for p in (STAGE / "Previews").glob("quick_*.png"):
        p.unlink()
    for sc in ("verify_pendulumart.py", "build_delivery_manifest.py", "rollback_drill.py"):
        p = subprocess.run([sys.executable, str(HERE / sc)], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        log("PY %s rc=%d out=%s" % (sc, p.returncode, (p.stdout or "").strip().replace("\n", " | ")))
    log("FINALIZE COMPLETE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
