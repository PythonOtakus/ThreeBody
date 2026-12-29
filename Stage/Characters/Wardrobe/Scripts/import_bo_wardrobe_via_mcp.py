# -*- coding: utf-8 -*-
"""Official-MCP entry point for Bo wardrobe material import (resident UE 5.9 editor).

Prepared for execution through the existing verified local official MCP client:

    python Tools/ResidentReview/status.py   # read-only: confirm real PID + E:/Projects/ThreeBody/
    python Tools/Cast/run_via_resident_mcp.py --expected-pid <real_pid> ^
        --script Stage/Characters/Wardrobe/Scripts/import_bo_wardrobe_via_mcp.py --timeout 180

Path handling is independent of __file__ because MCP execute_python runs script
source text in the editor. Project root is resolved from unreal.Paths.project_dir()
and checked to contain ChaogeUE5.uproject and Stage/Characters/Wardrobe/Assets/Textures.
Only creates/reuses /Game/Chaoge/Wardrobe assets; never touches Cast assets,
Source, Config, Build.cs or any other editor process.
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import traceback

import unreal

STAGE_REL = pathlib.Path("Stage") / "Characters" / "Wardrobe"
ENTRY_REL = STAGE_REL / "Scripts" / "import_bo_wardrobe_ue.py"
REPORT_REL = STAGE_REL / "Docs" / "import_bo_wardrobe_report.json"


def _log(msg):
    unreal.log("[ChaogeWardrobe][MCP] " + str(msg))


def _warn(msg):
    try:
        unreal.log_warning("[ChaogeWardrobe][MCP] " + str(msg))
    except Exception:
        unreal.log("[ChaogeWardrobe][MCP][WARN] " + str(msg))


def _run():
    project_root = pathlib.Path(unreal.Paths.project_dir()).resolve()
    uproject = project_root / "ChaogeUE5.uproject"
    stage = project_root / STAGE_REL
    entry = project_root / ENTRY_REL
    report = project_root / REPORT_REL
    tex_dir = stage / "Assets" / "Textures"
    _log("paths project=%s uproject=%s stage=%s entry=%s report=%s" % (
        project_root, uproject.is_file(), stage.is_dir(), entry.is_file(), report))
    if not uproject.is_file():
        raise RuntimeError("ChaogeUE5.uproject not found under project_dir: %s" % project_root)
    if not stage.is_dir():
        raise RuntimeError("Stage/Characters/Wardrobe directory not found: %s" % stage)
    if not entry.is_file():
        raise RuntimeError("Import script not found: %s" % entry)
    if not tex_dir.is_dir():
        raise RuntimeError("Texture directory not found: %s" % tex_dir)

    spec = importlib.util.spec_from_file_location("chaoge_bo_wardrobe_import_entry", str(entry))
    if spec is None or spec.loader is None:
        raise RuntimeError("Cannot load import module spec from: %s" % entry)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.main()

    if not report.is_file():
        _warn("import finished but report is missing: %s" % report)
        return
    try:
        data = json.loads(report.read_text(encoding="utf-8"))
    except Exception as exc:
        _warn("cannot parse report %s: %s" % (report, exc))
        return
    _log("report success=%s material=%s textures=%s report=%s" % (
        data.get("success"),
        data.get("material_path"),
        data.get("imported"),
        report))
    if not data.get("success"):
        _warn("import failed: %s" % str(data.get("error", "unknown"))[:1200])


try:
    _run()
except Exception:
    _warn("MCP entry failed: " + traceback.format_exc())
