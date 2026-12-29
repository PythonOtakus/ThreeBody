#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Synchronize the resident editor's in-memory LookUp mapping with DefaultInput.ini.

The project persists the single-source fix in Config/DefaultInput.ini
(LookUp + MouseY Scale = +1.000000). A running editor already loaded the old
-1.000000 value into UInputSettings at startup, so this script uses the
official editor MCP Python scripting tool to call the public UInputSettings
API (remove_axis_mapping / add_axis_mapping with ForceRebuildKeymaps) on the
resident editor's CDO only. It does NOT call SaveConfig/SaveKeyMappings and
does NOT touch any file; the on-disk config is edited separately and exactly.

Refuses while PIE is active. Verifies the editor PID and project directory.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "Tools" / "ResidentReview"))
from resident_mcp import (  # type: ignore
    ResidentMcpClient, add_common_args, ensure_dir, iso_now,
)

OUT_ROOT = PROJECT_ROOT / "Saved" / "CameraReview"

TS_PY = "editor_toolset.toolsets.python_scripting.PythonScriptingTools"

_INSPECT_AND_APPLY = r"""
import unreal, json

settings = unreal.InputSettings.get_input_settings()

def read_mappings():
    rows = []
    for m in settings.get_editor_property("axis_mappings"):
        rows.append({
            "axis": str(m.get_editor_property("axis_name")),
            "key": str(m.get_editor_property("key").get_editor_property("key_name")),
            "scale": float(m.get_editor_property("scale")),
        })
    return rows

def read_axis_config():
    rows = []
    for e in settings.get_editor_property("axis_config"):
        kn = str(e.get_editor_property("axis_key_name"))
        if kn in ("MouseX", "MouseY"):
            p = e.get_editor_property("axis_properties")
            rows.append({
                "key": kn,
                "sensitivity": float(p.get_editor_property("sensitivity")),
                "deadzone": float(p.get_editor_property("dead_zone")),
                "exponent": float(p.get_editor_property("exponent")),
                "invert": bool(p.get_editor_property("invert")),
            })
    return rows

def snapshot():
    return {
        "axisMappings": read_mappings(),
        "axisConfig": read_axis_config(),
        "enableLegacyInputScales": bool(settings.get_editor_property("enable_legacy_input_scales")),
        "enableFovScaling": bool(settings.get_editor_property("enable_fov_scaling")),
        "enableMouseSmoothing": bool(settings.get_editor_property("enable_mouse_smoothing")),
        "fovScale": float(settings.get_editor_property("fov_scale")),
    }

before = snapshot()
apply_requested = __APPLY__
action = "inspect"
error = None
changed = False

def lookup_rows(snap):
    return [m for m in snap["axisMappings"] if m["axis"] == "LookUp"]

def turn_rows(snap):
    return [m for m in snap["axisMappings"] if m["axis"] == "Turn"]

if apply_requested:
    lookups = settings.get_axis_mapping_by_name("LookUp")
    if len(lookups) != 1:
        error = "expected exactly 1 LookUp mapping, found %d" % len(lookups)
    else:
        old = lookups[0]
        old_key = str(old.get_editor_property("key").get_editor_property("key_name"))
        old_scale = float(old.get_editor_property("scale"))
        if old_key != "MouseY":
            error = "LookUp mapping key is %s, expected MouseY" % old_key
        elif abs(old_scale - 1.0) < 1.0e-6:
            action = "already_applied"
        elif abs(old_scale + 1.0) > 1.0e-6:
            error = "unexpected LookUp scale %.6f" % old_scale
        else:
            key = unreal.Key()
            key.set_editor_property("key_name", "MouseY")
            new_mapping = unreal.InputAxisKeyMapping()
            new_mapping.set_editor_property("axis_name", "LookUp")
            new_mapping.set_editor_property("key", key)
            new_mapping.set_editor_property("scale", 1.0)
            settings.remove_axis_mapping(old, False)
            settings.add_axis_mapping(new_mapping, True)
            action = "updated_via_public_api_remove_add_force_rebuild"
            changed = True

after = snapshot()
lookups_before = lookup_rows(before)
lookups_after = lookup_rows(after)
turn_before = turn_rows(before)
turn_after = turn_rows(after)

verification = {
    "lookUpSingleMouseY": len(lookups_after) == 1 and lookups_after[0]["key"] == "MouseY",
    "lookUpScaleIsPlusOne": len(lookups_after) == 1 and abs(lookups_after[0]["scale"] - 1.0) < 1.0e-6,
    "turnUnchanged": turn_after == turn_before,
    "mappingCountUnchanged": len(after["axisMappings"]) == len(before["axisMappings"]),
    "otherMappingsUnchanged": [m for m in after["axisMappings"] if m["axis"] not in ("LookUp",)] == [m for m in before["axisMappings"] if m["axis"] not in ("LookUp",)],
    "axisConfigUnchanged": after["axisConfig"] == before["axisConfig"],
    "legacyFlagsUnchanged": (
        after["enableLegacyInputScales"] == before["enableLegacyInputScales"]
        and after["enableFovScaling"] == before["enableFovScaling"]
        and after["enableMouseSmoothing"] == before["enableMouseSmoothing"]
        and after["fovScale"] == before["fovScale"]
    ),
}

json.dumps({
    "applyRequested": bool(apply_requested),
    "action": action,
    "changed": bool(changed),
    "error": error,
    "lookUpBefore": lookups_before,
    "lookUpAfter": lookups_after,
    "before": before,
    "after": after,
    "verification": verification,
})
"""


