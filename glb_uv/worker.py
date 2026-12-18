"""Run in an interpreter that has bpy:
  python -I worker.py unwrap SRC DST
  python -I worker.py apply SRC DST MAPPING_JSON SET_A_PREFIX [SET_B_PREFIX]
Each part is unwrapped by its own shape:
  - body of revolution: profile unroll (angle x radius, arc length along the profile)
  - flat dome (lid): planar projection from above
  - elongated part: cylinder projection along its long axis
  - small part (leaves, flowers): sphere projection
  - anything else: cube projection
"""
import json
import math
import sys

import bpy
import numpy as np
from mathutils import Matrix


def import_glb(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=path)
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    for ob in meshes:
        if ob.data.users > 1:
            ob.data = ob.data.copy()
        world = ob.matrix_world.copy()
        ob.parent = None
        ob.data.transform(world)
        ob.matrix_world = Matrix.Identity(4)
        ob.scale = (1.0, 1.0, 1.0)
        ob.rotation_euler = (0.0, 0.0, 0.0)
        ob.location = (0.0, 0.0, 0.0)
    return meshes


def classify(ob, scene_size):
    dims = sorted(ob.dimensions, reverse=True)
    co = np.array([v.co[:] for v in ob.data.vertices])
    if max(dims) < 0.05 * scene_size:
        return "sphere"
    cx, cy = (co[:, 0].min() + co[:, 0].max()) / 2, (co[:, 1].min() + co[:, 1].max()) / 2
    r = np.hypot(co[:, 0] - cx, co[:, 1] - cy)
    if r.mean() > 0 and r.std() / r.mean() < 0.15 and np.ptp(co[:, 2]) > 0:
        return "planar" if np.ptp(co[:, 2]) <= 0.5 * r.mean() else "revolve"
    if dims[2] > 0 and dims[0] / dims[2] > 2.0 and dims[1] / dims[2] < 2.5:
        return "cylinder"
    return "cube"


REPEAT = 2.0          # texture repeats around a body of revolution
SHOULDER = 0.22       # top fraction of the body that gets a planar zone
THETA0 = math.pi      # seam placed on the far side


def revolve_uv(ob):
    me = ob.data
    co = np.array([v.co[:] for v in me.vertices])
    cx, cy = (co[:, 0].min() + co[:, 0].max()) / 2, (co[:, 1].min() + co[:, 1].max()) / 2
    x, y, z = co[:, 0] - cx, co[:, 1] - cy, co[:, 2]
    r = np.hypot(x, y)
    th = np.mod(np.arctan2(y, x) - THETA0, 2 * np.pi)
    edges = np.linspace(z.min(), z.max(), 240)
    idx = np.clip(np.digitize(z, edges) - 1, 0, len(edges) - 2)
    zc, rc = [], []
    for b in range(len(edges) - 1):
        m = idx == b
        if m.any():
            zc.append(z[m].mean()); rc.append(r[m].mean())
    zc, rc = np.array(zc), np.array(rc)
    s_prof = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(rc), np.diff(zc)))])
    s_v = np.interp(z, zc, s_prof)
    k = max(2 * np.pi * r.max(), s_prof[-1])
    uv = me.uv_layers.new(name="UVMap")
    zcut = z.max() - SHOULDER * np.ptp(z)
    xy = np.stack([x, y], axis=1)
    lo = xy.min(0)
    kp = float((xy.max(0) - lo).max())
    for poly in me.polygons:
        vids = list(poly.vertices)
        if z[vids].mean() >= zcut:
            for li, vid in zip(poly.loop_indices, vids):
                p2 = (xy[vid] - lo) / kp * (1 - 0.62)
                uv.data[li].uv = (0.62 + p2[0], p2[1])
            continue
        ths = th[vids].copy()
        if ths.max() - ths.min() > np.pi:
            ths[ths < np.pi] += 2 * np.pi
        for li, vid, tv in zip(poly.loop_indices, vids, ths):
            uv.data[li].uv = (REPEAT * 0.6 * tv * r[vid] / k, REPEAT * s_v[vid] / k)
    me.uv_layers.active = uv


def planar_uv(ob):
    me = ob.data
    xy = np.array([v.co[:2] for v in me.vertices])
    lo = xy.min(0)
    k = float((xy.max(0) - lo).max())
    uv = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        for li in poly.loop_indices:
            uv.data[li].uv = tuple((xy[me.loops[li].vertex_index] - lo) / k)
    me.uv_layers.active = uv


def unwrap(src, dst):
    meshes = import_glb(src)
    size = max(max(o.dimensions) for o in meshes)
    kinds = {ob.name: classify(ob, size) for ob in meshes}
    for ob in meshes:
        kind = kinds[ob.name]
        if kind == "revolve":
            revolve_uv(ob)
        elif kind == "planar":
            planar_uv(ob)
        else:
            bpy.ops.object.select_all(action="DESELECT")
            bpy.context.view_layer.objects.active = ob
            ob.select_set(True)
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
            if kind == "cylinder":
                bpy.ops.uv.cylinder_project(direction="ALIGN_TO_OBJECT", align="POLAR_ZX", scale_to_bounds=True, correct_aspect=True)
            elif kind == "sphere":
                bpy.ops.uv.sphere_project(direction="ALIGN_TO_OBJECT", align="POLAR_ZX", scale_to_bounds=True, correct_aspect=True)
            else:
                bpy.ops.uv.cube_project(cube_size=1.0, correct_aspect=True, scale_to_bounds=True)
            bpy.ops.object.mode_set(mode="OBJECT")
        print("PART", ob.name, kind)
    bpy.ops.export_scene.gltf(filepath=dst, export_format="GLB", use_selection=False)


def make_material(name, prefix_path):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "UVMap"

    def tex(path, colorspace):
        node = nt.nodes.new("ShaderNodeTexImage")
        image = bpy.data.images.load(path)
        image.colorspace_settings.name = colorspace
        node.image = image
        nt.links.new(uv.outputs["UV"], node.inputs["Vector"])
        return node

    nt.links.new(tex(prefix_path + "basecolor.png", "sRGB").outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex(prefix_path + "roughness.png", "Non-Color").outputs["Color"], bsdf.inputs["Roughness"])
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(tex(prefix_path + "normal.png", "Non-Color").outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Metallic"].default_value = 0.0
    return mat


def apply(src, dst, mapping_json, set_a, set_b):
    meshes = import_glb(src)
    mapping = json.loads(mapping_json) if mapping_json else {}
    mat_a = make_material("material_a", set_a)
    mat_b = make_material("material_b", set_b) if set_b else None
    for ob in meshes:
        ob.data.materials.clear()
        use_b = mat_b is not None and mapping.get(ob.name) == "b"
        ob.data.materials.append(mat_b if use_b else mat_a)
    bpy.ops.export_scene.gltf(filepath=dst, export_format="GLB", use_selection=False)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    cmd = args[0]
    if cmd == "unwrap":
        unwrap(args[1], args[2])
    elif cmd == "apply":
        apply(args[1], args[2], args[3], args[4], args[5] if len(args) > 5 else "")
    else:
        raise SystemExit(f"unknown command: {cmd}")
    print("OK", cmd)
