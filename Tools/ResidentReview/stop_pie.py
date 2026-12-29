#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stop the current embedded PIE session WITHOUT closing the editor.

Manual step 1. Uses official EditorToolset.EditorAppToolset.StopPIE through
the local editor MCP endpoint. Never kills/restarts any process, never opens
a window, never changes Source/Config. Refuses to touch any editor whose PID
does not match the expected resident editor (default 27876).
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from resident_mcp import (
    OUT_ROOT, ResidentMcpClient, add_common_args, ensure_dir,
    iso_now, worlds_summary,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Stop embedded PIE only (keep resident editor alive)")
    add_common_args(parser)
    parser.add_argument("--wait", type=float, default=15.0,
                        help="seconds to wait for PIE shutdown confirmation (default: 15)")
    args = parser.parse_args()

    try:
        client = ResidentMcpClient(args.url, args.expected_pid, args.timeout).connect()
        editor_pid = int(client.instance_meta.get("processId"))
        was_pie = client.is_pie_running()
        before_worlds = worlds_summary(client.list_worlds())
        report = {
            "timestamp": iso_now(),
            "action": "StopPIE",
            "editorPid": editor_pid,
            "projectDirectory": client.instance_meta.get("projectDirectory"),
            "pieBefore": bool(was_pie),
            "worldsBefore": before_worlds,
        }

        if not was_pie:
            report.update({
                "stopped": False,
                "message": "no active PIE; nothing to stop; editor untouched",
                "editorAliveAfter": True,
                "pieAfter": False,
            })
            print("no active PIE (editor PID %s untouched)" % editor_pid)
            _save_report(report)
            return 0

        print("stopping PIE via official EditorAppToolset.StopPIE (editor PID %s, editor stays open)..." % editor_pid)
        client.call_toolset("EditorToolset.EditorAppToolset", "StopPIE", {})

        deadline = time.time() + max(0.1, args.wait)
        pie_after = True
        worlds_after = []
        while time.time() < deadline:
            pie_after = client.is_pie_running()
            worlds_after = worlds_summary(client.list_worlds())
            if not pie_after and not any(str(w.get("worldType", "")).lower() == "pie" for w in worlds_after):
                break
            time.sleep(0.25)

        # A successful MCP round-trip after StopPIE proves the same resident editor survived.
        editor_alive = True
        try:
            worlds_after = worlds_summary(client.list_worlds())
            pie_after = client.is_pie_running()
            alive_pid = int(client.instance_meta.get("processId"))
            if alive_pid != editor_pid:
                editor_alive = False
        except Exception as exc:
            editor_alive = False
            report["postCheckError"] = str(exc)

        report.update({
            "stopped": bool(not pie_after),
            "editorPidAfter": editor_pid if editor_alive else None,
            "editorAliveAfter": editor_alive,
            "pieAfter": bool(pie_after),
            "worldsAfter": worlds_after,
        })
        _save_report(report)

        if not editor_alive:
            print("ERROR: MCP server stopped answering after StopPIE; editor state unknown", file=sys.stderr)
            return 1
        if pie_after:
            print("ERROR: PIE still reported active after %.1fs; editor PID %s left untouched"
                  % (args.wait, editor_pid), file=sys.stderr)
            return 2

        print("PIE stopped; editor still alive: PID %s" % editor_pid)
        for w in worlds_after:
            print("world: type=%s map=%s pieInstance=%s" % (w["worldType"], w["mapPath"], w["pIEInstance"]))
        return 0
    except Exception as exc:
        print("STOP PIE FAILED: %s" % exc, file=sys.stderr)
        return 1


def _save_report(report: dict) -> None:
    try:
        out_dir = ensure_dir(OUT_ROOT / "pie")
        stamp = time.strftime("%Y%m%d_%H%M%S")
        path = out_dir / ("stop_%s.json" % stamp)
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print("report: %s" % path)
    except Exception as exc:
        print("warning: could not save report: %s" % exc, file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
