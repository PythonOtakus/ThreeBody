#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Host-side runner for Stage/Characters/AssemblyBudget UE Python scripts.

Uses ONLY the already-running resident editor's official local MCP endpoint via
Tools/ResidentReview/resident_mcp.py. It checks the expected PID and the ThreeBody project
directory, refuses PIE, writes its log under Saved/AssemblyBudget/mcp_logs/, and NEVER
launches, restarts, closes, focuses or kills any editor/game process or window.

Operator must supply the current resident editor PID explicitly (no hardcoded old PID).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[3]
TOOLS = ROOT / "Tools" / "ResidentReview"
OUT_ROOT = ROOT / "Saved" / "AssemblyBudget"


def load_resident_module():
    spec = importlib.util.spec_from_file_location("resident_mcp_budget", TOOLS / "resident_mcp.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    ap = argparse.ArgumentParser(description="Run one UE Python script in the verified resident editor")
    ap.add_argument("--expected-pid", type=int, required=True,
                    help="current resident UnrealEditor PID (verified against MCP instance metadata)")
    ap.add_argument("--script", required=True)
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--label", default="")
    args = ap.parse_args()

    script_path = pathlib.Path(args.script)
    if not script_path.is_absolute():
        script_path = ROOT / script_path
    if not script_path.is_file():
        print("SCRIPT_MISSING: %s" % script_path, file=sys.stderr)
        return 3
    if not (ROOT / "ThreeBody.uproject").is_file():
        print("PROJECT_MISSING: %s" % (ROOT / "ThreeBody.uproject"), file=sys.stderr)
        return 4

    code = script_path.read_text(encoding="utf-8")
    mod = load_resident_module()
    t0 = time.time()
    label = args.label or script_path.stem
    stamp = time.strftime("%Y%m%d_%H%M%S", time.localtime())
    log_dir = OUT_ROOT / "mcp_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    try:
        client = mod.ResidentMcpClient(expected_pid=args.expected_pid, timeout=args.timeout).connect()
        pie = bool(client.is_pie_running())
        worlds = mod.worlds_summary(client.list_worlds())
        pie_worlds = [w for w in worlds if str(w.get("worldType", "")).lower() == "pie"]
        pre = {
            "at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime()),
            "editorPid": int(client.instance_meta.get("processId")),
            "projectDirectory": client.instance_meta.get("projectDirectory"),
            "engineVersion": client.instance_meta.get("engineVersion"),
            "pieRunning": pie,
            "pieWorldCount": len(pie_worlds),
            "worlds": worlds,
            "script": str(script_path),
            "label": label,
        }
        if pie or pie_worlds:
            (log_dir / ("%s_%s_pre.json" % (label, stamp))).write_text(
                json.dumps(pre, ensure_ascii=False, indent=2), encoding="utf-8")
            print("REFUSED_PIE_RUNNING: " + json.dumps(pre, ensure_ascii=False), file=sys.stderr)
            return 2
        result = client.execute_python(code)
        elapsed = round(time.time() - t0, 3)
        rec = dict(pre)
        rec["elapsed_seconds"] = elapsed
        rec["returned"] = result if isinstance(result, (str, int, float, bool, type(None))) else str(result)[:12000]
        (log_dir / ("%s_%s.json" % (label, stamp))).write_text(
            json.dumps(rec, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        print(json.dumps({"label": label, "elapsed_seconds": elapsed, "returned": rec["returned"]},
                         ensure_ascii=False, default=str))
        return 0
    except Exception as exc:
        rec = {
            "at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime()),
            "label": label,
            "script": str(script_path),
            "error": repr(exc),
            "elapsed_seconds": round(time.time() - t0, 3),
        }
        (log_dir / ("%s_%s_error.json" % (label, stamp))).write_text(
            json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
        print("MCP_EXECUTION_ERROR: %r" % (exc,), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
