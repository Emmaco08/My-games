#!/usr/bin/env python3
"""Verify headless Blender + MPFB2 + Lagos OSM geometry + gltfpack + toktx mobile 3D pipeline."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_GEOJSON = REPO_ROOT / "data" / "lagos" / "lekki_ikoyi_sample.geojson"
BUILD_DIR = REPO_ROOT / "build"
TEX_DIR = BUILD_DIR / "textures"
GAME_MODELS_DIR = REPO_ROOT / "game" / "assets" / "models"


def run_blender_stage() -> None:
    import bmesh
    import bpy
    from mathutils import Vector

    def clear_scene() -> None:
        bpy.ops.object.select_all(action="SELECT")
        bpy.ops.object.delete(use_global=False)
        for block_coll in (bpy.data.meshes, bpy.data.materials, bpy.data.armatures):
            for item in list(block_coll):
                if item.users == 0:
                    block_coll.remove(item)

    def make_pbr_material(name: str, rgba: tuple[float, float, float, float], roughness: float = 0.65, metallic: float = 0.0):
        mat = bpy.data.materials.new(name=name)
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Base Color"].default_value = rgba
            bsdf.inputs["Roughness"].default_value = roughness
            bsdf.inputs["Metallic"].default_value = metallic
        return mat

    # 1. Generate MPFB2 rigged hero human -> build/raw_hero.glb
    clear_scene()
    from bl_ext.user_default.mpfb.services.humanservice import HumanService

    human = HumanService.create_human(
        mask_helpers=False,
        detailed_helpers=False,
        extra_vertex_groups=False,
        feet_on_ground=True,
        scale=0.1,
    )
    print(f"[blender] Created MPFB2 human: {human.name}, dims={tuple(round(x, 2) for x in human.dimensions)}")

    armature = HumanService.add_builtin_rig(human, "game_engine", import_weights=True)
    print(f"[blender] Attached game_engine rig: {armature.name}, bones={len(armature.data.bones)}")

    skin_mat = make_pbr_material("HeroSkin", (0.19, 0.10, 0.06, 1.0), roughness=0.52, metallic=0.0)
    human.data.materials.clear()
    human.data.materials.append(skin_mat)

    raw_hero_path = BUILD_DIR / "raw_hero.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(raw_hero_path),
        export_format="GLB",
        export_yup=True,
        export_materials="EXPORT",
        export_skins=True,
    )
    print(f"[blender] Exported {raw_hero_path} ({raw_hero_path.stat().st_size} bytes)")

    # 2. Build Lagos real-world street & building block -> build/raw_lagos_block.glb
    clear_scene()
    geojson = json.loads(DATA_GEOJSON.read_text())
    center_lat = 6.4458
    center_lon = 3.4652
    m_per_deg_lat = 110_574.0
    m_per_deg_lon = 111_320.0 * math.cos(math.radians(center_lat))

    def to_local_xy(lon: float, lat: float) -> tuple[float, float]:
        return ((lon - center_lon) * m_per_deg_lon, (lat - center_lat) * m_per_deg_lat)

    asphalt_mat = make_pbr_material("LagosAsphalt", (0.07, 0.075, 0.08, 1.0), roughness=0.82)
    road_mat = make_pbr_material("LagosRoad", (0.12, 0.125, 0.135, 1.0), roughness=0.72)
    concrete_mat = make_pbr_material("LagosConcrete", (0.68, 0.64, 0.56, 1.0), roughness=0.78)
    terracotta_mat = make_pbr_material("LagosTerracotta", (0.58, 0.28, 0.17, 1.0), roughness=0.70)
    glass_mat = make_pbr_material("LagosGlassTower", (0.18, 0.34, 0.44, 1.0), roughness=0.18, metallic=0.35)
    bldg_mats = [concrete_mat, terracotta_mat, glass_mat]

    # Ground plane
    bpy.ops.mesh.primitive_plane_add(size=450.0, location=(0.0, 0.0, 0.0))
    ground = bpy.context.active_object
    ground.name = "LagosGround"
    ground.data.materials.append(asphalt_mat)

    # Roads mesh
    road_bm = bmesh.new()
    road_count = 0
    for feat in geojson.get("features", []):
        props = feat.get("properties") or {}
        if props.get("feature_kind") != "road":
            continue
        geom = feat.get("geometry") or {}
        gtype = geom.get("type")
        lines = [geom.get("coordinates", [])] if gtype == "LineString" else geom.get("coordinates", []) if gtype == "MultiLineString" else []
        for coords in lines:
            if len(coords) < 2:
                continue
            pts = [to_local_xy(c[0], c[1]) for c in coords]
            half_w = 4.2 if props.get("highway") in ("primary", "secondary", "tertiary") else 3.0
            for i in range(len(pts) - 1):
                x0, y0 = pts[i]
                x1, y1 = pts[i + 1]
                dx, dy = x1 - x0, y1 - y0
                seg_len = math.hypot(dx, dy)
                if seg_len < 0.5:
                    continue
                nx, ny = (-dy / seg_len) * half_w, (dx / seg_len) * half_w
                v0 = road_bm.verts.new((x0 - nx, y0 - ny, 0.06))
                v1 = road_bm.verts.new((x0 + nx, y0 + ny, 0.06))
                v2 = road_bm.verts.new((x1 + nx, y1 + ny, 0.06))
                v3 = road_bm.verts.new((x1 - nx, y1 - ny, 0.06))
                try:
                    road_bm.faces.new((v0, v1, v2, v3))
                except ValueError:
                    pass
            road_count += 1
            if road_count >= 50:
                break
        if road_count >= 50:
            break

    road_mesh = bpy.data.meshes.new("LagosRoadsMesh")
    road_bm.to_mesh(road_mesh)
    road_bm.free()
    road_obj = bpy.data.objects.new("LagosRoads", road_mesh)
    bpy.context.collection.objects.link(road_obj)
    road_obj.data.materials.append(road_mat)

    # Buildings mesh (up to 65 buildings nearest center)
    buildings = []
    for feat in geojson.get("features", []):
        props = feat.get("properties") or {}
        if props.get("feature_kind") != "building":
            continue
        geom = feat.get("geometry") or {}
        gtype = geom.get("type")
        if gtype == "Polygon":
            ring = geom["coordinates"][0]
        elif gtype == "MultiPolygon":
            ring = geom["coordinates"][0][0]
        else:
            continue
        if len(ring) < 4:
            continue
        pts = [to_local_xy(c[0], c[1]) for c in ring[:-1]]
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        dist = math.hypot(cx, cy)

        height = 8.0 + (len(pts) % 4) * 3.0
        raw_levels = props.get("building:levels")
        raw_height = props.get("height")
        if raw_height:
            try:
                height = max(4.0, float(str(raw_height).split()[0]))
            except ValueError:
                pass
        elif raw_levels:
            try:
                height = max(4.0, float(raw_levels) * 3.2)
            except ValueError:
                pass
        buildings.append((dist, pts, height))

    buildings.sort(key=lambda item: item[0])
    buildings = buildings[:65]

    for idx, (_, pts, height) in enumerate(buildings):
        bm = bmesh.new()
        bottom_verts = [bm.verts.new((x, y, 0.0)) for x, y in pts]
        try:
            base_face = bm.faces.new(bottom_verts)
        except ValueError:
            bm.free()
            continue
        bmesh.ops.recalc_face_normals(bm, faces=[base_face])
        if base_face.normal.z < 0:
            base_face.normal_flip()
        extruded = bmesh.ops.extrude_face_region(bm, geom=[base_face])
        top_verts = [ele for ele in extruded["geom"] if isinstance(ele, bmesh.types.BMVert)]
        bmesh.ops.translate(bm, verts=top_verts, vec=Vector((0.0, 0.0, height)))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

        mesh = bpy.data.meshes.new(f"BuildingMesh_{idx}")
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(f"LagosBuilding_{idx}", mesh)
        bpy.context.collection.objects.link(obj)
        obj.data.materials.append(bldg_mats[idx % len(bldg_mats)])

    print(f"[blender] Built Lagos block: {road_count} roads, {len(buildings)} buildings")

    raw_city_path = BUILD_DIR / "raw_lagos_block.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(raw_city_path),
        export_format="GLB",
        export_yup=True,
        export_materials="EXPORT",
    )
    print(f"[blender] Exported {raw_city_path} ({raw_city_path.stat().st_size} bytes)")


def run_host_pipeline() -> None:
    from PIL import Image, ImageDraw
    import numpy as np

    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    TEX_DIR.mkdir(parents=True, exist_ok=True)
    GAME_MODELS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Run Blender headless generator
    subprocess.run(
        ["blender", "-b", "--python", str(Path(__file__).resolve()), "--", "--blender-mode"],
        check=True,
    )

    # 2. Optimize GLBs with gltfpack (-noq avoids quantization extension issues)
    hero_in = BUILD_DIR / "raw_hero.glb"
    hero_out = GAME_MODELS_DIR / "hero_mobile.glb"
    city_in = BUILD_DIR / "raw_lagos_block.glb"
    city_out = GAME_MODELS_DIR / "lagos_sample_block.glb"

    subprocess.run(["gltfpack", "-i", str(hero_in), "-o", str(hero_out), "-noq"], check=True)
    subprocess.run(["gltfpack", "-i", str(city_in), "-o", str(city_out), "-noq"], check=True)
    print(f"[gltfpack] hero_mobile.glb: {hero_in.stat().st_size} -> {hero_out.stat().st_size} bytes")
    print(f"[gltfpack] lagos_sample_block.glb: {city_in.stat().st_size} -> {city_out.stat().st_size} bytes")

    # 3. Generate procedural 512x512 asphalt PBR albedo and ASTC-compress via toktx
    png_path = TEX_DIR / "asphalt_albedo.png"
    ktx_path = TEX_DIR / "asphalt_albedo.ktx2"

    rng = np.random.default_rng(42)
    noise = rng.integers(32, 58, size=(512, 512), dtype=np.uint8)
    rgb = np.stack([noise, noise + 2, noise + 5], axis=-1)
    img = Image.fromarray(rgb, mode="RGB")
    draw = ImageDraw.Draw(img)
    for y in range(20, 512, 96):
        draw.rectangle([244, y, 268, y + 48], fill=(225, 190, 45))
    img.save(png_path)

    subprocess.run(
        ["toktx", "--t2", "--encode", "astc", "--astc_blk_d", "6x6", "--genmipmap", str(ktx_path), str(png_path)],
        check=True,
    )
    subprocess.run(["ktxinfo", str(ktx_path)], check=True)
    print(f"[toktx] Verified {ktx_path} ({ktx_path.stat().st_size} bytes)")


if __name__ == "__main__":
    if "--blender-mode" in sys.argv:
        run_blender_stage()
    else:
        run_host_pipeline()
