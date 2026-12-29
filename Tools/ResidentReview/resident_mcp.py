#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Minimal official UE 5.9 local editor MCP client for ResidentReview.

Only uses Python's standard library and talks to the already running editor's
official ModelContextProtocol Streamable HTTP endpoint on 127.0.0.1:8000.
It never launches, restarts or kills any process and never opens a window.

Every connection verifies that the MCP server reports the expected resident
editor PID and the ThreeBody project directory before any tool is called.
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

HERE = pathlib.Path(__file__).resolve().parent
UE_ROOT = HERE.parent.parent
PROJECT_FILE = UE_ROOT / "ThreeBody.uproject"
DEFAULT_URL = "http://127.0.0.1:8000/mcp"
DEFAULT_EDITOR_PID = 27876
PROTOCOL_VERSION = "2025-06-18"

OUT_ROOT = UE_ROOT / "Saved" / "ResidentReview"
LOG_PATH = UE_ROOT / "Saved" / "Logs" / "ThreeBody.log"


class ResidentMcpError(RuntimeError):
    """Raised when the local official MCP endpoint or a tool call fails."""


def _norm_path(value: str) -> str:
    try:
        return os.path.normcase(os.path.normpath(os.path.abspath(str(value)))).replace("\\", "/").rstrip("/")
    except Exception:
        return str(value).replace("\\", "/").rstrip("/")


def add_common_args(parser) -> None:
    parser.add_argument("--url", default=DEFAULT_URL, help="official local editor MCP endpoint")
    parser.add_argument("--expected-pid", type=int, default=DEFAULT_EDITOR_PID,
                        help="expected resident UnrealEditor PID (default: 27876)")
    parser.add_argument("--timeout", type=float, default=30.0,
                        help="per-request HTTP timeout in seconds (default: 30)")
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON where supported")


