# Lagos Chronicles — Open-World Mobile Game

A 100% free, open-source 3D open-world mobile game set in real-world **Lagos, Nigeria** — featuring **Third Mainland Bridge**, **Adeniji Adele / Lagos Island**, **Lagos Lagoon**, **Makoko / Oko-Baba Stilt Waterfront**, and **Ebute Metta** — built with **Godot 4.7.2 (Vulkan Mobile + Jolt Physics)**, **Blender 5.2.5 LTS**, **MPFB2**, and live **OpenStreetMap** data.

## Highlights

- **Authentic Third Mainland Bridge Viaduct:** Pre-stressed concrete box girders on twin cylindrical lagoon piers, diagonal black-and-yellow striped Jersey barriers, twin-arm median streetlights, green Nigerian Federal Highway overhead gantries, Carter Bridge links, and walkable north/south approach slip-ramps.
- **House-by-House Nigerian Architecture:** Walled sandcrete residential compounds with iron gates, columned verandas, POP window hoods & burglar bars, burgundy/green/charcoal long-span pitched roofs, elevated GeePee water tank towers, 2–3 story *Face-Me-I-Face-You* balcony tenements, commercial plazas, neighborhood mosques, and Makoko wooden stilt houses.
- **Realistic Human Hero & AAA Physics:** Proportionate Nigerian protagonist modeled in MPFB2 with 3D layered clothing (collared Ankara street shirt, belted chino trousers, sneakers), sculpted fade hair, 3D eyes, coyote time, jump buffering, landing compression springs, and lagoon surface buoyancy swimming.
- **Living Lagos Lagoon World:** West African physical sky & sunlit drifting clouds, 4-wave 3D Gerstner water with pier/shoreline foam rings & buoyant wooden canoes, interactive cattle egret bird flock AI that startles into flight near the player, Yellow Danfo buses & bridge sedans, walking pedestrians, and `₦ 500` Gala/Zobo roadside kiosks.
- **Interactive Full-Screen GPS Map & 60 FPS Mobile Performance:** Tap-to-Set GPS waypoints with 3D world beacon, pan/zoom street map, 1-Tap Fast Travel landmarks, non-blocking async chunk streaming, HLOD distance culling, and `GFX` quality presets.

## Project Structure

- `scripts/setup_toolchain.sh` — Idempotent installer for Godot 4.7.2 + Android export templates, Blender 5.2.5 LTS + MPFB2 + Blosm, `toktx`, `gltfpack`, Mesa `lavapipe` Vulkan, `ffmpeg`, and Python GIS tools.
- `tools/fetch_third_mainland.py` — Fetches real Third Mainland Bridge, Lagos Lagoon, Adeniji Adele, Makoko, and Ebute Metta OSM data (`data/lagos/`).
- `tools/generate_pbr_textures.py` — Procedural 1024×1024 / 512×512 Nigerian PBR textures and app icon (`game/assets/textures/`).
- `tools/build_lagos_world.py` — Builds `third_mainland_bridge.glb` and 57 streamed `250m` house-by-house chunk GLBs (`game/assets/chunks/`).
- `tools/build_hero_character.py` — Builds `hero_lagos.glb` with 3D clothing and biomechanic animation cycles.
- `game/` — Godot 4.7.2 Vulkan Mobile + Jolt Physics Android project.
