#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""06: Assemble the nominal pendulum + worker-station preview scene from the
exported FBX files (round-trip verification), save the editable master blend and
render native Cycles previews (CPU, 8 threads, low samples).

Usage:
  blender -b --factory-startup -t 8 --python 06_assemble_preview.py -- [--quick|--all|--save-only]
"""
from __future__ import annotations

import json
import math
import pathlib
import sys

import bpy
from mathutils import Matrix, Vector

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pendulum_art_common as C  # noqa: E402

STATION_ORIGIN = Vector((5.4, 4.0, -20.0))
STATION_YAW = math.radians(79.9)


def import_fbx(name: str, mats: dict):
    mat_by_name = {m.name: m for m in mats.values()}
    path = C.FBX_DIR / f"{name}.fbx"
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=str(path))
    new = [o for o in bpy.context.scene.objects if o not in before]
    meshes = [o for o in new if o.type == "MESH"]
    assert len(meshes) == 1, (name, [o.name for o in meshes])
    obj = meshes[0]
    obj.name = name
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    obj.select_set(False)
    obj.data.name = name
    for i, slot in enumerate(obj.material_slots):
        base = slot.material.name.split(".")[0] if slot.material else ""
        if base in mat_by_name:
            slot.material = mat_by_name[base]
        else:
            raise RuntimeError(f"{name}: unexpected material slot {i} {base}")
    return obj


def dup_linked(obj, name: str, loc, scale=1.0, rot_z=0.0):
    d = obj.copy()
    d.name = name
    bpy.context.scene.collection.objects.link(d)
    d.location = Vector(loc)
    d.scale = (scale, scale, scale)
    d.rotation_euler = (0.0, 0.0, rot_z)
    return d


def place_between(obj, start: Vector, end: Vector, nominal_len: float):
    d = end - start
    length = d.length
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = d.normalized().to_track_quat("Z", "Y")
    obj.location = start
    obj.scale = (1.0, 1.0, length / nominal_len)


def make_preview_ground(mats):
    # preview-only ground plane using the real CC0 stone PBR maps (not a deliverable asset)
    mat = bpy.data.materials.new("Preview_Ground")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (34.0, 34.0, 1.0)
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(C.TEX_DIR / "T_Pendulum_Stone_D.jpg"))
    nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
    hs = nt.nodes.new("ShaderNodeHueSaturation")
    hs.inputs["Saturation"].default_value = 0.72
    hs.inputs["Value"].default_value = 1.15
    nt.links.new(tex.outputs["Color"], hs.inputs["Color"])
    mix = nt.nodes.new("ShaderNodeMixRGB")
    mix.blend_type = "MULTIPLY"
    mix.inputs["Fac"].default_value = 1.0
    mix.inputs["Color2"].default_value = (0.82, 0.72, 0.62, 1.0)
    nt.links.new(hs.outputs["Color"], mix.inputs["Color1"])
    nt.links.new(mix.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.95
    rtex = nt.nodes.new("ShaderNodeTexImage")
    rtex.image = bpy.data.images.load(str(C.TEX_DIR / "T_Pendulum_Stone_N.jpg"))
    rtex.image.colorspace_settings.name = "Non-Color"
    nt.links.new(mp.outputs["Vector"], rtex.inputs["Vector"])
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    comb = nt.nodes.new("ShaderNodeCombineColor")
    nt.links.new(rtex.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Red"], comb.inputs["Red"])
    nt.links.new(sep.outputs["Green"], inv.inputs[1])
    nt.links.new(inv.outputs["Value"], comb.inputs["Green"])
    nt.links.new(sep.outputs["Blue"], comb.inputs["Blue"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = 0.8
    nt.links.new(comb.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    bpy.ops.mesh.primitive_plane_add(size=180.0, location=(0.0, 0.0, -20.0))
    ground = bpy.context.object
    ground.name = "Preview_Ground"
    ground.data.materials.append(mat)
    return ground


def build_scene(mats, roundtrip_report):
    assets = {}
    for nm in ("SM_Pendulum_TowerA", "SM_Pendulum_TowerB", "SM_Pendulum_Lintel",
               "SM_Pendulum_SwingRig", "SM_Pendulum_Bob"):
        ob = import_fbx(nm, mats)
        assets[nm] = ob
        roundtrip_report[nm] = C.mesh_stats(ob)
    for nm in ("SM_Pendulum_PulleyStand", "SM_Pendulum_RopeAnchor", "SM_PullRope_Short", "SM_PullRope_Long"):
        ob = import_fbx(nm, mats)
        assets[nm] = ob
        roundtrip_report[nm] = C.mesh_stats(ob)

    # nominal pendulum: pivot at (0,0,0), terrain at z=-20
    assets["SM_Pendulum_TowerA"].location = (-C.TOWER_X, 0.0, C.TOWER_BASE_Z)
    assets["SM_Pendulum_TowerB"].location = (C.TOWER_X, 0.0, C.TOWER_BASE_Z)
    assets["SM_Pendulum_Lintel"].location = (0.0, 0.0, 0.0)
    assets["SM_Pendulum_SwingRig"].location = (0.0, 0.0, 0.0)
    bob = assets["SM_Pendulum_Bob"]
    bob.location = (0.0, 0.0, C.BOB_Z)
    bob.scale = (C.BOB_R, C.BOB_R, C.BOB_R)

    # worker station (nominal ground z=-20)
    P0 = STATION_ORIGIN.copy()
    yaw = STATION_YAW
    stand = assets["SM_Pendulum_PulleyStand"]
    stand.location = P0
    stand.rotation_euler = (0.0, 0.0, yaw)
    fwd = Vector((math.cos(yaw), math.sin(yaw), 0.0))
    S_exit = P0 + Vector((0.0, 0.0, 1.343))
    Hand = P0 + fwd * 2.00 + Vector((0.0, 0.0, 1.245))
    End_dir = Matrix.Rotation(math.radians(-4.0), 3, "Z") @ fwd
    End = Hand + End_dir * 2.72 + Vector((0.0, 0.0, -0.225))   # rope tie at ground+1.02
    place_between(assets["SM_PullRope_Short"], S_exit, Hand, 2.02)
    place_between(assets["SM_PullRope_Long"], Hand, End, 2.71)
    anchor = assets["SM_Pendulum_RopeAnchor"]
    anchor.location = (End.x, End.y, -20.0)
    anchor.rotation_euler = (0.0, 0.0, yaw - math.radians(4.0))

    ground = make_preview_ground(mats)
    return assets, ground


def add_composition_clones(assets):
    clones = []
    specs = [
        (17.3, 7.0, 1.08, 0.0),
        (34.8, 14.2, 0.94, 0.0),
        (53.5, 21.5, 1.04, 0.0),
        (-17.2, 8.4, 0.97, 0.0),
        (-34.5, 17.4, 1.10, 0.0),
        (-52.0, 27.0, 0.91, 0.0),
    ]
    for ci, (dx, dy, sc, rz) in enumerate(specs):
        for nm in ("SM_Pendulum_TowerA", "SM_Pendulum_TowerB", "SM_Pendulum_Lintel",
                   "SM_Pendulum_SwingRig", "SM_Pendulum_Bob"):
            src = assets[nm]
            loc = Vector((dx, dy, 0.0)) + src.location * sc
            d = dup_linked(src, f"Clone{ci}_{nm}", loc, scale=sc, rot_z=rz)
            d.scale = (sc, sc, sc)
            clones.append(d)
    return clones


def relink_images_relative():
    for img in bpy.data.images:
        if img.source != "FILE":
            continue
        base = pathlib.Path(img.filepath).name
        if (C.TEX_DIR / base).is_file():
            img.filepath = "//../Textures/" + base


def render_shot(scene, name, loc, target, lens=35.0, res=(1280, 720), samples=48):
    print("RENDER", name, flush=True)
    return C.render_camera(scene, name, loc, target, lens=lens, out_path=C.PREVIEW_DIR / (name + ".png"),
                           res=res, samples=samples)


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    quick = "--quick" in argv
    render_all = "--all" in argv
    save_only = "--save-only" in argv
    C.reset_scene()
    C.ensure_dirs()
    mats = C.build_materials()
    roundtrip = {}
    assets, ground = build_scene(mats, roundtrip)
    scene = bpy.context.scene
    C.setup_cycles_preview(scene, res=(1280, 720), samples=48, exposure=0.65, sun_energy=7.0, sky_strength=1.0)

    if save_only or render_all:
        (C.EVIDENCE_DIR / "fbx_roundtrip_report.json").write_text(
            json.dumps({"note": "Re-import of exported FBX into a clean factory-startup Blender scene; bounds/tris/UV/materials.",
                        "assets": roundtrip}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        relink_images_relative()
        C.save_blend(C.BLEND_DIR / "00_PendulumArt_Master.blend")
        print("SAVED master", flush=True)
    if save_only:
        return 0

    if quick:
        render_shot(scene, "quick_full", (17.8, -32.5, -18.3), (0.0, 0.0, -9.4), lens=25.0, res=(800, 450), samples=16)
        render_shot(scene, "quick_saddle", (3.4, -4.4, 1.85), (0.0, 0.0, 0.86), lens=34.0, res=(800, 450), samples=16)
        render_shot(scene, "quick_bob", (3.9, -5.2, -15.2), (0.0, 0.0, -18.25), lens=36.0, res=(800, 450), samples=16)
        render_shot(scene, "quick_pulley", (10.3, 1.4, -17.2), (5.95, 6.7, -18.80), lens=27.0, res=(800, 450), samples=16)
        render_shot(scene, "quick_towertop", (-10.4, -6.8, 0.9), (-5.2, 0.0, 0.65), lens=34.0, res=(800, 450), samples=16)
        return 0

    if render_all:
        render_shot(scene, "01_hero_low_angle", (17.8, -32.5, -18.3), (0.0, 0.0, -9.4), lens=25.0, res=(1280, 720), samples=48)
        render_shot(scene, "02_lintel_saddle_closeup", (3.4, -4.4, 1.85), (0.0, 0.0, 0.86), lens=34.0, res=(1280, 720), samples=48)
        render_shot(scene, "03_bob_cradle_closeup", (3.9, -5.2, -15.2), (0.0, 0.0, -18.25), lens=36.0, res=(1280, 720), samples=52)
        render_shot(scene, "04_tower_bearing_closeup", (-10.4, -6.8, 0.9), (-5.2, 0.0, 0.65), lens=34.0, res=(1280, 720), samples=48)
        render_shot(scene, "05_tower_shaft_base_closeup", (-11.2, -8.2, -14.0), (-5.3, -0.6, -16.7), lens=28.0, res=(1280, 720), samples=44)
        render_shot(scene, "06_pulley_rig_closeup", (9.7, 2.2, -17.15), (5.85, 6.55, -18.70), lens=29.0, res=(1280, 720), samples=48)
        clones = add_composition_clones(assets)
        render_shot(scene, "07_wide_array", (43.0, -61.0, 0.8), (2.0, 12.0, -7.8), lens=23.0, res=(1280, 720), samples=40)
        for c in clones:
            bpy.data.objects.remove(c, do_unlink=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