class ResidentMcpClient:
    def __init__(self, url: str = DEFAULT_URL, expected_pid: int = DEFAULT_EDITOR_PID,
                 timeout: float = 30.0) -> None:
        self.url = url
        self.expected_pid = int(expected_pid)
        self.timeout = float(timeout)
        self.session_id: Optional[str] = None
        self.instance_meta: Dict[str, Any] = {}
        self.server_info: Dict[str, Any] = {}
        self._request_id = 0
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    # ------------------------------------------------------------------ HTTP
    def _post(self, payload: Dict[str, Any], notify: bool = False) -> Optional[Dict[str, Any]]:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        req = urllib.request.Request(self.url, data=data, headers=headers, method="POST")
        try:
            with self._opener.open(req, timeout=self.timeout) as resp:
                sid = resp.headers.get("Mcp-Session-Id")
                if sid:
                    self.session_id = sid.strip()
                raw_bytes = resp.read()
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", "replace")
            except Exception:
                pass
            raise ResidentMcpError("MCP HTTP %s POST %s: %s" % (exc.code, self.url, detail[:800])) from exc
        except Exception as exc:
            raise ResidentMcpError("MCP endpoint unreachable (%s): %s" % (self.url, exc)) from exc

        if notify:
            return None
        raw = raw_bytes.decode("utf-8", "replace").strip()
        if not raw:
            return None
        if raw.startswith("event:") or raw.startswith("data:") or "\ndata:" in raw:
            messages: List[Dict[str, Any]] = []
            for line in raw.splitlines():
                if line.startswith("data:"):
                    chunk = line[5:].strip()
                    if chunk:
                        try:
                            messages.append(json.loads(chunk))
                        except Exception:
                            pass
            for msg in reversed(messages):
                if isinstance(msg, dict) and ("result" in msg or "error" in msg):
                    return msg
            raise ResidentMcpError("could not parse SSE response from MCP endpoint")
        try:
            return json.loads(raw)
        except Exception as exc:
            raise ResidentMcpError("invalid JSON from MCP endpoint: %s" % raw[:400]) from exc

    # ------------------------------------------------------------- lifecycle
    def connect(self) -> "ResidentMcpClient":
        self._request_id = 1
        msg = self._post({
            "jsonrpc": "2.0",
            "id": self._request_id,
            "method": "initialize",
            "params": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "chaoge-resident-review", "version": "1.0"},
            },
        })
        if not msg or "result" not in msg:
            raise ResidentMcpError("MCP initialize failed: %s" % (msg,))
        result = msg["result"]
        self.server_info = result.get("serverInfo", {})
        if self.server_info.get("name") != "unreal-mcp":
            raise ResidentMcpError("unexpected MCP server: %s" % (self.server_info,))
        meta = result.get("_meta", {}).get("com.epicgames.unrealengine/instance", {})
        if not isinstance(meta, dict):
            raise ResidentMcpError("missing unreal engine instance metadata")
        self.instance_meta = meta
        actual_pid = int(meta.get("processId", -1))
        if actual_pid != self.expected_pid:
            raise ResidentMcpError(
                "editor PID mismatch: MCP reports %s, expected %s (refusing to touch another editor)"
                % (actual_pid, self.expected_pid)
            )
        reported_project = str(meta.get("projectDirectory", ""))
        if _norm_path(reported_project) != _norm_path(str(UE_ROOT)):
            raise ResidentMcpError(
                "project mismatch: MCP reports %s, expected %s"
                % (reported_project, str(UE_ROOT))
            )
        # Required MCP initialization notification (no response expected).
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}, notify=True)
        return self

    def _rpc(self, method: str, params: Dict[str, Any]) -> Any:
        self._request_id += 1
        msg = self._post({
            "jsonrpc": "2.0",
            "id": self._request_id,
            "method": method,
            "params": params,
        })
        if msg is None:
            raise ResidentMcpError("empty response to %s" % method)
        if "error" in msg:
            err = msg["error"]
            raise ResidentMcpError("%s error %s: %s" % (method, err.get("code"), err.get("message")))
        return msg.get("result")

    # ----------------------------------------------------------------- tools
    def call_toolset_raw(self, toolset_name: str, tool_name: str,
                         arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Call an official toolset tool through the top-level call_tool meta-tool.

        Returns the raw MCP result dict (including content blocks / structuredContent).
        """
        result = self._rpc("tools/call", {
            "name": "call_tool",
            "arguments": {
                "toolset_name": toolset_name,
                "tool_name": tool_name,
                "arguments": arguments or {},
            },
        })
        if not isinstance(result, dict):
            raise ResidentMcpError("unexpected tool result for %s.%s: %r" % (toolset_name, tool_name, result))
        if result.get("isError"):
            raise ResidentMcpError("%s.%s failed: %s" % (
                toolset_name, tool_name, _texts_from_content(result.get("content", []), limit=2000)))
        return result

    def call_toolset(self, toolset_name: str, tool_name: str,
                     arguments: Optional[Dict[str, Any]] = None) -> Any:
        """Call an official tool and return its structured returnValue if available."""
        result = self.call_toolset_raw(toolset_name, tool_name, arguments)
        parsed = parse_tool_result(result)
        return parsed

    def call_meta_tool(self, tool_name: str, arguments: Optional[Dict[str, Any]] = None) -> Any:
        result = self._rpc("tools/call", {"name": tool_name, "arguments": arguments or {}})
        if isinstance(result, dict) and result.get("isError"):
            raise ResidentMcpError("%s failed: %s" % (
                tool_name, _texts_from_content(result.get("content", []), limit=2000)))
        return parse_tool_result(result)

    def is_pie_running(self) -> bool:
        val = self.call_toolset("EditorToolset.EditorAppToolset", "IsPIERunning", {})
        return bool(val)

    def list_worlds(self) -> List[Dict[str, Any]]:
        val = self.call_toolset("SceneCaptureToolset.SceneCaptureToolset", "ListWorlds", {})
        # Tool returns {"returnValue":[...]} via parse_tool_result unwrapping below.
        return val if isinstance(val, list) else []

    def frame_timings(self) -> Dict[str, Any]:
        val = self.call_toolset("PerfToolset.StatsToolset", "GetFrameTimings", {})
        return val if isinstance(val, dict) else {}

    def apply_input(self, entries: List[Dict[str, Any]], duration: float = 0.0,
                    world_ref: Optional[str] = None) -> Any:
        request: Dict[str, Any] = {"entries": entries, "durationSeconds": float(duration)}
        if world_ref:
            request["world"] = {"refPath": world_ref}
        return self.call_toolset("InputToolset.InputToolset", "ApplyInput", {"request": request})

    def execute_python(self, code: str) -> Any:
        val = self.call_toolset(
            "editor_toolset.toolsets.python_scripting.PythonScriptingTools",
            "execute_python",
            {"script": {"content": code, "language": "Python"}},
        )
        return val


# ---------------------------------------------------------------- helpers
def _unwrap_return(value: Any) -> Any:
    if isinstance(value, dict) and set(value.keys()) == {"returnValue"}:
        return value["returnValue"]
    return value


def parse_tool_result(result: Dict[str, Any]) -> Any:
    """Return structuredContent if present, otherwise parse first text block."""
    structured = result.get("structuredContent")
    if isinstance(structured, dict) and "returnValue" in structured:
        return _unwrap_return(structured)
    if structured not in (None, {}):
        return structured
    content = result.get("content", [])
    if content:
        text = content[0].get("text", "")
        try:
            return _unwrap_return(json.loads(text))
        except Exception:
            return text
    return None


def _texts_from_content(content: Any, limit: int = 4000) -> str:
    out: List[str] = []
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                out.append(str(block.get("text", "")))
    joined = "\n".join(out)
    return joined[:limit]


def text_from_result(result: Dict[str, Any], limit: int = 8000) -> str:
    return _texts_from_content(result.get("content", []), limit=limit)


def extract_image_blocks(result: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Find MCP image blocks in a raw tool result (top-level or nested text JSON)."""
    found: List[Dict[str, Any]] = []

    def walk(obj: Any) -> None:
        if isinstance(obj, dict):
            if obj.get("type") == "image" and isinstance(obj.get("data"), str) and obj.get("data"):
                found.append(obj)
            for key, value in obj.items():
                if key not in ("data",):
                    walk(value)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(result)
    return found


def extract_png_bytes(result: Dict[str, Any]) -> bytes:
    import base64
    blocks = extract_image_blocks(result)
    if not blocks:
        raise ResidentMcpError("tool result contained no image block: %s" % text_from_result(result, 1500))
    blk = blocks[0]
    if str(blk.get("mimeType", "")).lower() not in ("image/png", "image/x-png", ""):
        raise ResidentMcpError("unexpected image mimeType: %s" % blk.get("mimeType"))
    try:
        return base64.b64decode(blk["data"])
    except Exception as exc:
        raise ResidentMcpError("invalid base64 image data: %s" % exc) from exc


def get_pie_world(client: ResidentMcpClient) -> Optional[Dict[str, Any]]:
    worlds = client.list_worlds()
    pie_worlds = [w for w in worlds if str(w.get("worldType", "")).lower() == "pie"]
    if not pie_worlds:
        return None
    return pie_worlds[0]


def worlds_summary(worlds: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [{
        "worldType": w.get("worldType"),
        "mapPath": w.get("mapPath"),
        "pIEInstance": w.get("pIEInstance"),
        "bCanCapture": w.get("bCanCapture"),
        "refPath": (w.get("world") or {}).get("refPath"),
    } for w in worlds]


def pie_worlds_summary(worlds: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [w for w in worlds_summary(worlds) if str(w.get("worldType", "")).lower() == "pie"]


def iso_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())


def ensure_dir(path: pathlib.Path) -> pathlib.Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def main() -> int:
    # `python resident_mcp.py` behaves as a read-only status probe.
    import argparse
    parser = argparse.ArgumentParser(description="Read-only ResidentReview MCP status probe")
    add_common_args(parser)
    args = parser.parse_args()
    try:
        client = ResidentMcpClient(args.url, args.expected_pid, args.timeout).connect()
        pie = client.is_pie_running()
        worlds = worlds_summary(client.list_worlds())
        info = {
            "server": client.server_info,
            "instance": client.instance_meta,
            "pieRunning": pie,
            "worlds": worlds,
        }
        if args.json:
            print(json.dumps(info, ensure_ascii=False, indent=2))
        else:
            print("editor_pid=%s project=%s engine=%s" % (
                client.instance_meta.get("processId"),
                client.instance_meta.get("projectDirectory"),
                client.instance_meta.get("engineVersion")))
            print("pieRunning=%s" % pie)
            for w in worlds:
                print("world=%s map=%s pie=%s capturable=%s" % (
                    w["worldType"], w["mapPath"], w["pIEInstance"], w["bCanCapture"]))
        return 0
    except Exception as exc:
        print("STATUS FAILED: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
