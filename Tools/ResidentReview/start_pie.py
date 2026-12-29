#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Re-enter embedded Selected Viewport PIE in the same resident editor.

Manual step 3. Uses official EditorToolset.EditorAppToolset.StartPIE with
PlayMode_InViewPort (embedded level viewport, no floating/new-process game
window). Refuses if PIE is already active. Never restarts/closes the editor,
never launches standalone processes, never modifies Config/Source.
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from resident_mcp import (
    OUT_ROOT, ResidentMcpClient, add_common_args, ensure_dir,
    iso_now, pie_worlds_summary, worlds_summary,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Start embedded Selected Viewport PIE (same editor)")
    add_common_args(parser)
    parser.add_argument("--warmup", type=float, default=2.0,
                        help="StartPIE warmup seconds (default: 2.0, in-memory only)")
    parser.add_argument("--wait-world", type=float, default=15.0,
                        help="seconds to wait for a capturable PIE world (default: 15)")
    args = parser.parse_args()

    timeout = args.timeout if args.timeout > 35.0 else 45.0
    try:
        client = ResidentMcpClient(args.url, args.expected_pid, timeout).connect()
        editor_pid = int(client.instance_meta.get("processId"))
        if client.is_pie_running():
            print("REFUSED: PIE is already active (editor PID %s). Run stop_pie.py first; nothing was started."
                  % editor_pid, file=sys.stderr)
            return 2

        stamp = time.strftime("%Y%m%d_%H%M%S")
        options = {
            "bSimulate": False,
            "playMode": "PlayMode_InViewPort",
            "warmupSeconds": max(0.0, float(args.warmup)),
        }
        report = {
            "timestamp": iso_now(),
            "action": "StartPIE",
            "editorPid": editor_pid,
            "options": options,
            "worldsBefore": worlds_summary(client.list_worlds()),
        }
        print("starting embedded Selected Viewport PIE (PlayMode_InViewPort, warmup %.1fs, editor PID %s)..."
              % (options["warmupSeconds"], editor_pid))
        client.call_toolset("EditorToolset.EditorAppToolset", "StartPIE", {"options": options})

        deadline = time.time() + max(0.5, args.wait_world)
        pie_running = False
        pie_worlds = []
        while time.time() < deadline:
            pie_running = client.is_pie_running()
            pie_worlds = pie_worlds_summary(client.list_worlds())
            if pie_running and pie_worlds:
                break
            time.sleep(0.25)

        worlds_after = worlds_summary(client.list_worlds())
        report.update({
            "pieRunningAfter": bool(pie_running),
            "pieWorlds": pie_worlds,
            "worldsAfter": worlds_after,
            "editorAliveAfter": True,
            "editorPidAfter": int(client.instance_meta.get("processId")),
        })
        out_dir = ensure_dir(OUT_ROOT / "pie")
        report_path = out_dir / ("start_%s.json" % stamp)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

        if not pie_running or not pie_worlds:
            print("ERROR: PIE did not report a capturable world within %.1fs (pieRunning=%s, pieWorlds=%d)"
                  % (args.wait_world, pie_running, len(pie_worlds)), file=sys.stderr)
            print("report: %s" % report_path)
            return 2

        print("embedded PIE running; editor PID %s still resident" % editor_pid)
        for w in pie_worlds:
            print("pie world: map=%s pieInstance=%s capturable=%s ref=%s" % (
                w["mapPath"], w["pIEInstance"], w["bCanCapture"], w["refPath"]))
        print("report: %s" % report_path)
        return 0
    except Exception as exc:
        print("START PIE FAILED: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
