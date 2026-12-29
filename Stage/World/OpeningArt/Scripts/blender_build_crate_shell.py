# -*- coding: utf-8 -*-
"""Build the combined OpeningArt crate shell from original scan meshes.

Inputs (original scan LODs produced by extract_meshes.py + blender_lod_export.py):
  SourceAssets/Meshes/SM_OpeningArt_Crate.glb     (decimated Old_Wooden_Crate_01)
  SourceAssets/Meshes/SM_OpeningArt_CrateLid.glb  (decimated Old_Wooden_Crate_02 = plank lid)

Builds (in existing procedural box local coordinates, metres):
  lower crate body  z 0.0000..0.4516, width 0.98m, depth 0.56m, centred x=-0.02
  upper crate body  z 0.4506..0.9021 (1 mm overlap to avoid light leak)
  plank lid         z 0.9021..0.9966
  front opening cut through both crate bodies (every front triangle overlapping
  |Y|<0.395, 0.131<Z<0.885), plus interior scan shelf/battens inside the sand-tray
  volume cleared so the 5 procedural sand layers never intersect scan geometry;
  ragged cut edges hide behind the procedural frame columns / beams (door open too).

Output: SourceAssets/Meshes/SM_OpeningArt_CrateShell.glb (single mesh, no material)
Run:
  blender -b --factory-startup --python blender_build_crate_shell.py
"""
from __future__ import annotations

import json
import math
import pathlib
import struct
import sys
import time

import bpy
import bmesh
from mathutils import Matrix

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
STAGE = SCRIPT_DIR.parent
MESH_DIR = STAGE / "SourceAssets" / "Meshes"
OUT = MESH_DIR / "SM_OpeningArt_CrateShell.glb"
REPORT = STAGE / ".work" / "crate_shell_report.json"

# source mesh dimensions (metres, extracted bounds)
CRATE_SRC_W = 0.76032   # X_s (long)
CRATE_SRC_D = 0.44076   # Y_s (depth)
CRATE_SRC_H = 0.45157   # Z_s
LID_SRC_W = 0.76734     # X_l (long)
LID_SRC_D = 0.42730     # Y_l
LID_SRC_H = 0.09451     # Z_l

TARGET_W = 0.98
TARGET_D = 0.56
X_CENTER = -0.02
Z_LOWER = 0.0
Z_UPPER = CRATE_SRC_H - 0.001
Z_LID = Z_UPPER + CRATE_SRC_H - 0.0005

# opening rectangle in game local coordinates (UE: X forward, Y right, Z up)
# Z0 = 0.131 stays just above the patched bottom beam top (13.2cm) so no cut edge is
# exposed below the beam; the strip 13.1-13.2cm stays behind the beam.
OPEN_Y = 0.395
OPEN_Z0 = 0.131
OPEN_Z1 = 0.885


def log(msg):
    print("[OpeningArtCrateShell] " + str(msg), flush=True)


def transform_matrix(sx, sy, tx, ty, tz):
    """Blender coords after import are (X_scan, -Y_scan, Z_scan) metres.
    Map to game local (Xg, Yg, Zg) stored as Blender (Xg, -Yg, Zg):
      Xg = -Y_scan*sy + tx   (scan +Y -> game -X)
      Yg =  X_scan*sx        (scan +X -> game +Y)
      Zg =  Z_scan + tz
    In Blender coords: bx = Xg, by = -Yg, bz = Zg.
    """
    return Matrix((
        (0.0, sy, 0.0, tx),
        (-sx, 0.0, 0.0, ty),
        (0.0, 0.0, 1.0, tz),
        (0.0, 0.0, 0.0, 1.0),
    ))


def import_one(path):
    before = set(bpy.context.scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    new = [o for o in bpy.context.scene.objects if o not in before and o.type == "MESH"]
    if len(new) != 1:
        raise RuntimeError("expected one mesh from %s, got %d" % (path, len(new)))
    return new[0]


def apply_world_matrix(obj, mat):
    obj.matrix_world = mat @ obj.matrix_world
    bpy.context.view_layer.objects.active = obj
    for o in bpy.context.scene.objects:
        o.select_set(o == obj)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)


