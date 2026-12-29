#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run a Live Coding compile in the resident editor and collect diagnostics/logs.

Manual step 2 (run only after stop_pie.py). Uses the official
LiveCodingToolset.LiveCodingToolset tools. Refuses while PIE is active.
Never restarts/closes the editor, never kills processes, never edits files
outside Saved/ResidentReview reports.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time

from resident_mcp import (
    LOG_PATH, OUT_ROOT, ResidentMcpClient, add_common_args, ensure_dir,
    iso_now, parse_tool_result, text_from_result,
)

TS = "LiveCodingToolset.LiveCodingToolset"
SUSPECT_RE = re.compile(
    r"(?i)(compile\s+failed|live\s*coding[^\n]{0,60}fail|patch\s+failed|fatal\s+error|"
    r"\berror\s+[A-Z]?\d{3,5}\b|\b[1-9]\d*\s+errors?\b|\bcancell?ed\b)"
)


def _read_log_since(offset: int, max_chars: int = 200000) -> str:
    try:
        if not LOG_PATH.exists():
            return ""
        size = LOG_PATH.stat().st_size
        start = offset if 0 <= offset <= size else 0
        with LOG_PATH.open("rb") as fh:
            fh.seek(start)
            data = fh.read()
        if len(data) > max_chars:
            data = data[-max_chars:]
        return data.decode("utf-8", "replace")
    except Exception as exc:
        return "[could not read editor log: %s]" % exc


def _filter_log_lines(log_text: str) -> list[str]:
    keep = []
    for line in log_text.splitlines():
        if re.search(r"(?i)LogLiveCoding|LiveCodingToolset|error|warning|fatal|compile|patch|UBT", line):
            keep.append(line)
    return keep


