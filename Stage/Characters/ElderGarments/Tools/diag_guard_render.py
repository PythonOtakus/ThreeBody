#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Diagnostic render of extracted Guard sections (Cycles CPU, low samples)."""
import math
import pathlib
import sys

import bpy
import numpy as np
from mathutils import Vector

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
NPZ = STAGE / "Work" / "guard_extract" / "SK_Guard_LOD0.npz"
OUT = STAGE / "Work" / "guard_extract"
COLORS = {
    0: (0.65, 0.22, 0.16, 1),  # Clo
    1: (0.85, 0.62, 0.15, 1),  # Misc
    2: (0.20, 0.35, 0.65, 1),  # Pants
    3: (0.20, 0.55, 0.30, 1),  # Skirt
    4: (0.55, 0.30, 0.65, 1),  # Weapon
    5: (0.35, 0.65, 0.68, 1),  # Transparent
}
NAMES = {0: "Clo", 1: "Misc", 2: "Pants", 3: "Skirt", 4: "Weapon", 5: "Transparent"}


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 12
    scene.cycles.use_denoising = True
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 4
    scene.render.resolution_x = 600
    scene.render.resolution_y = 800
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"
    scene.world = bpy.data.worlds.new("W")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.18, 0.18, 0.19, 1)
    bg.inputs[1].default_value = 0.7

    data = np.load(NPZ)
    for m in range(6):
        pos = data[f"mat{m}_pos"].astype(np.float64)
        tri = data[f"mat{m}_tri"].astype(np.int32)
        # UE (x left, y front, z up) cm -> Blender model (-x, y, z) m
        verts = np.stack([-pos[:, 0], pos[:, 1], pos[:, 2]], axis=1) * 0.01
        # mirror X flips winding -> swap two indices
        tri = tri[:, [0, 2, 1]]
        me = bpy.data.meshes.new(f"Sec{m}_{NAMES[m]}")
        me.from_pydata(verts.tolist(), [], tri.tolist())
        me.update()
        for p in me.polygons:
            p.use_smooth = True
        ob = bpy.data.objects.new(f"Sec{m}_{NAMES[m]}", me)
        scene.collection.objects.link(ob)
        mat = bpy.data.materials.new(f"Mat{m}")
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes["Principled BSDF"]
        bsdf.inputs["Base Color"].default_value = COLORS[m]
        bsdf.inputs["Roughness"].default_value = 0.65
        me.materials.append(mat)
        # print component stats via bbox
        print("SECTION", m, NAMES[m], "verts", len(verts), "tris", len(tri),
              "bbox", np.round(verts.min(0), 2), np.round(verts.max(0), 2))

    # Ground
    bpy.ops.mesh.primitive_plane_add(size=4.0, location=(0, 0, -0.002))
    g = bpy.context.object
    gm = bpy.data.materials.new("G")
    gm.use_nodes = True
    gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.12, 0.12, 0.12, 1)
    g.data.materials.append(gm)

    # Lights
    def light(name, loc, energy, size, color=(1, 1, 1)):
        ld = bpy.data.lights.new(name, "AREA")
        ld.energy = energy
        ld.size = size
        ld.color = color
        lo = bpy.data.objects.new(name, ld)
        lo.location = loc
        scene.collection.objects.link(lo)
        direction = Vector((0, 0, 1.0)) - lo.location
        lo.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    light("Key", (2.0, 3.0, 3.2), 500, 2.0, (1.0, 0.93, 0.85))
    light("Fill", (-2.5, 1.5, 2.2), 250, 2.5, (0.8, 0.88, 1.0))
    light("Rim", (0.5, -3.0, 2.8), 350, 1.5, (1.0, 0.9, 0.8))

    cam_d = bpy.data.cameras.new("Cam")
    cam_d.lens = 62
    cam = bpy.data.objects.new("Cam", cam_d)
    scene.collection.objects.link(cam)
    scene.camera = cam
    target = Vector((0, 0, 0.95))
    views = {"front": (0, 3.6, 1.05), "side": (3.6, 0.1, 1.05), "back": (0, -3.6, 1.05),
             "threeq": (2.4, 2.8, 1.25)}
    for name, loc in views.items():
        cam.location = Vector(loc)
        cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(OUT / f"diag_{name}.png")
        bpy.ops.render.render(write_still=True)
        print("rendered", name)


if __name__ == "__main__":
    main()
