#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Host-side official-MCP runner for Stage/Animation/IdleRescue/Tools/ue_idle_rescue_apply.py.

Connects ONLY to the already-running resident ThreeBody editor's official MCP endpoint
(Tools/ResidentReview/resident_mcp.py), verifies its PID + project directory, and runs the
editor-side script in probe/apply/rollback mode. It never launches/stops/restarts UE or PIE.
Write modes refuse while PIE is active. Reports/ledgers stay under Stage/Animation/IdleRescue/.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time

TOOLS_DIR = pathlib.Path(__file__).resolve().parent
STAGE = TOOLS_DIR.parent
REPO = STAGE.parents[2]
sys.path.insert(0, str(TOOLS_DIR))
sys.path.insert(0, str(REPO / "Tools" / "ResidentReview"))
import resident_mcp as rm  # noqa: E402

EDITOR_SCRIPT = TOOLS_DIR / "ue_idle_rescue_apply.py"
REPORTS = STAGE / "Reports"


def _unwrap(v):
    if isinstance(v, dict) and set(v.keys()) == {"returnValue"}:
        v = v["returnValue"]
    if isinstance(v, str):
        try:
            return json.loads(v)
        except Exception:
            return v
    return v


def main() -> int:
    ap = argparse.ArgumentParser(description="Run IdleRescue asset patch in the resident editor via official MCP")
    ap.add_argument("--expected-pid", type=int, required=True, help="resident UnrealEditor PID to verify before any MCP call")
    ap.add_argument("--mode", choices=["probe", "apply", "rollback"], default="probe")
    ap.add_argument("--run-id", default="", help="run id (required for rollback; auto for probe/apply)")
    ap.add_argument("--force-rollback", action="store_true", help="allow rollback even if assets changed after apply")
    ap.add_argument("--url", default=rm.DEFAULT_URL)
    ap.add_argument("--timeout", type=float, default=120.0)
    args = ap.parse_args()

    stamp = time.strftime("%Y%m%d-%H%M%S")
    if args.mode == "rollback":
        if not args.run_id:
            print("ERROR: --run-id <apply run id> is required for rollback", file=sys.stderr)
            return 2
        run_id = args.run_id
    else:
        run_id = args.run_id or (stamp + "_" + args.mode)

    try:
        client = rm.ResidentMcpClient(args.url, args.expected_pid, args.timeout).connect()
    except Exception as e:
        print("ERROR: cannot connect/verify resident editor official MCP: %s" % (e,), file=sys.stderr)
        return 2

    try:
        pie = bool(client.is_pie_running())
    except Exception as e:
        print("ERROR: could not query PIE state from official MCP: %s" % (e,), file=sys.stderr)
        return 2
    if pie and args.mode in ("apply", "rollback"):
        print("REFUSED: PIE is running in editor PID %s; exit PIE before mode=%s (nothing changed)." % (args.expected_pid, args.mode), file=sys.stderr)
        return 3

    script_text = EDITOR_SCRIPT.read_text(encoding="utf-8")
    injected = {
        "__name__": "__main__",
        "IDLE_RESCUE_MODE": args.mode,
        "IDLE_RESCUE_RUN_ID": run_id,
        "IDLE_RESCUE_REPO": REPO.as_posix(),
    }
    if args.mode == "rollback":
        injected["IDLE_RESCUE_ROLLBACK_RUN_ID"] = run_id
        injected["IDLE_RESCUE_FORCE_ROLLBACK"] = "1" if args.force_rollback else "0"

    code = (
        "import json as _idle_json, pathlib as _idle_pathlib\n"
        "_idle_ns = " + repr(injected) + "\n"
        "_idle_src = " + repr(script_text) + "\n"
        "_idle_file = " + repr(str(EDITOR_SCRIPT)) + "\n"
        "exec(compile(_idle_src, _idle_file, 'exec'), _idle_ns)\n"
        "_idle_json.dumps(_idle_ns.get('RESULT'), ensure_ascii=False)\n"
    )
    t0 = time.time()
    try:
        ret = client.execute_python(code)
    except Exception as e:
        print("ERROR: official MCP execute_python failed: %s" % (e,), file=sys.stderr)
        return 2
    elapsed = round(time.time() - t0, 2)

    report_path = REPORTS / ("idle_rescue_%s_%s.json" % (args.mode, run_id))
    result = _unwrap(ret)
    # Prefer the file written by the editor script (authoritative, survives MCP return truncation).
    file_doc = None
    for _ in range(20):
        if report_path.exists():
            try:
                file_doc = json.loads(report_path.read_text(encoding="utf-8"))
                break
            except Exception:
                pass
        time.sleep(0.1)
    if isinstance(result, dict) and not file_doc:
        file_doc = result
    if not isinstance(file_doc, dict):
        print("ERROR: no report produced (return=%r); expected %s" % (str(result)[:400], report_path), file=sys.stderr)
        return 1
    print("mode=%s run_id=%s editor_pid=%s elapsed=%.2fs report=%s" % (args.mode, run_id, args.expected_pid, elapsed, report_path))
    print("ok=%s errors=%d" % (file_doc.get("ok"), len(file_doc.get("errors") or [])))
    if file_doc.get("errors"):
        for e in file_doc["errors"]:
            print("ERROR:", e)
    if file_doc.get("warnings"):
        for w in file_doc["warnings"]:
            print("WARN:", w)
    snap = file_doc.get("after") or file_doc.get("snapshot")
    if isinstance(snap, dict):
        bs = snap.get("bs") or {}
        abp = snap.get("abp") or {}
        print("BS samples=%s idle=%s idle_anims=%s marker_index=%s runtime_valid=%s" % (
            bs.get("num_samples"), bs.get("idle_indices"), bs.get("idle_animations"),
            bs.get("sample_index_with_markers"), bs.get("runtime_data_valid")))
        print("ABP sequences=%s controlrig=%s" % (
            [(n.get("role"), n.get("sequence_pkg")) for n in abp.get("sequence_players", [])],
            [(n.get("alpha")) for n in abp.get("controlrig_nodes", [])]))
    return 0 if file_doc.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
