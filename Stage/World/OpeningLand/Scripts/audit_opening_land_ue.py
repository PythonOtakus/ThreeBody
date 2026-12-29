#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only in-editor audit for OpeningLand (run inside resident UE 5.9).

Loads the 13 scan meshes + OpeningLand materials/MIs/textures, records real
bounds / LODs / triangle counts / resolved material slots / parameter names
and writes Stage/World/OpeningLand/Reports/ue_audit_report.json.  It never saves or
modifies any asset, never opens a window, never triggers compilation.
"""
from __future__ import annotations

import json
import traceback
from pathlib import Path

try:
    import unreal  # type: ignore
except Exception as exc:  # pragma: no cover
    raise SystemExit("audit_opening_land_ue.py must run inside the UE 5.9 editor: %s" % exc)

PREFIX = "[ThreeBodyOpeningLandAudit]"


def _stage() -> Path:
    here = Path(__file__).resolve()
    cand = here.parents[1]
    if (cand / "Scripts").is_dir():
        return cand
    return Path(unreal.Paths.project_dir()).resolve() / "Stage" / "World" / "OpeningLand"


def _get(obj, name, default=None):
    try:
        v = obj.get_editor_property(name)
        return v
    except Exception:
        return default


def _safe(fn, default=None):
    try:
        return fn()
    except Exception as exc:
        return default if default is not None else {"error": str(exc)}


def _asset(package_path: str):
    return unreal.EditorAssetLibrary.load_asset(package_path)


def main():
    stage = _stage()
    manifest = json.loads((stage / "Data/assets_manifest.json").read_text(encoding="utf-8"))
    report = {"schema": 1, "readonly": True, "meshes": [], "materials": {}, "material_instances": [], "textures": {}}
    loader = getattr(unreal, "load_object", None)
    for a in manifest["assets"]:
        entry = {"id": a["id"], "path": a["mesh"], "expected_relay": a["relay_mi"]}
        mesh = None
        if loader is not None:
            try:
                mesh = loader(None, a["mesh"])
            except Exception as exc:
                entry["load_object_error"] = str(exc)
        if mesh is None:
            try:
                mesh = unreal.EditorAssetLibrary.load_asset(a["mesh"].split(".")[0])
            except Exception as exc:
                entry["load_error"] = str(exc)
        if mesh is None:
            entry["missing"] = True
            report["meshes"].append(entry)
            continue
        entry["class"] = mesh.get_class().get_name()
        entry["lods"] = _safe(lambda: int(mesh.get_num_lods()), -1)
        entry["tris_lod0"] = _safe(lambda: int(mesh.get_num_triangles(0)), -1)
        b = _safe(lambda: mesh.get_bounds(), None)
        if b is not None and not isinstance(b, dict):
            try:
                entry["bounds_origin_m"] = [round(float(x) * 0.01, 3) for x in (b.origin.x, b.origin.y, b.origin.z)]
                entry["bounds_extent_m"] = [round(float(x) * 0.01, 3) for x in (b.box_extent.x, b.box_extent.y, b.box_extent.z)]
                entry["bounds_extent_xy_radius_m"] = round((float(b.box_extent.x) ** 2 + float(b.box_extent.y) ** 2) ** 0.5 * 0.01, 3)
            except Exception as exc:
                entry["bounds_error"] = str(exc)
        mats = _safe(lambda: mesh.get_editor_property("static_materials"), [])
        slot0 = {}
        try:
            m0 = None
            for sm in mats:
                mi = sm.get_editor_property("material_interface")
                if mi is not None:
                    m0 = mi
                    break
            if m0 is not None:
                slot0["path"] = m0.get_path_name()
                try:
                    slot0["parent"] = m0.get_editor_property("parent").get_path_name()
                except Exception:
                    pass
        except Exception as exc:
            slot0["error"] = str(exc)
        entry["slot0_material"] = slot0
        try:
            entry["nanite_enabled"] = bool(_get(mesh, "nanite_settings").enabled)
        except Exception:
            pass
        report["meshes"].append(entry)

    mel = unreal.MaterialEditingLibrary
    own = {
        "terrain": "/Game/Chaoge/OpeningLand/Materials/M_OpeningLand_Terrain",
        "decal": "/Game/Chaoge/OpeningLand/Materials/M_OpeningLand_Footprint_Decal",
    }
    for key, path in own.items():
        mat = _asset(path)
        if mat is None:
            report["materials"][key] = {"path": path, "missing": True}
            continue
        info = {"path": path, "exists": True, "class": mat.get_class().get_name()}
        for k, getter in (("scalars", lambda: [str(x) for x in mel.get_scalar_parameter_names(mat)]),
                          ("vectors", lambda: [str(x) for x in mel.get_vector_parameter_names(mat)]),
                          ("textures", lambda: [str(x) for x in mel.get_texture_parameter_names(mat)])):
            info[k] = _safe(getter, [])
        info["domain"] = str(_get(mat, "material_domain", "?"))
        info["blend_mode"] = str(_get(mat, "blend_mode", "?"))
        info["expressions"] = _safe(lambda: int(mel.get_num_material_expressions(mat)), -1)
        info["base_color_connected"] = _safe(lambda: bool(mel.is_material_property_connected(mat, unreal.MaterialProperty.MP_BASE_COLOR)), None)
        info["opacity_connected"] = _safe(lambda: bool(mel.is_material_property_connected(mat, unreal.MaterialProperty.MP_OPACITY)), None)
        report["materials"][key] = info

    mi_paths = [
        "/Game/Chaoge/OpeningLand/Materials/MI_OpeningLand_Rock_Buff",
        "/Game/Chaoge/OpeningLand/Materials/MI_OpeningLand_Rock_Cold",
        "/Game/Chaoge/OpeningLand/Materials/MI_OpeningLand_Rock_Dark",
        "/Game/Chaoge/OpeningLand/Materials/MI_OpeningLand_Footprint_Leader",
        "/Game/Chaoge/OpeningLand/Materials/MI_OpeningLand_Footprint_Follower",
    ] + [a["relay_mi"] for a in manifest["assets"] if not a["existing_in_project"]]
    for path in mi_paths:
        mi = _asset(path)
        if mi is None:
            report["material_instances"].append({"path": path, "missing": True})
            continue
        par = _safe(lambda: mi.get_editor_property("parent").get_path_name(), "")
        report["material_instances"].append({"path": path, "exists": True, "class": mi.get_class().get_name(), "parent": par})

    for name in ("T_OpeningLand_Footprint_Leader", "T_OpeningLand_Footprint_Follower"):
        path = "/Game/Chaoge/OpeningLand/Textures/" + name
        tex = _asset(path)
        if tex is None:
            report["textures"][name] = {"path": path, "missing": True}
            continue
        report["textures"][name] = {
            "path": path, "exists": True, "srgb": _safe(lambda: bool(_get(tex, "srgb", None)), None),
            "compression": _safe(lambda: str(_get(tex, "compression_settings", "?")), "?"),
            "size_x": _safe(lambda: int(tex.blueprint_get_size_x()), -1),
            "size_y": _safe(lambda: int(tex.blueprint_get_size_y()), -1),
            "address_x": _safe(lambda: str(_get(tex, "address_x", "?")), "?"),
            "address_y": _safe(lambda: str(_get(tex, "address_y", "?")), "?"),
        }
    report["ok"] = all(not m.get("missing") for m in report["meshes"]) and all(
        not m.get("missing") for m in report["material_instances"]) and all(not v.get("missing") for v in report["textures"].values())
    return report


_R = None
try:
    _R = main()
except Exception as _exc:
    _R = {"ok": False, "error": str(_exc), "trace": traceback.format_exc()[-2000:]}
try:
    _out = _stage() / "Reports/ue_audit_report.json"
    _out.write_text(json.dumps(_R, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
except Exception as _e:
    try:
        unreal.log_warning(PREFIX + " write failed: %s" % _e)
    except Exception:
        pass
try:
    unreal.log(PREFIX + " RESULT " + json.dumps(_R, ensure_ascii=False)[:8000])
except Exception:
    pass
