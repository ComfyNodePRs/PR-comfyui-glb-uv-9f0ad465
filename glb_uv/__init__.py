import os
import subprocess
import tempfile
from pathlib import Path

import folder_paths  # noqa: F401  (ComfyUI)
import numpy as np
from PIL import Image

WORKER = Path(__file__).with_name("worker.py")


def _python():
    python = os.environ.get("GLB_UV_PYTHON")
    if not python:
        raise RuntimeError("Set GLB_UV_PYTHON to a Python interpreter that has bpy installed.")
    return python


def _run(args):
    subprocess.run([_python(), "-I", str(WORKER), *args], check=True)


def _output_path(name):
    out = Path(folder_paths.get_output_directory()) / "3d" / f"{name}.glb"
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


def _image_to_png(image, directory, name):
    array = (np.clip(image[0].cpu().numpy(), 0.0, 1.0) * 255).astype(np.uint8)
    path = Path(directory) / f"{name}.png"
    Image.fromarray(array).save(path)
    return str(path)


class GLBLoad:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"glb_path": ("STRING", {"default": "3d/dust_00001_.glb"})}}

    RETURN_TYPES = ("STRING",)
    FUNCTION = "run"
    CATEGORY = "3d/uv"

    def run(self, glb_path):
        path = Path(folder_paths.get_output_directory()) / glb_path
        if not path.is_file():
            path = Path(glb_path)
        if not path.is_file():
            raise FileNotFoundError(f"GLB not found: {glb_path}")
        return (str(path),)


class GLBUnwrapParts:
    OUTPUT_NODE = True
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"glb_path": ("STRING", {"forceInput": True}),
                             "output_name": ("STRING", {"default": "unwrapped"})}}

    RETURN_TYPES = ("STRING",)
    FUNCTION = "run"
    CATEGORY = "3d/uv"

    def run(self, glb_path, output_name):
        out = _output_path(output_name)
        _run(["unwrap", glb_path, str(out)])
        return (str(out),)


class GLBApplyPBRMaps:
    OUTPUT_NODE = True

    @classmethod
    def INPUT_TYPES(cls):
        maps = {"basecolor": ("IMAGE",), "normal": ("IMAGE",), "roughness": ("IMAGE",)}
        return {"required": {"glb_path": ("STRING", {"forceInput": True}),
                             "basecolor": ("IMAGE",), "normal": ("IMAGE",), "roughness": ("IMAGE",),
                             "output_name": ("STRING", {"default": "textured"})},
                "optional": {"mapping": ("STRING", {"forceInput": True}),
                             "basecolor_b": ("IMAGE",), "normal_b": ("IMAGE",), "roughness_b": ("IMAGE",)}}

    RETURN_TYPES = ("STRING",)
    FUNCTION = "run"
    CATEGORY = "3d/uv"

    def run(self, glb_path, basecolor, normal, roughness, output_name, mapping=None,
            basecolor_b=None, normal_b=None, roughness_b=None):
        out = _output_path(output_name)
        with tempfile.TemporaryDirectory() as tmp:
            set_a = _write_set(tmp, "a", basecolor, normal, roughness)
            set_b = _write_set(tmp, "b", basecolor_b, normal_b, roughness_b) if basecolor_b is not None else ""
            _run(["apply", glb_path, str(out), mapping or "{}", set_a, set_b])
        return (str(out),)


def _write_set(directory, tag, basecolor, normal, roughness):
    prefix = str(Path(directory) / f"{tag}_")
    for name, image in (("basecolor", basecolor), ("normal", normal), ("roughness", roughness)):
        _image_to_png(image, directory, f"{tag}_{name}")
    return prefix


def _part_names(glb_path):
    import struct
    import json as _json
    data = Path(glb_path).read_bytes()
    length = struct.unpack("<I", data[12:16])[0]
    gltf = _json.loads(data[20:20 + length])
    return [n.get("name", f"part{i}") for i, n in enumerate(gltf.get("nodes", [])) if "mesh" in n]


NODE_CLASS_MAPPINGS = {"GLBNameParts": GLBNameParts, "GLBLoad": GLBLoad, "GLBUnwrapParts": GLBUnwrapParts, "GLBApplyPBRMaps": GLBApplyPBRMaps}
NODE_DISPLAY_NAME_MAPPINGS = {"GLBNameParts": "GLB Name Parts (LLM optionnel)", "GLBLoad": "GLB Load", "GLBUnwrapParts": "GLB Unwrap Parts",
                              "GLBApplyPBRMaps": "GLB Apply PBR Maps"}
