#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run a local Python snippet inside the verified resident UE editor via official MCP.

This runner never launches, restarts, closes or focuses any editor/game window.
It always requires the real resident editor PID and refuses to run against any
other editor instance (PID + project directory are verified by resident_mcp.py).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MODULE_PATH = ROOT / "Tools" / "ResidentReview" / "resident_mcp.py"


def load_resident_module():
    spec = importlib.util.spec_from_file_location("resident_mcp", MODULE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a Python script in the verified resident UE editor")
    parser.add_argument("--expected-pid", type=int, required=True, help="real resident UnrealEditor PID")
    parser.add_argument("--script", required=True, help="path to local Python script executed in the editor")
    parser.add_argument("--timeout", type=float, default=120.0)
    args = parser.parse_args()

    mod = load_resident_module()
    code = pathlib.Path(args.script).read_text(encoding="utf-8")
    client = mod.ResidentMcpClient(expected_pid=args.expected_pid, timeout=args.timeout).connect()
    result = client.execute_python(code)
    if isinstance(result, str):
        print(result)
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
