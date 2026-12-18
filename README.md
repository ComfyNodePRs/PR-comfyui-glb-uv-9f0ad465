# comfyui-glb-uv

Nodes for ComfyUI to prepare a GLB mesh for texturing:

- **GLB Unwrap Parts**: unwraps each mesh part with a method chosen from its shape.
  - Elongated part (legs, arms, spout, handle): cylinder projection along its long axis.
  - Other part (panels, bodies): cube projection.
  - Not yet implemented: profile unroll for bodies of revolution (tested in a prototype, not ported).
- **GLB Apply PBR Maps**: assigns basecolor, normal and roughness maps (for example from Comfy Tatami) to a GLB that already has UV coordinates.

Blender (bpy) runs the geometry work in a separate interpreter: set `GLB_UV_PYTHON` to a Python that has `bpy`.

## Method

Unwrapping is per part, not one global cut, so each part keeps its texel density. Seams are placed where the surface is hidden (back of a body, underside of a panel).
