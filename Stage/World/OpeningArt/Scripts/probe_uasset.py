#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only CLI probe for UE5.9 .uasset files (used during OpeningArt prep)."""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import uasset_lite as ul


def summarize_prop(pkg, prop):
    val = ul.decode_simple_value(prop)
    if isinstance(val, bytes):
        out = {"hex": val[:48].hex(), "len": len(val)}
    elif isinstance(val, tuple):
        out = list(val)
    else:
        out = val
    return {
        "name": prop["name"],
        "types": prop["types"],
        "struct": prop["struct_type"],
        "size": prop["size"],
        "flags": prop["flags"],
        "value": out,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--props", action="store_true")
    ap.add_argument("--max-props", type=int, default=80)
    args = ap.parse_args()

    pkg = ul.parse_package(pathlib.Path(args.path))
    info = {
        "path": pkg["path"],
        "package_name": pkg["package_name"],
        "ue4": pkg["ue4"],
        "ue5": pkg["ue5"],
        "legacy": pkg["legacy"],
        "package_flags": pkg["package_flags"],
        "total_header_size": pkg["total_header_size"],
        "names": pkg["name_count"],
        "imports": [
            {
                "class": i["class_name"],
                "name": i["name"],
                "package": ul.import_package_path(pkg, i),
            }
            for i in pkg["imports"]
        ],
        "exports": [
            {
                "name": e["name"],
                "class": ul.export_class(pkg, e),
                "outer": ul.ref_name(pkg, e["outer_index"]),
                "size": e["size"],
                "offset": e["offset"],
                "script": [e["script_start"], e["script_end"]],
            }
            for e in pkg["exports"]
        ],
    }
    if args.props:
        props_out = []
        for e in pkg["exports"]:
            try:
                props, end = ul.read_export_props(pkg, e)
            except Exception as exc:
                props_out.append({"export": e["name"], "error": "%s: %s" % (type(exc).__name__, exc)})
                continue
            item = {
                "export": e["name"],
                "class": ul.export_class(pkg, e),
                "props_end_rel": end - e["offset"],
                "size": e["size"],
                "props": [summarize_prop(pkg, p) for p in props[: args.max_props]],
                "total_props": len(props),
            }
            props_out.append(item)
        info["export_props"] = props_out

    if args.json:
        print(json.dumps(info, ensure_ascii=False, indent=2, default=str))
    else:
        print("=== %s" % info["package_name"])
        print("ue4=%d ue5=%d flags=%#x header=%d names=%d imports=%d exports=%d" % (
            info["ue4"], info["ue5"], info["package_flags"], info["total_header_size"],
            info["names"], len(info["imports"]), len(info["exports"])))
        for i, imp in enumerate(info["imports"]):
            print("  imp[%d] %-28s %-44s pkg=%s" % (i, imp["class"], imp["name"], imp["package"]))
        for i, exp in enumerate(info["exports"]):
            print("  exp[%d] %-48s %-34s outer=%s size=%d off=%d" % (
                i, exp["name"], exp["class"], exp["outer"], exp["size"], exp["offset"]))
        if args.props:
            for item in info.get("export_props", []):
                print("  -- export %s (%s) props_end=%s/%s total=%s" % (
                    item.get("export"), item.get("class"), item.get("props_end_rel"),
                    item.get("size"), item.get("total_props")))
                if "error" in item:
                    print("     ERROR:", item["error"])
                    continue
                for pr in item["props"]:
                    print("     %-34s %-18s s=%-4d %r" % (
                        pr["name"], "/".join(pr["types"]), pr["size"], pr["value"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
