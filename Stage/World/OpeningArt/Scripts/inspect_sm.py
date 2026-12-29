#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Inspect StaticMesh packages: trailer payloads -> MeshDescription stats."""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import uasset_payload as up
import mesh_description as md
import uasset_lite as ul


def stats_from_mesh(mesh):
    out = {}
    verts = mesh["containers"]["Vertices"]["channels"][0]
    vpos = verts["attrs"].get("Position ")
    vl = vpos["channels"][0]["values"] if vpos else []
    if vl:
        xs = [p[0] for p in vl]
        ys = [p[1] for p in vl]
        zs = [p[2] for p in vl]
        out["bounds_min"] = [min(xs), min(ys), min(zs)]
        out["bounds_max"] = [max(xs), max(ys), max(zs)]
        out["size"] = [max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)]
    tri = mesh["containers"].get("Triangles")
    if tri:
        tch = tri["channels"][0]
        out["triangles"] = len(tch["allocated"])
        pgi = tch["attrs"].get("PolygonGroupIndex")
        if pgi:
            vals = pgi["channels"][0]["values"]
            hist = {}
            for v in vals:
                hist[v] = hist.get(v, 0) + 1
            out["polygon_group_hist"] = hist
    pg = mesh["containers"].get("PolygonGroups")
    if pg:
        pgch = pg["channels"][0]
        slot = pgch["attrs"].get("ImportedMaterialSlotName")
        if slot:
            out["slot_names"] = slot["channels"][0]["values"]
    out["attrs"] = {k: list(v["channels"][0]["attrs"].keys()) for k, v in mesh["containers"].items() if v.get("channels")}
    return out


def inspect_sm(path: pathlib.Path, only_payload=None, max_tris=None):
    data = path.read_bytes()
    pkg = ul.parse_package(path)
    exp = None
    for e in pkg["exports"]:
        if ul.export_class(pkg, e) == "StaticMesh":
            exp = e
            break
    info = {"file": path.name, "bytes": len(data)}
    if exp:
        props, _ = ul.read_export_props(pkg, exp)
        pd = {p["name"]: p for p in props}
        sm = pd.get("SourceModels")
        if sm:
            # array count is first int32 of the array property value
            info["source_models_count"] = int.from_bytes(sm["value"][:4], "little")
        eb = pd.get("ExtendedBounds")
        if eb:
            # nested tagged property list; just record raw length
            info["extended_bounds_bytes"] = eb["size"]
        nan = pd.get("NaniteSettings")
        if nan:
            info["nanite_bytes"] = nan["size"]
    trailer = up.parse_package_trailer(data)
    info["payloads"] = []
    for pi, ent in enumerate(trailer["entries"]):
        if only_payload is not None and pi != only_payload:
            info["payloads"].append({"index": pi, "skipped": True})
            continue
        t0 = time.time()
        raw, binfo = up.decompress_buffer(data, ent["data_offset"])
        p = {"index": pi, "raw_bytes": len(raw), "method": binfo["method"], "decomp_s": round(time.time() - t0, 2)}
        try:
            mesh = md.parse_mesh_description(raw, False)
            p.update(stats_from_mesh(mesh))
            p["parsed_bytes"] = mesh["parsed_bytes"]
            p["element_types"] = mesh["element_types"]
        except Exception as exc:
            p["mesh_error"] = "%s: %s" % (type(exc).__name__, exc)
            p["head"] = raw[:48].hex(" ")
        info["payloads"].append(p)
    return info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--payload", type=int, default=None)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    all_info = []
    for raw_path in args.paths:
        p = pathlib.Path(raw_path)
        info = inspect_sm(p, args.payload)
        all_info.append(info)
        print("===", p.name)
        print("  staticmesh source_models=%s payloads=%d" % (info.get("source_models_count"), len(info["payloads"])))
        for pl in info["payloads"]:
            if pl.get("skipped"):
                continue
            keys = ["index", "raw_bytes", "method", "decomp_s", "triangles", "bounds_min", "bounds_max", "size",
                    "slot_names", "polygon_group_hist", "mesh_error", "head"]
            print("  payload", {k: pl.get(k) for k in keys if k in pl})
    if args.json:
        print(json.dumps(all_info, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    raise SystemExit(main())
