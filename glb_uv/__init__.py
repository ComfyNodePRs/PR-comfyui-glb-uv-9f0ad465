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
        return {"required": {"glb_path": ("STRING", {"forceInput": True}),
                             "basecolor": ("IMAGE",),
                             "normal": ("IMAGE",),
                             "roughness": ("IMAGE",),
                             "output_name": ("STRING", {"default": "textured"})}}

    RETURN_TYPES = ("STRING",)
    FUNCTION = "run"
    CATEGORY = "3d/uv"

    def run(self, glb_path, basecolor, normal, roughness, output_name):
        out = _output_path(output_name)
        with tempfile.TemporaryDirectory() as tmp:
            base = _image_to_png(basecolor, tmp, "basecolor")
            nrm = _image_to_png(normal, tmp, "normal")
            rough = _image_to_png(roughness, tmp, "roughness")
            _run(["apply", glb_path, str(out), base, nrm, rough])
        return (str(out),)


NODE_CLASS_MAPPINGS = {"GLBLoad": GLBLoad, "GLBUnwrapParts": GLBUnwrapParts, "GLBApplyPBRMaps": GLBApplyPBRMaps}
NODE_DISPLAY_NAME_MAPPINGS = {"GLBLoad": "GLB Load", "GLBUnwrapParts": "GLB Unwrap Parts",
                              "GLBApplyPBRMaps": "GLB Apply PBR Maps"}