def _parse(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return value
    if isinstance(value, dict) and set(value.keys()) == {"returnValue"}:
        return _parse(value["returnValue"])
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync resident editor LookUp mapping via public UInputSettings API")
    add_common_args(parser)
    parser.set_defaults(expected_pid=11876)
    parser.add_argument("--dry-run", action="store_true", help="only inspect resident CDO, change nothing")
    args = parser.parse_args()

    try:
        client = ResidentMcpClient(args.url, args.expected_pid, max(args.timeout, 45.0)).connect()
        stamp = time.strftime("%Y%m%d_%H%M%S")
        out_dir = ensure_dir(OUT_ROOT)
        report: Dict[str, Any] = {
            "timestamp": iso_now(),
            "action": "camera_y_runtime_mapping",
            "dryRun": bool(args.dry_run),
            "editorPid": int(client.instance_meta.get("processId")),
            "projectDirectory": client.instance_meta.get("projectDirectory"),
            "engineVersion": client.instance_meta.get("engineVersion"),
            "note": "Updates the resident editor's UInputSettings CDO in memory via public UFUNCTION API; "
                    "does not save config and does not edit files. On-disk Config/DefaultInput.ini is the persisted source.",
        }
        if client.is_pie_running():
            report["ok"] = False
            report["error"] = "PIE is active; refusing to change input mapping while PIE runs"
            _write(out_dir, stamp, report)
            print("REFUSED: PIE is active (editor PID %s); nothing changed." % args.expected_pid, file=sys.stderr)
            return 2

        # Official tool protocol: read_me once before execute_python (read-only).
        client.call_toolset(TS_PY, "read_me", {})
        code = _INSPECT_AND_APPLY.replace("__APPLY__", "False" if args.dry_run else "True")
        result = _parse(client.execute_python(code))
        report["pythonResult"] = result
        if not isinstance(result, dict):
            raise RuntimeError("unexpected execute_python result: %r" % (result,))
        verification = result.get("verification", {})
        ok = result.get("error") is None and all(bool(v) for v in verification.values())
        report["ok"] = bool(ok and (args.dry_run or verification.get("lookUpScaleIsPlusOne")))
        report["verification"] = verification
        report_path = _write(out_dir, stamp, report)
        print(json.dumps({
            "ok": report["ok"],
            "editorPid": report["editorPid"],
            "action": result.get("action"),
            "changed": result.get("changed"),
            "error": result.get("error"),
            "lookUpBefore": result.get("lookUpBefore"),
            "lookUpAfter": result.get("lookUpAfter"),
            "verification": verification,
            "report": str(report_path),
        }, ensure_ascii=False, indent=2))
        return 0 if report["ok"] else 4
    except Exception as exc:
        print("RUNTIME MAPPING FAILED: %s" % exc, file=sys.stderr)
        return 1


def _write(out_dir: Path, stamp: str, report: Dict[str, Any]) -> Path:
    path = out_dir / ("runtime_mapping_%s.json" % stamp)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


if __name__ == "__main__":
    raise SystemExit(main())