def main() -> int:
    parser = argparse.ArgumentParser(description="Live Coding compile + diagnostics/log collection")
    add_common_args(parser)
    parser.add_argument("--ready-wait", type=float, default=10.0,
                        help="seconds to poll IsLiveCodingReady (default: 10)")
    parser.add_argument("--enable", action="store_true",
                        help="if not ready, call official EnableLiveCoding once (default: refuse)")
    parser.add_argument("--allow-pie", action="store_true",
                        help="NOT recommended: allow compile while PIE runs (default: refuse while PIE active)")
    args = parser.parse_args()

    # Compile responses can take a while; allow a longer HTTP timeout by default.
    timeout = args.timeout if args.timeout > 60.0 else 600.0
    try:
        client = ResidentMcpClient(args.url, args.expected_pid, timeout).connect()
        editor_pid = int(client.instance_meta.get("processId"))
        pie_running = client.is_pie_running()
        if pie_running and not args.allow_pie:
            print("REFUSED: PIE is active (editor PID %s). Run stop_pie.py first; nothing was compiled."
                  % editor_pid, file=sys.stderr)
            return 2

        stamp = time.strftime("%Y%m%d_%H%M%S")
        out_dir = ensure_dir(OUT_ROOT / "hot_reload")
        report = {
            "timestamp": iso_now(),
            "action": "CompileLiveCoding",
            "editorPid": editor_pid,
            "pieRunningAtStart": bool(pie_running),
            "readyBefore": None,
            "enabledByScript": False,
            "compileElapsedSeconds": None,
            "toolResultText": "",
            "newLogLines": [],
            "suspectedFailure": False,
        }

        # 1) Wait for Live Coding broker/agent readiness (read-only poll).
        deadline = time.time() + max(0.0, args.ready_wait)
        ready = bool(client.call_toolset(TS, "IsLiveCodingReady", {}))
        while not ready and time.time() < deadline:
            time.sleep(0.5)
            ready = bool(client.call_toolset(TS, "IsLiveCodingReady", {}))
        report["readyBefore"] = ready

        if not ready and args.enable:
            print("Live Coding not ready; calling official EnableLiveCoding once...")
            client.call_toolset(TS, "EnableLiveCoding", {})
            report["enabledByScript"] = True
            deadline = time.time() + max(3.0, args.ready_wait)
            while not ready and time.time() < deadline:
                time.sleep(0.5)
                ready = bool(client.call_toolset(TS, "IsLiveCodingReady", {}))

        if not ready:
            report["error"] = "Live Coding broker not ready (IsLiveCodingReady=false)"
            _write_report(out_dir, stamp, report)
            print("ERROR: Live Coding not ready after wait. Run with --enable to ask the editor to start "
                  "the broker/agent, or inspect the editor Live Coding status. Nothing was compiled.",
                  file=sys.stderr)
            return 3

        log_offset = LOG_PATH.stat().st_size if LOG_PATH.exists() else 0
        t0 = time.time()
        print("requesting Live Coding compile in editor PID %s..." % editor_pid)
        try:
            raw = client.call_toolset_raw(TS, "CompileLiveCoding", {})
            report["rawResult"] = _strip_large_fields(raw)
            parsed = parse_tool_result(raw)
            if isinstance(parsed, str):
                report["toolResultText"] = parsed[:200000]
            elif parsed is None:
                report["toolResultText"] = text_from_result(raw, limit=200000)
            else:
                report["toolResultText"] = json.dumps(parsed, ensure_ascii=False, indent=2)[:200000]
        except Exception as exc:
            report["compileCallError"] = str(exc)
            report["compileElapsedSeconds"] = round(time.time() - t0, 3)
            report["newLogLines"] = _filter_log_lines(_read_log_since(log_offset))
            _write_report(out_dir, stamp, report)
            print("COMPILE CALL FAILED after %.1fs: %s" % (time.time() - t0, exc), file=sys.stderr)
            return 1
        report["compileElapsedSeconds"] = round(time.time() - t0, 3)

        # Give the logger a brief moment to flush any trailing LiveCoding lines.
        time.sleep(0.25)
        new_log = _read_log_since(log_offset)
        filtered = _filter_log_lines(new_log)
        report["newLogLines"] = filtered
        report["newLogRawTail"] = new_log[-30000:]

        combined = report["toolResultText"] + "\n" + "\n".join(filtered)
        report["suspectedFailure"] = bool(SUSPECT_RE.search(combined))
        report_path = _write_report(out_dir, stamp, report)

        print("Live Coding call finished in %.2fs" % report["compileElapsedSeconds"])
        if report["toolResultText"]:
            print("--- tool result ---")
            print(report["toolResultText"][:4000])
        if filtered:
            print("--- new editor log lines (%d) ---" % len(filtered))
            print("\n".join(filtered[-40:]))
        else:
            print("--- no new matching editor log lines ---")
        print("report: %s" % report_path)
        if report["suspectedFailure"]:
            print("WARNING: compile result/log contains failure/error markers; inspect report before PIE.",
                  file=sys.stderr)
            return 4
        print("Live Coding compile finished without detected failure markers.")
        return 0
    except Exception as exc:
        print("LIVE CODING COMPILE FAILED: %s" % exc, file=sys.stderr)
        return 1


def _strip_large_fields(raw: dict) -> dict:
    try:
        text = json.dumps(raw, ensure_ascii=False)
        if len(text) <= 300000:
            return raw
        trimmed = json.loads(text)
        # Avoid writing huge base64 payloads if a result ever embeds one.
        def scrub(obj):
            if isinstance(obj, dict):
                return {k: ("<omitted %d chars>" % len(v) if k == "data" and isinstance(v, str) and len(v) > 1000
                            else scrub(v)) for k, v in obj.items()}
            if isinstance(obj, list):
                return [scrub(v) for v in obj]
            return obj
        return scrub(trimmed)
    except Exception:
        return {"raw": str(raw)[:20000]}


def _write_report(out_dir, stamp: str, report: dict):
    path = out_dir / ("compile_%s.json" % stamp)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


if __name__ == "__main__":
    raise SystemExit(main())