def cut_front_opening(obj):
    """Delete every front-wall triangle (any facing) projecting into the door opening.

    Removing only +X facing triangles leaves inner-thickness / side remnants of the scan
    shell inside the aperture that become visible once the procedural door opens. Deleting
    any triangle with max X > 0.15 whose Y/Z bounds intersect the opening rectangle leaves
    the whole aperture free of scan geometry; the (conservative) ragged boundary stays
    under the procedural frame columns / top beam / bottom beam.
    """
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    to_delete = []
    for f in bm.faces:
        # Blender coords = (Xg, -Yg, Zg); game Y = -b_y
        xs = [v.co.x for v in f.verts]
        ys = [-v.co.y for v in f.verts]
        zs = [v.co.z for v in f.verts]
        if max(xs) < 0.15:
            continue  # only geometry in front of the crate depth
        y_ov = max(ys) > -OPEN_Y and min(ys) < OPEN_Y
        z_ov = max(zs) > OPEN_Z0 and min(zs) < OPEN_Z1
        if y_ov and z_ov:
            to_delete.append(f)
    cut_y_min = cut_y_max = cut_z_min = cut_z_max = None
    if to_delete:
        ys_all = [-v.co.y for f in to_delete for v in f.verts]
        zs_all = [v.co.z for f in to_delete for v in f.verts]
        cut_y_min, cut_y_max = min(ys_all), max(ys_all)
        cut_z_min, cut_z_max = min(zs_all), max(zs_all)
    for f in to_delete:
        bm.faces.remove(f)
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return len(to_delete), (cut_y_min, cut_y_max, cut_z_min, cut_z_max)


def clear_cavity_clutter(obj):
    """Delete interior scan faces inside the volume owned by the procedural sand trays.

    The two stacked scan crates bring their own horizontal divider (lower-top / upper-bottom)
    and internal battens; without this the 5 procedural sand layers (X -22..16, Z 13..78 cm)
    would intersect that scan shelf. Only outer side/back/lid shell surfaces are kept.
    """
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    to_delete = []
    for f in bm.faces:
        # Only delete a triangle when ALL of its vertices sit inside the cavity box bounded by
        # the procedural cover: side boxes inner faces at |Y|=43.5cm, bottom beam covers
        # Z<=13.2cm, dark back plate at X=-23.6cm, top beam starts at 87.5cm. Triangles that
        # touch the outer side walls / lid / back wall stay, so the outer scan shell never
        # gets holes or ragged notches.
        inside = True
        for v in f.verts:
            if not (-0.235 <= v.co.x <= 0.30 and abs(v.co.y) <= 0.435 and 0.125 <= v.co.z <= 0.895):
                inside = False
                break
        if inside:
            to_delete.append(f)
    for f in to_delete:
        bm.faces.remove(f)
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return len(to_delete)


def tri_count(obj):
    return sum(max(0, len(p.vertices) - 2) for p in obj.data.polygons)


