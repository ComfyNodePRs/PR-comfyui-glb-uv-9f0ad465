import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import folder_paths  # noqa: F401  (ComfyUI)
import numpy as np
from PIL import Image

WORKER = Path(__file__).with_name("worker.py")


BPY_PIN = "bpy==5.2.5"
PYTHON_PIN = "3.13.15"


def _cache_root():
    return Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))


def _dust_python():
    """Reuse the bpy environment that comfyui_dust already built, if it is there (no download)."""
    for candidate in sorted((_cache_root() / "comfyui_dust").glob("sand3d-py*/bin/python")):
        if candidate.is_file():
            return str(candidate)
    return None


def _uv_cmd():
    if shutil.which("uv"):
        return ["uv"]
    subprocess.run([sys.executable, "-m", "pip", "install", "--user", "-q", "uv"], check=True)
    return [sys.executable, "-m", "uv"]


def _own_python():
    """Build a private environment with bpy, pinned like comfyui_dust does (uv, Python 3.13)."""
    env = _cache_root() / "comfyui-glb-uv" / "env"
    python = env / "bin" / "python"
    if python.is_file():
        return str(python)
    uv = _uv_cmd()
    env.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([*uv, "venv", "--python", PYTHON_PIN, str(env)], check=True)
    subprocess.run([*uv, "pip", "install", "--python", str(python), BPY_PIN, "numpy"], check=True)
    return str(python)


def _python():
    explicit = os.environ.get("GLB_UV_PYTHON")
    if explicit:
        return explicit
    return _dust_python() or _own_python()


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
    """Gives the path of a GLB: either the GLB received from Dust (`glb`), or an existing file (`glb_path`)."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"glb_path": ("STRING", {"default": "3d/dust_00001_.glb"})},
                "optional": {"glb": ("FILE_3D_GLB",)}}

    RETURN_TYPES = ("STRING",)
    FUNCTION = "run"
    CATEGORY = "3d/uv"

    def run(self, glb_path, glb=None):
        if glb is not None:
            out = _output_path(Path(glb_path).stem or "dust_glb")
            glb.save_to(str(out))
            return (str(out),)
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


WOOD_KEYS = ("leg", "foundation", "rail", "support", "frame", "wood", "bark", "trunk")


def _keyword_materials(names):
    return {n: ("wood" if any(k in n.lower() for k in WOOD_KEYS) else "fabric") for n in names}


def _llm_materials(names, url, model, api_key):
    import json as _json
    import urllib.request
    prompt = ("For each 3D part name below, answer with its material: wood, fabric, metal, leaf or stone. "
              "Reply with a JSON object mapping each name to its material, nothing else.\n" + "\n".join(names))
    body = _json.dumps({"model": model, "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0}).encode()
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(url, data=body, headers=headers)
    reply = _json.load(urllib.request.urlopen(req, timeout=60))["choices"][0]["message"]["content"]
    start, end = reply.find("{"), reply.rfind("}") + 1
    return _json.loads(reply[start:end])


class GLBNameParts:
    """Optional: map each part name to a material. Without GLB_UV_LLM_URL, keyword rules are used."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"glb_path": ("STRING", {"forceInput": True})},
                "optional": {"use_llm": ("BOOLEAN", {"default": False})}}

    RETURN_TYPES = ("STRING",)
    FUNCTION = "run"
    CATEGORY = "3d/uv"

    def run(self, glb_path, use_llm=False):
        import json as _json
        names = _part_names(glb_path)
        mapping = None
        if use_llm and os.environ.get("GLB_UV_LLM_URL"):
            mapping = _llm_materials(names, os.environ["GLB_UV_LLM_URL"],
                                     os.environ.get("GLB_UV_LLM_MODEL", ""), os.environ.get("GLB_UV_LLM_KEY", ""))
        if not mapping:
            mapping = _keyword_materials(names)
        return (_json.dumps(mapping, ensure_ascii=False),)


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
