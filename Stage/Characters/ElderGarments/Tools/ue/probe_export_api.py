# -*- coding: utf-8 -*-
import json
import unreal

out = {}
out["Exporter_methods"] = [x for x in dir(unreal.Exporter) if not x.startswith("_")]
out["AssetTools_export_methods"] = [x for x in dir(unreal.AssetTools) if "export" in x.lower()]
out["AssetToolsHelpers_methods"] = [x for x in dir(unreal.AssetToolsHelpers) if not x.startswith("_")]
out["AssetExportTask_props"] = [x for x in dir(unreal.AssetExportTask) if not x.startswith("_") and x not in (
    "cast", "get_class", "get_default_object", "get_name", "get_outer", "get_outermost", "get_package", "get_path_name",
    "get_typed_outer", "get_world", "is_package_external", "rename", "set_editor_property", "set_editor_properties",
    "set_flags", "set_name", "set_outer", "set_package_external", "static_class", "modify", "get_editor_property",
    "get_full_name", "get_fname", "set_fname", "get_outermost", "is_rooted", "root", "unroot", "add_to_root", "remove_from_root")]
json.dumps(out, ensure_ascii=False)
