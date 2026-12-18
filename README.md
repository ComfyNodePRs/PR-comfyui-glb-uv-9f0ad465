# comfyui-glb-uv

![Armchair in walnut and linen](docs/armchair-wood-linen.png)

Unwrap UVs per part on a GLB, then paint it with PBR maps (basecolor, normal, roughness). Built for meshes that come out of procedural generators, which have no UVs and often no clean seams.

| Floral print on every part | Walnut frame and linen upholstery |
|---|---|
| ![Floral armchair](docs/armchair-floral.png) | ![Walnut and linen](docs/armchair-wood-linen.png) |

## Nodes
- **GLB Unwrap Parts**: unwraps each mesh part with a method chosen from its shape.
  - Elongated part (legs, arms, spout, handle): cylinder projection along its long axis.
  - Other part (panels, bodies): cube projection.
  - Body of revolution: profile unroll (angle x radius, arc length along the profile), texture repeated twice, seam on the far side, top band in a planar zone.
  - Flat dome (lid): planar projection from above.
  - Small part (leaves, flowers): sphere projection.
  - Each part is classified before any edit, so the order of parts does not change the result.
- **GLB Apply PBR Maps**: assigns basecolor, normal and roughness maps (for example from Comfy Tatami) to a GLB that already has UV coordinates. An optional second set (`*_b`) and a mapping (part name → `"b"`) let some parts use another material, for example wood for the frame and linen for the upholstery.

Blender (bpy) runs the geometry work in a separate interpreter: set `GLB_UV_PYTHON` to a Python that has `bpy`.

## Install

Clone this repo into `ComfyUI/custom_nodes/`, then set `GLB_UV_PYTHON` to a Python that has `bpy` installed (Python 3.11+, `pip install bpy`).

## Method

Unwrapping is per part, not one global cut, so each part keeps its texel density. Seams are placed where the surface is hidden (back of a body, underside of a panel).

## GLB Name Parts (optional LLM)

Maps each mesh part name to a material (wood, fabric, metal, leaf, stone).

- Without configuration, keyword rules are used (for example `leg`, `rail`, `frame` become wood).
- With an OpenAI-compatible endpoint: set `GLB_UV_LLM_URL` (for example `http://127.0.0.1:8000/v1/chat/completions`), `GLB_UV_LLM_MODEL`, and optionally `GLB_UV_LLM_KEY`, then enable `use_llm` on the node.
- The result is a JSON object (part name → material). It is not yet used by GLB Apply PBR Maps, which applies one material to every part.
