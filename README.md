# Lagos Chronicles — Open-World Mobile Game

A 100% free, open-source 3D open-world mobile game set in real-world **Lagos, Nigeria** (starting with **Victoria Island & the Lekki–Ikoyi Link Bridge**), built with **Godot 4.7.2 (Vulkan Mobile + Jolt Physics)**, **Blender 5.2.5 LTS**, **MPFB2**, and **OpenStreetMap** data.

## Project Structure

- `scripts/setup_toolchain.sh` — Idempotent installer for Godot 4.7.2 + Android export templates, Blender 5.2.5 LTS + MPFB2 + Blosm, `toktx` (KTX-Software), `gltfpack`, Mesa `lavapipe` Vulkan, `ffmpeg`, and Python GIS tools.
- `.agents/environment.json` — Cloud environment setup entrypoint.
- `tools/fetch_lagos_sample.py` — Fetches real-world Lagos OpenStreetMap roads and building footprints (`data/lagos/`).
- `tools/verify_3d_pipeline.py` — Headless Blender + MPFB2 rigged character & Lagos 3D block generator, `gltfpack` optimizer, and ASTC `.ktx2` texture compressor.
- `game/` — Godot 4.7.2 Vulkan Mobile + Jolt Physics Android project.
