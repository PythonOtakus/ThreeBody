"""Blender headless data-transfer step: real Bo body leg-tube skin weights -> existing robe shell.

Run:  E:\\Blender\\blender.exe -b --factory-startup --python blender_transfer.py -- body_in.npz robe_in.npz raw_out.npz

Uses Blender's native DataTransfer modifier (vertex groups, POLYINTERP_NEAREST) on the real Bo body
LOD1 leg skin as source and the existing Robe_Body grid as target. No geometry is created, moved or
re-exported: only weights are sampled and written to raw_out.npz for deterministic post-processing
(waist falloff, grid smoothing, accessory binding, top-4/255 quantization) by build_garment_fit.py.
"""
import sys
import time
import pathlib
import numpy as np
import bpy
import bmesh


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    body_in = pathlib.Path(argv[0])
    robe_in = pathlib.Path(argv[1])
    raw_out = pathlib.Path(argv[2])
    b = np.load(body_in, allow_pickle=False)
    t = np.load(robe_in, allow_pickle=False)
    bv = np.asarray(b["verts"], np.float64) * 0.01  # cm -> m (uniform scale; weights unaffected)
    bt = np.asarray(b["tris"], np.int32)
    bnames = [str(x) for x in b["bone_names"]]
    bw = np.asarray(b["weights"], np.float64)
    tv = np.asarray(t["verts"], np.float64) * 0.01
    tt = np.asarray(t["tris"], np.int32)
    slots = [str(x) for x in t["slot_names"]]
    n_src = len(bv); n_dst = len(tv)
    assert bw.shape == (n_src, len(bnames))
    assert bt.max() < n_src and tt.max() < n_dst

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    def make_mesh_obj(name, verts, tris):
        me = bpy.data.meshes.new(name)
        me.from_pydata(verts.tolist(), [], tris.tolist())
        me.update()
        ob = bpy.data.objects.new(name, me)
        scene.collection.objects.link(ob)
        return ob

    src = make_mesh_obj("BoBody_LOD1_LegSkin", bv, bt)
    dst = make_mesh_obj("BoWardrobe_RobeShell", tv, tt)

    # Source vertex groups: real Bo body LOD1 weights on the allowed thigh/calf/pelvis bones.
    for k, nm in enumerate(bnames):
        vg = src.vertex_groups.new(name=nm)
        col = bw[:, k]
        nz = np.nonzero(col > 1e-6)[0]
        for i in nz:
            vg.add([int(i)], float(col[i]), "REPLACE")

    # Target vertex groups: pre-create only the source group names (transferred weights land here).
    for nm in bnames:
        dst.vertex_groups.new(name=nm)

    # Native DataTransfer modifier: nearest face, interpolated weights, matched by group name.
    mod = dst.modifiers.new("BodyWeightTransfer", "DATA_TRANSFER")
    mod.object = src
    mod.use_vert_data = True
    mod.data_types_verts = {"VGROUP_WEIGHTS"}
    mod.vert_mapping = "POLYINTERP_NEAREST"
    mod.layers_vgroup_select_src = "ALL"
    mod.layers_vgroup_select_dst = "NAME"
    mod.mix_mode = "REPLACE"
    mod.mix_factor = 1.0

    t0 = time.time()
    bpy.context.view_layer.objects.active = dst
    dst.select_set(True)
    src.select_set(False)
    # Evaluate through the depsgraph first (works whether or not operator apply is available).
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    ev = dst.evaluated_get(dg)
    me_ev = ev.to_mesh()
    # vertex group index -> name on evaluated mesh
    gname = {g.index: g.name for g in ev.vertex_groups}
    name_to_k = {nm: k for k, nm in enumerate(bnames)}
    raw = np.zeros((n_dst, len(bnames)), np.float64)
    for v in me_ev.vertices:
        for ge in v.groups:
            nm = gname.get(ge.group, "")
            if nm in name_to_k and ge.weight > 1e-7:
                raw[v.index, name_to_k[nm]] += float(ge.weight)
    ev.to_mesh_clear()
    # normalise rows with weights; count unassigned (should be 0: every target vertex gets nearest face weights)
    rs = raw.sum(axis=1)
    unassigned = int((rs < 1e-8).sum())
    raw = raw / np.maximum(rs[:, None], 1e-12)
    np.savez(raw_out, raw=raw[:, :].astype(np.float32), bone_names=np.array(bnames),
             raw_sum_before_norm=rs.astype(np.float32), unassigned=unassigned, dst_verts=n_dst,
             src_verts=n_src, src_tris=len(bt), dst_tris=len(tt),
             vert_mapping=mod.vert_mapping, elapsed_s=round(time.time() - t0, 3))
    print("BLENDER_TRANSFER_DONE", "src", n_src, len(bt), "dst", n_dst, len(tt),
          "unassigned", unassigned, "sum_min_max", float(rs.min()), float(rs.max()),
          "sec", round(time.time() - t0, 2))


if __name__ == "__main__":
    main()
