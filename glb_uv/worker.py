"""Run in an interpreter that has bpy: `python -I worker.py unwrap SRC DST` or
`python -I worker.py apply SRC DST BASECOLOR NORMAL ROUGHNESS`."""
import sys

import bpy


def import_glb(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=path)
    return [o for o in bpy.context.scene.objects if o.type == "MESH"]


def is_elongated(ob):
    dims = sorted(ob.dimensions, reverse=True)
    return dims[1] > 0 and dims[0] / dims[1] > 2.5


def unwrap(src, dst):
    for ob in import_glb(src):
        bpy.ops.object.select_all(action="DESELECT")
        bpy.context.view_layer.objects.active = ob
        ob.select_set(True)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        if is_elongated(ob):
            bpy.ops.uv.cylinder_project(direction="ALIGN_TO_OBJECT", align="POLAR_ZX",
                                        scale_to_bounds=True, correct_aspect=True)
        else:
            bpy.ops.uv.cube_project(cube_size=1.0, correct_aspect=True, scale_to_bounds=True)
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.export_scene.gltf(filepath=dst, export_format="GLB", use_selection=False)


def apply(src, dst, basecolor, normal, roughness):
    meshes = import_glb(src)
    mat = bpy.data.materials.new("pbr_maps")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    uv = nt.nodes.new("ShaderNodeUVMap")

    def tex(path, colorspace):
        node = nt.nodes.new("ShaderNodeTexImage")
        image = bpy.data.images.load(path)
        image.colorspace_settings.name = colorspace
        node.image = image
        nt.links.new(uv.outputs["UV"], node.inputs["Vector"])
        return node

    nt.links.new(tex(basecolor, "sRGB").outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex(roughness, "Non-Color").outputs["Color"], bsdf.inputs["Roughness"])
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(tex(normal, "Non-Color").outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Metallic"].default_value = 0.0
    for ob in meshes:
        uv.uv_map = ob.data.uv_layers.active.name
        ob.data.materials.clear()
        ob.data.materials.append(mat)
    bpy.ops.export_scene.gltf(filepath=dst, export_format="GLB", use_selection=False)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    cmd = args[0]
    if cmd == "unwrap":
        unwrap(args[1], args[2])
    elif cmd == "apply":
        apply(args[1], args[2], args[3], args[4], args[5])
    else:
        raise SystemExit(f"unknown command: {cmd}")
    print("OK", cmd)
