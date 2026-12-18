import os
import subprocess
import tempfile
from pathlib import Path

import folder_paths  # noqa: F401  (ComfyUI)

WORKER = Path(__file__).with_name("worker.py")


def _run(args):
    python = os.environ.get("GLB_UV_PYTHON")
    if not python:
        raise RuntimeError("Set GLB_UV_PYTHON to a Python interpreter that has bpy installed.")
    subprocess.run([python, "-I", str(WORKER), *args], check=True)


class GLBUnwrapParts:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"glb_path": ("STRING", {"default": ""}),
                             "output_name": ("STRING", {"default": "unwrapped"})}}

    RETURN_TYPES = ("STRING",)
    FUNCTION = "run"
    CATEGORY = "3d/uv"

    def run(self, glb_path, output_name):
        out = Path(folder_paths.get_output_directory()) / "3d" / f"{output_name}.glb"
        out.parent.mkdir(parents=True, exist_ok=True)
        _run(["unwrap", glb_path, str(out)])
        return (str(out),)


class GLBApplyPBRMaps:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"glb_path": ("STRING", {"default": ""}),
                             "basecolor_path": ("STRING", {"default": ""}),
                             "normal_path": ("STRING", {"default": ""}),
                             "roughness_path": ("STRING", {"default": ""}),
                             "output_name": ("STRING", {"default": "textured"})}}

    RETURN_TYPES = ("STRING",)
    FUNCTION = "run"
    CATEGORY = "3d/uv"

    def run(self, glb_path, basecolor_path, normal_path, roughness_path, output_name):
        out = Path(folder_paths.get_output_directory()) / "3d" / f"{output_name}.glb"
        out.parent.mkdir(parents=True, exist_ok=True)
        _run(["apply", glb_path, str(out), basecolor_path, normal_path, roughness_path])
        return (str(out),)


NODE_CLASS_MAPPINGS = {"GLBUnwrapParts": GLBUnwrapParts, "GLBApplyPBRMaps": GLBApplyPBRMaps}
NODE_DISPLAY_NAME_MAPPINGS = {"GLBUnwrapParts": "GLB Unwrap Parts", "GLBApplyPBRMaps": "GLB Apply PBR Maps"}