def main():
    t0 = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sw = TARGET_W / CRATE_SRC_W
    sd = TARGET_D / CRATE_SRC_D
    sw_l = TARGET_W / LID_SRC_W
    sd_l = TARGET_D / LID_SRC_D

    lower = import_one(MESH_DIR / "SM_OpeningArt_Crate.glb")
    upper = import_one(MESH_DIR / "SM_OpeningArt_Crate.glb")
    lid = import_one(MESH_DIR / "SM_OpeningArt_CrateLid.glb")

    apply_world_matrix(lower, transform_matrix(sw, sd, X_CENTER, 0.0, Z_LOWER))
    apply_world_matrix(upper, transform_matrix(sw, sd, X_CENTER, 0.0, Z_UPPER))
    apply_world_matrix(lid, transform_matrix(sw_l, sd_l, X_CENTER, 0.0, Z_LID))

    rem_lower, cut_bounds_lower = cut_front_opening(lower)
    rem_upper, cut_bounds_upper = cut_front_opening(upper)
    log("cut front opening faces: lower=%d upper=%d bounds_lower_yz=%s bounds_upper_yz=%s" % (
        rem_lower, rem_upper, cut_bounds_lower, cut_bounds_upper))
    clut_lower = clear_cavity_clutter(lower)
    clut_upper = clear_cavity_clutter(upper)
    clut_lid = clear_cavity_clutter(lid)
    log("cleared interior scan clutter faces: lower=%d upper=%d lid=%d" % (clut_lower, clut_upper, clut_lid))

    # Join all three parts into one mesh.
    for o in bpy.context.scene.objects:
        o.select_set(False)
    for o in (lower, upper, lid):
        o.select_set(True)
    bpy.context.view_layer.objects.active = lower
    bpy.ops.object.join()
    obj = lower
    obj.name = "SM_OpeningArt_CrateShell"
    obj.data.name = "SM_OpeningArt_CrateShell"
    obj.data.materials.clear()

    # Clear imported custom normals, set smooth + sharp edges by angle.
    for o in bpy.context.scene.objects:
        o.select_set(o == obj)
    bpy.context.view_layer.objects.active = obj
    try:
        bpy.ops.mesh.customdata_custom_splitnormals_clear()
    except Exception as exc:
        log("custom normals clear skipped: %s" % exc)
    me = obj.data
    for p in me.polygons:
        p.use_smooth = True
    bm = bmesh.new()
    bm.from_mesh(me)
    thresh = math.radians(42.0)
    for e in bm.edges:
        if len(e.link_faces) == 2:
            try:
                ang = e.calc_face_angle(0.0)
            except Exception:
                ang = 0.0
            e.smooth = ang < thresh
        else:
            e.smooth = True
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    me.update()

    # Save stats
    coords = [obj.matrix_world @ v.co for v in me.vertices]
    mn = [min(c[i] for c in coords) for i in range(3)]
    mx = [max(c[i] for c in coords) for i in range(3)]
    # Note Blender y = -Y_game; compute game bounds
    game_bounds = {
        "min": [round(mn[0], 5), round(-mx[1], 5), round(mn[2], 5)],
        "max": [round(mx[0], 5), round(-mn[1], 5), round(mx[2], 5)],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    for o in bpy.context.scene.objects:
        o.select_set(o == obj)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.gltf(
        filepath=str(OUT),
        export_format="GLB",
        use_selection=True,
        export_apply=False,
        export_yup=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="NONE",
        export_animations=False,
        export_skins=False,
        export_morph=False,
        export_cameras=False,
        export_lights=False,
    )
    data = OUT.read_bytes()
    stats = {
        "out": "SourceAssets/Meshes/SM_OpeningArt_CrateShell.glb",
        "bytes": len(data),
        "triangles": tri_count(obj),
        "vertices": len(me.vertices),
        "bounds_ue_game_m": game_bounds,
        "cut_faces": {"lower": rem_lower, "upper": rem_upper},
        "clutter_faces": {"lower": clut_lower, "upper": clut_upper, "lid": clut_lid},
        "cut_bounds_yz_m": {"lower": cut_bounds_lower, "upper": cut_bounds_upper},
        "opening_cut_game_m": {"abs_y_lt": OPEN_Y, "z0": OPEN_Z0, "z1": OPEN_Z1},
        "source_parts": ["SourceAssets/Meshes/SM_OpeningArt_Crate.glb",
                         "SourceAssets/Meshes/SM_OpeningArt_Crate.glb",
                         "SourceAssets/Meshes/SM_OpeningArt_CrateLid.glb"],
        "z_layout_m": {"lower": Z_LOWER, "upper": Z_UPPER, "lid": Z_LID},
        "elapsed_s": round(time.time() - t0, 2),
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log("DONE tris=%d verts=%d bounds=%s bytes=%d %.1fs" % (
        stats["triangles"], stats["vertices"], game_bounds, stats["bytes"], stats["elapsed_s"]))


if __name__ == "__main__":
    main()
