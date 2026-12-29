#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only resident editor status check.

Verifies the official local UE 5.9 MCP endpoint reports the expected editor
PID/project, then prints whether PIE is running and lists editor/PIE worlds.
Never starts/stops PIE, never compiles, never opens a window, never kills a process.
"""
from __future__ import annotations

import argparse
import json
import sys

from resident_mcp import (
    ResidentMcpClient, add_common_args, worlds_summary,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only status of resident UE editor + PIE")
    add_common_args(parser)
    args = parser.parse_args()
    try:
        client = ResidentMcpClient(args.url, args.expected_pid, args.timeout).connect()
        pie_running = client.is_pie_running()
        worlds = worlds_summary(client.list_worlds())
        pie_worlds = [w for w in worlds if str(w.get("worldType", "")).lower() == "pie"]
        info = {
            "editorPid": int(client.instance_meta.get("processId")),
            "projectDirectory": client.instance_meta.get("projectDirectory"),
            "engineVersion": client.instance_meta.get("engineVersion"),
            "server": client.server_info,
            "pieRunning": bool(pie_running),
            "pieWorldCount": len(pie_worlds),
            "worlds": worlds,
        }
        if args.json:
            print(json.dumps(info, ensure_ascii=False, indent=2))
        else:
            print("editor_pid=%s" % info["editorPid"])
            print("project=%s" % info["projectDirectory"])
            print("engine=%s" % info["engineVersion"])
            print("pie_running=%s (pie_worlds=%d)" % (info["pieRunning"], info["pieWorldCount"]))
            for w in worlds:
                print("world: type=%s map=%s pieInstance=%s capturable=%s ref=%s" % (
                    w["worldType"], w["mapPath"], w["pIEInstance"], w["bCanCapture"], w["refPath"]))
        return 0
    except Exception as exc:
        print("STATUS FAILED: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
