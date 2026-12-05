#!/usr/bin/env python3
"""Build real Third Mainland Bridge viaduct GLB + 8x13 house-by-house Nigerian neighborhood chunk GLBs."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_JSON = REPO_ROOT / "data" / "lagos" / "third_mainland_world.json"
PREP_JSON = REPO_ROOT / "build" / "tmb_chunks_prep.json"
BUILD_DIR = REPO_ROOT / "build"
CHUNKS_DIR = REPO_ROOT / "game" / "assets" / "chunks"
MODELS_DIR = REPO_ROOT / "game" / "assets" / "models"


def run_host_prep() -> dict:
    import shapely
    from shapely.geometry import LineString, MultiLineString, Point, Polygon, box
    from shapely.ops import unary_union
    from shapely.strtree import STRtree

    data = json.loads(DATA_JSON.read_text())
    land_polys = [Polygon(rings[0], rings[1:]) for rings in data["land_polygons"] if len(rings[0]) >= 3]
    land_polys = [p if p.is_valid else p.buffer(0) for p in land_polys]
    land_union = unary_union(land_polys)

    frame_boundary = box(-1005.0, -1630.0, 1005.0, 1630.0).boundary.buffer(1.5)
    shore_lines = land_union.boundary.difference(frame_boundary)

    bldg_items = []
    bldg_polys = []
    for b in data["buildings"]:
        fp = b["footprint_xy"]
        if len(fp) < 3:
            continue
        p = Polygon(fp)
        if not p.is_valid:
            p = p.buffer(0)
        if p.is_empty or p.geom_type != "Polygon":
            continue
        c = p.centroid
        bldg_polys.append(p)
        bldg_items.append((c.x, c.y, b, p))
    bldg_tree = STRtree(bldg_polys) if bldg_polys else None

    road_items = []
    road_lines = []
    road_buffers = []
    for r in data["roads"]:
        pts = r["points_xy"]
        if len(pts) >= 2:
            ls = LineString(pts)
            tier = 2 if r["highway"] in ("motorway", "trunk", "primary", "primary_link", "motorway_link", "trunk_link") else (
                1 if r["highway"] in ("secondary", "secondary_link", "tertiary", "tertiary_link") else 0
            )
            w = float(r["width"])
            road_items.append((ls, tier, w))
            road_lines.append(ls)
            road_buffers.append(ls.buffer(w * 0.5 + 0.9))
    road_line_tree = STRtree(road_lines) if road_lines else None
    road_buf_tree = STRtree(road_buffers) if road_buffers else None

    def triangulate_poly(poly: Polygon) -> list[list[list[float]]]:
        if poly.is_empty or poly.area < 0.25:
            return []
        try:
            cdt = shapely.constrained_delaunay_triangles(poly)
        except Exception:
            return []
        tris = []
        for g in getattr(cdt, "geoms", [cdt]):
            if g.geom_type != "Polygon":
                continue
            coords = list(g.exterior.coords)[:-1]
            if len(coords) != 3:
                continue
            (x0, y0), (x1, y1), (x2, y2) = coords
            cross = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
            if abs(cross) < 1e-4:
                continue
            if cross < 0:
                coords = [coords[0], coords[2], coords[1]]
            tris.append([[round(p[0], 2), round(p[1], 2)] for p in coords])
        return tris

    def extract_poly_list(geom) -> list[Polygon]:
        if geom is None or geom.is_empty:
            return []
        if geom.geom_type == "Polygon":
            return [geom]
        if geom.geom_type in ("MultiPolygon", "GeometryCollection"):
            out = []
            for g in geom.geoms:
                out.extend(extract_poly_list(g))
            return out
        return []

    def extract_lines(geom) -> list[LineString]:
        if geom is None or geom.is_empty:
            return []
        if geom.geom_type == "LineString":
            return [geom]
        if geom.geom_type in ("MultiLineString", "GeometryCollection"):
            out = []
            for g in geom.geoms:
                out.extend(extract_lines(g))
            return out
        return []

    def compute_obb_params(poly: Polygon, cx: float, cy: float) -> dict | None:
        mrr = poly.minimum_rotated_rectangle
        if mrr.is_empty or mrr.area < 4.0:
            return None
        rect_ratio = poly.area / mrr.area
        coords = list(mrr.exterior.coords)[:-1]
        if len(coords) != 4:
            return None
        e0 = (coords[1][0] - coords[0][0], coords[1][1] - coords[0][1])
        e1 = (coords[2][0] - coords[1][0], coords[2][1] - coords[1][1])
        l0 = math.hypot(e0[0], e0[1])
        l1 = math.hypot(e1[0], e1[1])
        if min(l0, l1) < 2.6 or rect_ratio < 0.72:
            return None
        if l0 >= l1:
            L, W = l0, l1
            ux, uy = e0[0] / l0, e0[1] / l0
            vx, vy = -uy, ux
        else:
            L, W = l1, l0
            ux, uy = e1[0] / l1, e1[1] / l1
            vx, vy = -uy, ux
        mc = mrr.centroid
        # Orient front axis (+v) toward nearest road edge so verandas/gates face the street
        if road_line_tree is not None:
            hits = road_line_tree.query(mc.buffer(45.0))
            best_d = 1e9
            best_pt = None
            for hit in hits:
                rl = road_lines[hit]
                d = rl.distance(mc)
                if d < best_d:
                    best_d = d
                    best_pt = rl.interpolate(rl.project(mc))
            if best_pt is not None:
                dx = best_pt.x - mc.x
                dy = best_pt.y - mc.y
                if dx * vx + dy * vy < 0.0:
                    vx, vy = -vx, -vy
                    ux, uy = -ux, -uy
        return {
            "cx": round(mc.x, 2),
            "cy": round(mc.y, 2),
            "L": round(L, 2),
            "W": round(W, 2),
            "ux": round(ux, 4),
            "uy": round(uy, 4),
            "vx": round(vx, 4),
            "vy": round(vy, 4),
        }

    chunks_prep = []
    manifest_chunks = []

    # Grid: 8 cols East-West (-1000..+1000) x 13 rows South-North (-1625..+1625)
    for r in range(13):
        for c in range(8):
            bx0 = -1000.0 + c * 250.0
            by0 = -1625.0 + r * 250.0
            cbox = box(bx0, by0, bx0 + 250.0, by0 + 250.0)
            cid = f"chunk_{r}_{c}"

            land_tris = []
            for lp in extract_poly_list(land_union.intersection(cbox)):
                land_tris.extend(triangulate_poly(lp))

            seawall_segs = []
            for sl in extract_lines(shore_lines.intersection(cbox)):
                coords = list(sl.coords)
                for i in range(len(coords) - 1):
                    p0, p1 = coords[i], coords[i + 1]
                    if math.hypot(p1[0] - p0[0], p1[1] - p0[1]) >= 0.5:
                        seawall_segs.append([[round(p0[0], 2), round(p0[1], 2)], [round(p1[0], 2), round(p1[1], 2)]])

            chunk_roads = []
            palms = []
            lamps = []
            road_clip = box(bx0 - 2.0, by0 - 2.0, bx0 + 252.0, by0 + 252.0)

            for ls, tier, width in road_items:
                if not ls.intersects(road_clip):
                    continue
                for cls in extract_lines(ls.intersection(road_clip)):
                    if cls.length < 1.5:
                        continue
                    pts = [[round(x, 2), round(y, 2)] for x, y in cls.coords]
                    chunk_roads.append({"tier": tier, "width": width, "pts": pts})

                    if tier >= 1 and cls.length >= 22.0:
                        step = 30.0 if tier == 2 else 40.0
                        dist = 10.0
                        idx_side = 0
                        while dist < cls.length - 8.0:
                            p = cls.interpolate(dist)
                            p_ahead = cls.interpolate(min(cls.length, dist + 2.0))
                            dx, dy = p_ahead.x - p.x, p_ahead.y - p.y
                            seglen = math.hypot(dx, dy)
                            if seglen > 0.1 and cbox.contains(p):
                                tx, ty = dx / seglen, dy / seglen
                                nx, ny = -ty, tx
                                side = 1.0 if (idx_side % 2 == 0) else -1.0
                                off = (width * 0.5) + 1.9
                                px, py = p.x + nx * off * side, p.y + ny * off * side
                                pt_geom = Point(px, py)
                                in_bldg = False
                                if bldg_tree is not None:
                                    for hit in bldg_tree.query(pt_geom.buffer(1.6)):
                                        if bldg_polys[hit].buffer(1.1).contains(pt_geom):
                                            in_bldg = True
                                            break
                                in_road = False
                                if road_buf_tree is not None:
                                    for hit in road_buf_tree.query(pt_geom):
                                        if road_buffers[hit].contains(pt_geom):
                                            in_road = True
                                            break
                                if not in_bldg and not in_road and land_union.contains(pt_geom):
                                    yaw = math.atan2(-nx * side, ny * side)
                                    if idx_side % 2 == 0:
                                        lamps.append([round(px, 2), 0.0, round(-py, 2), round(yaw, 3)])
                                    else:
                                        palms.append([round(px, 2), 0.0, round(-py, 2), round(yaw, 3)])
                            dist += step
                            idx_side += 1

            # Collect houses in this chunk
            raw_ch_bldgs = []
            for cx, cy, b, poly in bldg_items:
                if bx0 <= cx < bx0 + 250.0 and by0 <= cy < by0 + 250.0:
                    fp = [[round(x, 2), round(y, 2)] for x, y in list(poly.exterior.coords)[:-1]]
                    roof_tris = triangulate_poly(poly)
                    if len(fp) >= 3 and roof_tris:
                        obb = compute_obb_params(poly, cx, cy)
                        raw_ch_bldgs.append({
                            "arch": b["archetype"],
                            "h": b["height"],
                            "wall_tone": b["wall_tone"],
                            "roof_tone": b["roof_tone"],
                            "roof_style": b["roof_style"],
                            "has_wall": b["has_wall"],
                            "has_tank": b["has_tank"],
                            "area": b["area"],
                            "cx": round(cx, 2),
                            "cy": round(cy, 2),
                            "obb": obb,
                            "fp": fp,
                            "roof_tris": roof_tris,
                        })

            # Mark top 85 prominent buildings per chunk as full hero LOD detail;
            # remaining dense interior micro-huts keep clean compact pitched timber/plaster shells for 60FPS!
            raw_ch_bldgs.sort(key=lambda it: (0 if it["arch"] != "makoko_stilt" else 1, -it["area"]))
            for idx_b, b_entry in enumerate(raw_ch_bldgs):
                b_entry["full_detail"] = (idx_b < 85)

            if not land_tris and not chunk_roads and not raw_ch_bldgs:
                continue

            chunks_prep.append({
                "id": cid,
                "land_tris": land_tris,
                "seawall_segs": seawall_segs,
                "roads": chunk_roads,
                "buildings": raw_ch_bldgs,
            })
            manifest_chunks.append({
                "id": cid,
                "gx_center": round(bx0 + 125.0, 1),
                "gz_center": round(-(by0 + 125.0), 1),
                "path": f"res://assets/chunks/{cid}.glb",
                "palms": palms[:36],
                "lamps": lamps[:36],
            })

    prep_payload = {
        "bridge_centerline_xyz": data["bridge_centerline_xyz"],
        "bridge_ramps_xyz": data["bridge_ramps_xyz"],
        "other_bridges": data["other_bridges"],
        "chunks": chunks_prep,
    }
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    CHUNKS_DIR.mkdir(parents=True, exist_ok=True)
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    PREP_JSON.write_text(json.dumps(prep_payload))
    (CHUNKS_DIR / "manifest.json").write_text(json.dumps({"chunks": manifest_chunks}))
    print(f"[host] Prepared {len(chunks_prep)} chunks (manifest -> {CHUNKS_DIR / 'manifest.json'})")
    return {"chunk_ids": [c["id"] for c in chunks_prep]}


def write_chunk_import_discard_images(glb_path: Path) -> None:
    """Prevent Godot from extracting 80+ duplicate uv_keep.png files next to chunk GLBs."""
    imp_path = glb_path.with_suffix(".glb.import")
    if imp_path.exists():
        txt = imp_path.read_text()
        if "gltf/embedded_image_handling=" in txt:
            return
    content = """[remap]

importer="scene"
importer_version=1
type="PackedScene"

[params]

nodes/root_type=""
nodes/root_name=""
nodes/root_script=null
mesh_library/use_node_names_as_mesh_names=false
array_mesh/deduplicate_surfaces=true
nodes/apply_root_scale=true
nodes/root_scale=1.0
nodes/import_as_skeleton_bones=false
nodes/use_name_suffixes=true
nodes/use_node_type_suffixes=true
meshes/ensure_tangents=true
meshes/generate_lods=false
meshes/create_shadow_meshes=true
meshes/light_baking=1
skins/use_named_skins=true
animation/import=false
gltf/embedded_image_handling=0
"""
    imp_path.write_text(content)


def run_blender_stage() -> None:
    import bmesh
    import bpy
    from mathutils import Vector

    prep = json.loads(PREP_JSON.read_text())

    def clear_scene() -> None:
        bpy.ops.object.select_all(action="SELECT")
        bpy.ops.object.delete(use_global=False)
        for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.armatures, bpy.data.images):
            for item in list(coll):
                if item.users == 0:
                    coll.remove(item)

    def make_mat(name: str, rgba: tuple[float, float, float, float], rough: float = 0.72, metallic: float = 0.0):
        existing = bpy.data.materials.get(name)
        if existing:
            return existing
        mat = bpy.data.materials.new(name=name)
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Base Color"].default_value = rgba
            bsdf.inputs["Roughness"].default_value = rough
            bsdf.inputs["Metallic"].default_value = metallic
            img = bpy.data.images.get("uv_keep")
            if img is None:
                img = bpy.data.images.new("uv_keep", width=2, height=2, alpha=True)
                img.pixels = [1.0, 1.0, 1.0, 1.0] * 4
                img.pack()
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = img
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.inputs["Factor"].default_value = 1.0
            mix.inputs["B"].default_value = rgba
            nt.links.new(tex.outputs["Color"], mix.inputs["A"])
            nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
        return mat

    def create_world_mats() -> dict[str, bpy.types.Material]:
        return {
            "Mat_Land": make_mat("Mat_Land", (0.56, 0.52, 0.45, 1.0), 0.88),
            "Mat_Seawall": make_mat("Mat_Seawall", (0.42, 0.41, 0.38, 1.0), 0.90),
            "Mat_Road": make_mat("Mat_Road", (0.15, 0.155, 0.165, 1.0), 0.78),
            "Mat_Sidewalk": make_mat("Mat_Sidewalk", (0.64, 0.60, 0.54, 1.0), 0.82),
            "Mat_BridgeConcrete": make_mat("Mat_BridgeConcrete", (0.82, 0.80, 0.76, 1.0), 0.74),
            "Mat_JerseyKerb": make_mat("Mat_JerseyKerb", (0.88, 0.72, 0.14, 1.0), 0.75),
            "Mat_HighwaySign": make_mat("Mat_HighwaySign", (0.05, 0.44, 0.24, 1.0), 0.45),
            "Mat_Steel": make_mat("Mat_Steel", (0.56, 0.59, 0.63, 1.0), 0.34, 0.78),
            "Mat_LampGlow": make_mat("Mat_LampGlow", (1.0, 0.92, 0.72, 1.0), 0.25),
            "Mat_NgPlasterCream": make_mat("Mat_NgPlasterCream", (0.93, 0.88, 0.77, 1.0), 0.82),
            "Mat_NgPlasterPeach": make_mat("Mat_NgPlasterPeach", (0.91, 0.72, 0.59, 1.0), 0.82),
            "Mat_NgPlasterWhite": make_mat("Mat_NgPlasterWhite", (0.95, 0.95, 0.93, 1.0), 0.80),
            "Mat_NgTenement": make_mat("Mat_NgTenement", (0.82, 0.65, 0.40, 1.0), 0.86),
            "Mat_NgCommercial": make_mat("Mat_NgCommercial", (0.76, 0.78, 0.80, 1.0), 0.55, 0.15),
            "Mat_NgTimber": make_mat("Mat_NgTimber", (0.38, 0.28, 0.19, 1.0), 0.90),
            "Mat_WhitePOP": make_mat("Mat_WhitePOP", (0.95, 0.95, 0.93, 1.0), 0.68),
            "Mat_CompoundFence": make_mat("Mat_CompoundFence", (0.85, 0.81, 0.74, 1.0), 0.86),
            "Mat_IronGate": make_mat("Mat_IronGate", (0.12, 0.13, 0.15, 1.0), 0.38, 0.75),
            "Mat_RoofBurgundy": make_mat("Mat_RoofBurgundy", (0.52, 0.14, 0.14, 1.0), 0.54, 0.25),
            "Mat_RoofGreen": make_mat("Mat_RoofGreen", (0.11, 0.36, 0.20, 1.0), 0.54, 0.25),
            "Mat_RoofCharcoal": make_mat("Mat_RoofCharcoal", (0.20, 0.22, 0.25, 1.0), 0.56, 0.25),
            "Mat_RoofRust": make_mat("Mat_RoofRust", (0.50, 0.30, 0.20, 1.0), 0.74, 0.15),
            "Mat_TankBlack": make_mat("Mat_TankBlack", (0.08, 0.09, 0.11, 1.0), 0.38),
            "Mat_TankBlue": make_mat("Mat_TankBlue", (0.09, 0.32, 0.68, 1.0), 0.38),
        }

    def add_quad_uv(bm, uv_layer, verts, uvs, mat_idx: int) -> None:
        try:
            f = bm.faces.new(verts)
        except ValueError:
            return
        f.material_index = mat_idx
        for loop, uv in zip(f.loops, uvs):
            loop[uv_layer].uv = uv

    def add_tri_uv(bm, uv_layer, verts, uvs, mat_idx: int) -> None:
        try:
            f = bm.faces.new(verts)
        except ValueError:
            return
        f.material_index = mat_idx
        for loop, uv in zip(f.loops, uvs):
            loop[uv_layer].uv = uv

    def add_obb_box(
        bm,
        uv_layer,
        cx: float,
        cy: float,
        z0: float,
        z1: float,
        hl: float,
        hw: float,
        ux: float,
        uy: float,
        vx: float,
        vy: float,
        mat_idx: int,
        uv_scale: float = 6.0,
    ) -> None:
        c00 = (cx - ux * hl - vx * hw, cy - uy * hl - vy * hw)
        c10 = (cx + ux * hl - vx * hw, cy + uy * hl - vy * hw)
        c11 = (cx + ux * hl + vx * hw, cy + uy * hl + vy * hw)
        c01 = (cx - ux * hl + vx * hw, cy - uy * hl + vy * hw)
        b0 = bm.verts.new((c00[0], c00[1], z0))
        b1 = bm.verts.new((c10[0], c10[1], z0))
        b2 = bm.verts.new((c11[0], c11[1], z0))
        b3 = bm.verts.new((c01[0], c01[1], z0))
        t0 = bm.verts.new((c00[0], c00[1], z1))
        t1 = bm.verts.new((c10[0], c10[1], z1))
        t2 = bm.verts.new((c11[0], c11[1], z1))
        t3 = bm.verts.new((c01[0], c01[1], z1))

        L, W, H = 2.0 * hl, 2.0 * hw, z1 - z0
        su = L / uv_scale
        sv = W / uv_scale
        sh = H / uv_scale
        # Outward CCW quads (u x v = +Z so 0->1->2->3 is CCW from above!)
        add_quad_uv(bm, uv_layer, (b0, b1, t1, t0), ((0, sh), (su, sh), (su, 0), (0, 0)), mat_idx)
        add_quad_uv(bm, uv_layer, (b1, b2, t2, t1), ((0, sh), (sv, sh), (sv, 0), (0, 0)), mat_idx)
        add_quad_uv(bm, uv_layer, (b2, b3, t3, t2), ((0, sh), (su, sh), (su, 0), (0, 0)), mat_idx)
        add_quad_uv(bm, uv_layer, (b3, b0, t0, t3), ((0, sh), (sv, sh), (sv, 0), (0, 0)), mat_idx)
        add_quad_uv(bm, uv_layer, (t0, t1, t2, t3), ((0, 0), (su, 0), (su, sv), (0, sv)), mat_idx)

    def add_pitched_hip_roof(
        bm,
        uv_layer,
        cx: float,
        cy: float,
        z_eave: float,
        ridge_h: float,
        hl: float,
        hw: float,
        ux: float,
        uy: float,
        vx: float,
        vy: float,
        roof_mat_idx: int,
        fascia_mat_idx: int,
        is_gable: bool = False,
        add_fascia: bool = True,
    ) -> None:
        if add_fascia:
            add_obb_box(bm, uv_layer, cx, cy, z_eave - 0.16, z_eave + 0.04, hl, hw, ux, uy, vx, vy, fascia_mat_idx, uv_scale=4.0)
        e0 = bm.verts.new((cx - ux * hl - vx * hw, cy - uy * hl - vy * hw, z_eave))
        e1 = bm.verts.new((cx + ux * hl - vx * hw, cy + uy * hl - vy * hw, z_eave))
        e2 = bm.verts.new((cx + ux * hl + vx * hw, cy + uy * hl + vy * hw, z_eave))
        e3 = bm.verts.new((cx - ux * hl + vx * hw, cy - uy * hl + vy * hw, z_eave))

        ridge_hl = hl if is_gable else max(0.05, hl - hw * 0.78)
        rz = z_eave + ridge_h
        r0 = bm.verts.new((cx - ux * ridge_hl, cy - uy * ridge_hl, rz))
        r1 = bm.verts.new((cx + ux * ridge_hl, cy + uy * ridge_hl, rz))
        su = (2.0 * hl) / 4.0
        sv = (2.0 * hw) / 4.0
        # Back slope, Front slope, Left/Right hip/gable faces
        add_quad_uv(bm, uv_layer, (e0, e1, r1, r0), ((0, 0), (su, 0), (su * 0.85, sv * 0.5), (su * 0.15, sv * 0.5)), roof_mat_idx)
        add_quad_uv(bm, uv_layer, (e2, e3, r0, r1), ((0, 0), (su, 0), (su * 0.85, sv * 0.5), (su * 0.15, sv * 0.5)), roof_mat_idx)
        add_tri_uv(bm, uv_layer, (e1, e2, r1), ((0, 0), (sv, 0), (sv * 0.5, sv * 0.5)), fascia_mat_idx if is_gable else roof_mat_idx)
        add_tri_uv(bm, uv_layer, (e3, e0, r0), ((0, 0), (sv, 0), (sv * 0.5, sv * 0.5)), fascia_mat_idx if is_gable else roof_mat_idx)

    def add_cylinder_v(
        bm, uv_layer, cx: float, cy: float, z0: float, z1: float, radius: float, sides: int, mat_idx: int, cap_top: bool = True
    ) -> None:
        ring0 = []
        ring1 = []
        for k in range(sides):
            ang = (k / sides) * 2.0 * math.pi
            px = cx + math.cos(ang) * radius
            py = cy + math.sin(ang) * radius
            ring0.append(bm.verts.new((px, py, z0)))
            ring1.append(bm.verts.new((px, py, z1)))
        for k in range(sides):
            nk = (k + 1) % sides
            add_quad_uv(bm, uv_layer, (ring0[k], ring0[nk], ring1[nk], ring1[k]), ((k / sides, 0), ((k + 1) / sides, 0), ((k + 1) / sides, 1), (k / sides, 1)), mat_idx)
        if cap_top and sides >= 3:
            c_top = bm.verts.new((cx, cy, z1 + 0.04))
            for k in range(sides):
                nk = (k + 1) % sides
                add_tri_uv(bm, uv_layer, (ring1[k], ring1[nk], c_top), ((0, 0), (1, 0), (0.5, 0.5)), mat_idx)

    def add_prism_between(bm, uv_layer, p0: Vector, p1: Vector, half_w: float, mat_idx: int) -> None:
        d = p1 - p0
        if d.length < 0.05:
            return
        up = Vector((0.0, 0.0, 1.0))
        if abs(d.normalized().dot(up)) > 0.96:
            up = Vector((1.0, 0.0, 0.0))
        side = d.cross(up).normalized() * half_w
        ortho = d.cross(side).normalized() * half_w
        offsets = [-side - ortho, side - ortho, side + ortho, -side + ortho]
        ring0 = [bm.verts.new(p0 + o) for o in offsets]
        ring1 = [bm.verts.new(p1 + o) for o in offsets]
        seg_len = d.length
        for i in range(4):
            ni = (i + 1) % 4
            add_quad_uv(bm, uv_layer, (ring0[i], ring0[ni], ring1[ni], ring1[i]), ((0, 0), (1, 0), (1, seg_len), (0, seg_len)), mat_idx)

    # =========================================================================
    # PART A: Authentic Third Mainland Bridge Box-Girder Viaduct GLB
    # =========================================================================
    clear_scene()
    mats = create_world_mats()
    raw_pts = prep["bridge_centerline_xyz"]

    # Uniformly resample to N = 72 spans (~42m per span across 3.0 km)
    cum = [0.0]
    for i in range(1, len(raw_pts)):
        cum.append(cum[-1] + math.hypot(raw_pts[i][0] - raw_pts[i - 1][0], raw_pts[i][1] - raw_pts[i - 1][1]))
    total_len = cum[-1]
    N = 72
    frames = []
    for k in range(N + 1):
        t = k / N
        target = t * total_len
        idx = 0
        while idx < len(cum) - 2 and cum[idx + 1] < target:
            idx += 1
        span = max(1e-5, cum[idx + 1] - cum[idx])
        alpha = (target - cum[idx]) / span
        x = raw_pts[idx][0] + (raw_pts[idx + 1][0] - raw_pts[idx][0]) * alpha
        y = raw_pts[idx][1] + (raw_pts[idx + 1][1] - raw_pts[idx][1]) * alpha
        z = raw_pts[idx][2] + (raw_pts[idx + 1][2] - raw_pts[idx][2]) * alpha
        frames.append([x, y, z, target])

    frame_vecs = []
    for k, (x, y, z, dist) in enumerate(frames):
        k0 = max(0, k - 1)
        k1 = min(N, k + 1)
        tx = frames[k1][0] - frames[k0][0]
        ty = frames[k1][1] - frames[k0][1]
        tlen = max(1e-5, math.hypot(tx, ty))
        tx /= tlen
        ty /= tlen
        nx, ny = -ty, tx
        frame_vecs.append((Vector((x, y, z)), Vector((tx, ty, 0.0)), Vector((nx, ny, 0.0)), dist))

    deck_bm = bmesh.new()
    deck_uv = deck_bm.loops.layers.uv.new("UVMap")
    deck_mats = [mats["Mat_Road"], mats["Mat_BridgeConcrete"], mats["Mat_JerseyKerb"]]
    # Indices: 0=Road, 1=Concrete, 2=JerseyKerb

    def extrude_profile(bm, uv, fvecs, prof_pts: list[tuple[float, float, float, float, int, float]]):
        # prof_pts: (lat_a, dz_a, lat_b, dz_b, mat_idx, u_scale)
        for lat_a, dz_a, lat_b, dz_b, mat_idx, u_scale in prof_pts:
            prev_va = prev_vb = prev_d = None
            for pos, _, nrm, dist in fvecs:
                va = bm.verts.new(pos + nrm * lat_a + Vector((0, 0, dz_a)))
                vb = bm.verts.new(pos + nrm * lat_b + Vector((0, 0, dz_b)))
                if prev_va is not None:
                    v0 = prev_d / 16.0
                    v1 = dist / 16.0
                    add_quad_uv(bm, uv, (prev_va, va, vb, prev_vb), ((0.0, v0), (0.0, v1), (u_scale, v1), (u_scale, v0)), mat_idx)
                prev_va, prev_vb, prev_d = va, vb, dist

    # Authentic Third Mainland Bridge cross-section (dual 4-lane decks + Jersey striped median + twin box girders)
    tmb_profile = [
        # Westbound & Eastbound 4-lane asphalt decks
        (-11.2, 0.0, -1.05, 0.0, 0, 1.0),
        (1.05, 0.0, 11.2, 0.0, 0, 1.0),
        # Central Jersey barrier (black-and-yellow striped!)
        (-1.05, 0.0, -0.55, 0.36, 2, 1.0),
        (-0.55, 0.36, -0.26, 0.94, 2, 1.0),
        (-0.26, 0.94, 0.26, 0.94, 2, 0.5),
        (0.26, 0.94, 0.55, 0.36, 2, 1.0),
        (0.55, 0.36, 1.05, 0.0, 2, 1.0),
        # Left outer striped kerb + concrete crash parapet
        (-11.6, 0.32, -11.2, 0.0, 2, 1.0),
        (-11.95, 0.98, -11.6, 0.32, 1, 0.5),
        (-12.35, 0.98, -11.95, 0.98, 1, 0.4),
        (-12.35, -0.35, -12.35, 0.98, 1, 0.8),
        # Right outer striped kerb + concrete crash parapet
        (11.2, 0.0, 11.6, 0.32, 2, 1.0),
        (11.6, 0.32, 11.95, 0.98, 1, 0.5),
        (11.95, 0.98, 12.35, 0.98, 1, 0.4),
        (12.35, 0.98, 12.35, -0.35, 1, 0.8),
        # Dual Pre-Stressed Trapezoidal Box-Girder Soffit Underneath
        (-12.35, -0.35, -9.2, -1.95, 1, 1.0),
        (-9.2, -1.95, -2.2, -1.95, 1, 1.4),
        (-2.2, -1.95, 2.2, -1.60, 1, 1.0),
        (2.2, -1.60, 9.2, -1.95, 1, 1.4),
        (9.2, -1.95, 12.35, -0.35, 1, 1.0),
    ]
    extrude_profile(deck_bm, deck_uv, frame_vecs, tmb_profile)

    # Twin Cylindrical Lagoon Piers + Waterline Pile Caps + Hammerhead Crosshead Caps (~42m spacing!)
    for k in range(1, N, 1):
        pos, tang, nrm, _ = frame_vecs[k]
        # Pier cap crossbeam underneath box girders
        cap_center = pos + Vector((0, 0, -2.55))
        add_obb_box(deck_bm, deck_uv, cap_center.x, cap_center.y, cap_center.z - 0.75, cap_center.z + 0.75, 1.25, 10.6, tang.x, tang.y, nrm.x, nrm.y, 1, uv_scale=6.0)
        # Twin 1.65m concrete cylindrical columns + waterline pile caps down to lagoon bed (z = -5.0m)
        for lat in (-5.6, 5.6):
            p_col = pos + nrm * lat
            add_cylinder_v(deck_bm, deck_uv, p_col.x, p_col.y, -5.2, cap_center.z - 0.65, 0.82, 10, 1, cap_top=False)
            # Waterline pile-cap collar (-1.8m .. +0.35m) where water depth foam reacts cleanly!
            add_cylinder_v(deck_bm, deck_uv, p_col.x, p_col.y, -2.0, 0.35, 1.38, 10, 1, cap_top=True)

    # Secondary Bridges (Carter Bridge + Adeniji/Adekunle Link Overpasses) in same bridge static collider mesh
    for ob in prep.get("other_bridges", []):
        pts_xy = ob["points_xy"]
        if len(pts_xy) < 2:
            continue
        hw_ob = min(6.2, ob["width"] * 0.5)
        ob_z = 5.4 if "Carter" in ob["name"] else 5.0
        ob_vecs = []
        acc = 0.0
        for i, pxy in enumerate(pts_xy):
            if i > 0:
                acc += math.hypot(pxy[0] - pts_xy[i - 1][0], pxy[1] - pts_xy[i - 1][1])
            p0 = pts_xy[max(0, i - 1)]
            p1 = pts_xy[min(len(pts_xy) - 1, i + 1)]
            dx, dy = p1[0] - p0[0], p1[1] - p0[1]
            l = max(1e-5, math.hypot(dx, dy))
            tx, ty = dx / l, dy / l
            ob_vecs.append((Vector((pxy[0], pxy[1], ob_z)), Vector((tx, ty, 0.0)), Vector((-ty, tx, 0.0)), acc))
        ob_prof = [
            (-hw_ob, 0.0, hw_ob, 0.0, 0, 1.0),
            (-hw_ob - 0.45, 0.75, -hw_ob, 0.0, 1, 0.4),
            (hw_ob, 0.0, hw_ob + 0.45, 0.75, 1, 0.4),
            (hw_ob + 0.45, -1.1, -hw_ob - 0.45, -1.1, 1, 1.0),
        ]
        extrude_profile(deck_bm, deck_uv, ob_vecs, ob_prof)
        if len(ob_vecs) >= 2:
            mid_pos, _, _, _ = ob_vecs[len(ob_vecs) // 2]
            add_cylinder_v(deck_bm, deck_uv, mid_pos.x, mid_pos.y, -4.5, ob_z - 1.0, 0.9, 8, 1, cap_top=False)

    deck_mesh = bpy.data.meshes.new("TMBDeckMesh")
    deck_bm.to_mesh(deck_mesh)
    deck_bm.free()
    deck_obj = bpy.data.objects.new("ThirdMainlandDeck-col", deck_mesh)
    bpy.context.collection.objects.link(deck_obj)
    for m in deck_mats:
        deck_obj.data.materials.append(m)

    # Walkable/Drivable Approach Slip-Ramps (South Adeniji Adele & North Adekunle)
    ramp_bm = bmesh.new()
    ramp_uv = ramp_bm.loops.layers.uv.new("UVMap")
    for rpts in prep.get("bridge_ramps_xyz", []):
        if len(rpts) < 2:
            continue
        rvecs = []
        acc = 0.0
        for i, p in enumerate(rpts):
            if i > 0:
                acc += math.hypot(p[0] - rpts[i - 1][0], p[1] - rpts[i - 1][1])
            p0 = rpts[max(0, i - 1)]
            p1 = rpts[min(len(rpts) - 1, i + 1)]
            dx, dy = p1[0] - p0[0], p1[1] - p0[1]
            l = max(1e-5, math.hypot(dx, dy))
            tx, ty = dx / l, dy / l
            rvecs.append((Vector((p[0], p[1], p[2])), Vector((tx, ty, 0.0)), Vector((-ty, tx, 0.0)), acc))
        r_prof = [
            (-4.2, 0.0, 4.2, 0.0, 0, 1.0),
            (-4.5, 0.35, -4.2, 0.0, 2, 0.5),
            (4.2, 0.0, 4.5, 0.35, 2, 0.5),
            (-4.8, 0.82, -4.5, 0.35, 1, 0.4),
            (4.5, 0.35, 4.8, 0.82, 1, 0.4),
            (4.8, -1.2, -4.8, -1.2, 1, 1.0),
        ]
        extrude_profile(ramp_bm, ramp_uv, rvecs, r_prof)
        for pos, _, _, _ in rvecs[1:-1:2]:
            if pos.z > 2.2:
                add_cylinder_v(ramp_bm, ramp_uv, pos.x, pos.y, -2.5, pos.z - 1.1, 0.72, 8, 1, cap_top=False)

    ramp_mesh = bpy.data.meshes.new("TMBRampsMesh")
    ramp_bm.to_mesh(ramp_mesh)
    ramp_bm.free()
    ramp_obj = bpy.data.objects.new("BridgeRamps-col", ramp_mesh)
    bpy.context.collection.objects.link(ramp_obj)
    for m in deck_mats:
        ramp_obj.data.materials.append(m)

    # Bridge Surface Details (No -col: Galvanized Twin-Arm Median Streetlights + Outer Steel Rails + Green Overhead Gantries)
    det_bm = bmesh.new()
    det_uv = det_bm.loops.layers.uv.new("UVMap")
    det_mats = [mats["Mat_Steel"], mats["Mat_LampGlow"], mats["Mat_HighwaySign"]]

    # Outer steel guardrails along parapets
    for k in range(N):
        pos0, tang0, nrm0, _ = frame_vecs[k]
        pos1, tang1, nrm1, _ = frame_vecs[k + 1]
        for lat in (-12.15, 12.15):
            for dz in (1.28, 1.56):
                add_prism_between(det_bm, det_uv, pos0 + nrm0 * lat + Vector((0, 0, dz)), pos1 + nrm1 * lat + Vector((0, 0, dz)), 0.05, 0)
        if k % 2 == 0:
            for lat in (-12.15, 12.15):
                p_post = pos0 + nrm0 * lat
                add_prism_between(det_bm, det_uv, p_post + Vector((0, 0, 0.95)), p_post + Vector((0, 0, 1.62)), 0.06, 0)

    # Twin-arm Median Highway Streetlights every station (~42m)
    for k in range(1, N):
        pos, _, nrm, _ = frame_vecs[k]
        base = pos + Vector((0, 0, 0.90))
        top = pos + Vector((0, 0, 8.8))
        add_prism_between(det_bm, det_uv, base, top, 0.11, 0)
        for side in (-1.0, 1.0):
            arm_end = top + nrm * (side * 3.8) + Vector((0, 0, 0.95))
            add_prism_between(det_bm, det_uv, top - Vector((0, 0, 0.3)), arm_end, 0.06, 0)
            # Luminaire housing & glow panel
            add_prism_between(det_bm, det_uv, arm_end, arm_end + nrm * (side * 0.75) - Vector((0, 0, 0.10)), 0.16, 1)

    # 3 Overhead Green Nigerian Federal Highway Gantry Portal Signs
    for gk in (14, 38, 54):
        pos, tang, nrm, _ = frame_vecs[gk]
        for side in (-12.6, 12.6):
            p_base = pos + nrm * side
            add_prism_between(det_bm, det_uv, p_base, p_base + Vector((0, 0, 7.6)), 0.24, 0)
        beam_l = pos + nrm * (-12.6) + Vector((0, 0, 7.2))
        beam_r = pos + nrm * 12.6 + Vector((0, 0, 7.2))
        add_prism_between(det_bm, det_uv, beam_l, beam_r, 0.20, 0)
        add_prism_between(det_bm, det_uv, beam_l - Vector((0, 0, 1.2)), beam_r - Vector((0, 0, 1.2)), 0.14, 0)
        # Double-sided Green Reflective Gantry Signboard (-10.0m..+10.0m across both lanes, height 2.8m)
        s0_b = pos + nrm * (-9.6) + Vector((0, 0, 5.4)) + tang * 0.35
        s1_b = pos + nrm * 9.6 + Vector((0, 0, 5.4)) + tang * 0.35
        s1_t = s1_b + Vector((0, 0, 2.75))
        s0_t = s0_b + Vector((0, 0, 2.75))
        vs_f = [det_bm.verts.new(p) for p in (s0_b, s1_b, s1_t, s0_t)]
        add_quad_uv(det_bm, det_uv, (vs_f[0], vs_f[1], vs_f[2], vs_f[3]), ((0, 1), (1, 1), (1, 0), (0, 0)), 2)
        s0_bb = s0_b - tang * 0.70
        s1_bb = s1_b - tang * 0.70
        s1_tb = s1_t - tang * 0.70
        s0_tb = s0_t - tang * 0.70
        vs_b = [det_bm.verts.new(p) for p in (s1_bb, s0_bb, s0_tb, s1_tb)]
        add_quad_uv(det_bm, det_uv, (vs_b[0], vs_b[1], vs_b[2], vs_b[3]), ((0, 1), (1, 1), (1, 0), (0, 0)), 2)

    det_mesh = bpy.data.meshes.new("TMBDetailsMesh")
    det_bm.to_mesh(det_mesh)
    det_bm.free()
    det_obj = bpy.data.objects.new("BridgeDetails", det_mesh)
    bpy.context.collection.objects.link(det_obj)
    for m in det_mats:
        det_obj.data.materials.append(m)

    raw_bridge = BUILD_DIR / "raw_tmb_bridge.glb"
    opt_bridge = MODELS_DIR / "third_mainland_bridge.glb"
    bpy.ops.export_scene.gltf(filepath=str(raw_bridge), export_format="GLB", export_yup=True, export_materials="EXPORT")
    subprocess.run(["gltfpack", "-i", str(raw_bridge), "-o", str(opt_bridge), "-noq", "-kn"], check=True)
    raw_bridge.unlink(missing_ok=True)
    print(f"[blender] Exported Third Mainland Bridge -> {opt_bridge} ({opt_bridge.stat().st_size // 1024} KB)")

    # =========================================================================
    # PART B: 8x13 Streamed 250m Chunks (Built House-by-House with Authentic Details!)
    # =========================================================================
    wall_mat_map = {
        "cream": "Mat_NgPlasterCream",
        "peach": "Mat_NgPlasterPeach",
        "warm_white": "Mat_NgPlasterWhite",
        "sandstone": "Mat_NgPlasterCream",
        "ochre": "Mat_NgTenement",
        "commercial": "Mat_NgCommercial",
        "timber": "Mat_NgTimber",
    }
    roof_mat_map = {
        "burgundy": "Mat_RoofBurgundy",
        "forest_green": "Mat_RoofGreen",
        "charcoal": "Mat_RoofCharcoal",
        "chocolate": "Mat_RoofBurgundy",
        "rust": "Mat_RoofRust",
    }

    bldg_mat_order = [
        "Mat_NgPlasterCream",   # 0
        "Mat_NgPlasterPeach",   # 1
        "Mat_NgPlasterWhite",   # 2
        "Mat_NgTenement",       # 3
        "Mat_NgCommercial",     # 4
        "Mat_NgTimber",         # 5
        "Mat_WhitePOP",         # 6
        "Mat_CompoundFence",    # 7
        "Mat_IronGate",         # 8
        "Mat_RoofBurgundy",     # 9
        "Mat_RoofGreen",        # 10
        "Mat_RoofCharcoal",     # 11
        "Mat_RoofRust",         # 12
    ]
    bldg_mat_idx = {name: i for i, name in enumerate(bldg_mat_order)}

    det_mat_order = [
        "Mat_WhitePOP",   # 0
        "Mat_Steel",      # 1
        "Mat_TankBlack",  # 2
        "Mat_TankBlue",   # 3
        "Mat_IronGate",   # 4
        "Mat_RoofRust",   # 5
        "Mat_NgTimber",   # 6
    ]

    total_chunk_bytes = 0
    for ch in prep["chunks"]:
        clear_scene()
        mats = create_world_mats()
        chunk_mats_terrain = [mats["Mat_Land"], mats["Mat_Seawall"]]
        chunk_mats_roads = [mats["Mat_Road"]]
        chunk_mats_bldgs = [mats[n] for n in bldg_mat_order]
        chunk_mats_det = [mats[n] for n in det_mat_order]

        # 1. Terrain + Seawalls
        if ch["land_tris"] or ch["seawall_segs"]:
            t_bm = bmesh.new()
            t_uv = t_bm.loops.layers.uv.new("UVMap")
            for tri in ch["land_tris"]:
                vs = [t_bm.verts.new((p[0], p[1], 0.0)) for p in tri]
                uvs = [(p[0] / 14.0, p[1] / 14.0) for p in tri]
                add_tri_uv(t_bm, t_uv, vs, uvs, 0)
            for p0, p1 in ch["seawall_segs"]:
                seglen = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
                v0 = t_bm.verts.new((p0[0], p0[1], 0.12))
                v1 = t_bm.verts.new((p1[0], p1[1], 0.12))
                v2 = t_bm.verts.new((p1[0], p1[1], -2.8))
                v3 = t_bm.verts.new((p0[0], p0[1], -2.8))
                add_quad_uv(t_bm, t_uv, (v0, v1, v2, v3), ((0, 1), (seglen / 6.0, 1), (seglen / 6.0, 0), (0, 0)), 1)
                add_quad_uv(t_bm, t_uv, (v3, v2, v1, v0), ((0, 0), (seglen / 6.0, 0), (seglen / 6.0, 1), (0, 1)), 1)
            t_mesh = bpy.data.meshes.new(f"{ch['id']}_Terrain")
            t_bm.to_mesh(t_mesh)
            t_bm.free()
            t_obj = bpy.data.objects.new("ChunkTerrain-col", t_mesh)
            bpy.context.collection.objects.link(t_obj)
            for m in chunk_mats_terrain:
                t_obj.data.materials.append(m)

        # 2. Roads
        if ch["roads"]:
            r_bm = bmesh.new()
            r_uv = r_bm.loops.layers.uv.new("UVMap")
            for rd in ch["roads"]:
                pts = rd["pts"]
                half_w = rd["width"] * 0.5
                z_off = 0.09 if rd["tier"] == 2 else (0.07 if rd["tier"] == 1 else 0.05)
                v_acc = 0.0
                for i in range(len(pts) - 1):
                    x0, y0 = pts[i]
                    x1, y1 = pts[i + 1]
                    dx, dy = x1 - x0, y1 - y0
                    slen = math.hypot(dx, dy)
                    if slen < 0.3:
                        continue
                    nx, ny = (-dy / slen) * half_w, (dx / slen) * half_w
                    va = r_bm.verts.new((x0 - nx, y0 - ny, z_off))
                    vb = r_bm.verts.new((x0 + nx, y0 + ny, z_off))
                    vc = r_bm.verts.new((x1 + nx, y1 + ny, z_off))
                    vd = r_bm.verts.new((x1 - nx, y1 - ny, z_off))
                    v_next = v_acc + slen / 15.0
                    add_quad_uv(r_bm, r_uv, (va, vd, vc, vb), ((0.0, v_acc), (0.0, v_next), (1.0, v_next), (1.0, v_acc)), 0)
                    v_acc = v_next
            r_mesh = bpy.data.meshes.new(f"{ch['id']}_Roads")
            r_bm.to_mesh(r_mesh)
            r_bm.free()
            r_obj = bpy.data.objects.new("ChunkRoads-col", r_mesh)
            bpy.context.collection.objects.link(r_obj)
            for m in chunk_mats_roads:
                r_obj.data.materials.append(m)

        # 3. Houses built ONE-BY-ONE (Main Shell + Pitched Roof + Compounds + LOD0 GeePee Tanks/AC/Railings)
        if ch["buildings"]:
            b_bm = bmesh.new()
            b_uv = b_bm.loops.layers.uv.new("UVMap")
            d_bm = bmesh.new()
            d_uv = d_bm.loops.layers.uv.new("UVMap")
            pop_i = bldg_mat_idx["Mat_WhitePOP"]
            fence_i = bldg_mat_idx["Mat_CompoundFence"]
            gate_i = bldg_mat_idx["Mat_IronGate"]

            for bi, bldg in enumerate(ch["buildings"]):
                arch = bldg["arch"]
                h = bldg["h"]
                w_mat_name = wall_mat_map.get(bldg["wall_tone"], "Mat_NgPlasterCream")
                r_mat_name = roof_mat_map.get(bldg["roof_tone"], "Mat_RoofBurgundy")
                w_idx = bldg_mat_idx[w_mat_name]
                r_idx = bldg_mat_idx[r_mat_name]
                obb = bldg["obb"]
                full_det = bldg["full_detail"]

                if obb is not None:
                    cx, cy = obb["cx"], obb["cy"]
                    L, W = obb["L"], obb["W"]
                    hl, hw = L * 0.5, W * 0.5
                    ux, uy = obb["ux"], obb["uy"]
                    vx, vy = obb["vx"], obb["vy"]

                    if arch == "makoko_stilt":
                        deck_z = 1.15
                        if full_det:
                            add_obb_box(b_bm, b_uv, cx, cy, deck_z - 0.18, deck_z, hl + 0.25, hw + 0.55, ux, uy, vx, vy, bldg_mat_idx["Mat_NgTimber"], uv_scale=3.0)
                            stilt_pts = [
                                (cx - ux * hl * 0.8 - vx * hw * 0.85, cy - uy * hl * 0.8 - vy * hw * 0.85),
                                (cx + ux * hl * 0.8 - vx * hw * 0.85, cy + uy * hl * 0.8 - vy * hw * 0.85),
                                (cx - ux * hl * 0.8 + vx * hw * 0.85, cy - uy * hl * 0.8 + vy * hw * 0.85),
                                (cx + ux * hl * 0.8 + vx * hw * 0.85, cy + uy * hl * 0.8 + vy * hw * 0.85),
                            ]
                        else:
                            # Streamlined 2-pier timber stilt cluster + timber cabin for dense background Makoko huts
                            stilt_pts = [
                                (cx - ux * hl * 0.65, cy - uy * hl * 0.65),
                                (cx + ux * hl * 0.65, cy + uy * hl * 0.65),
                            ]
                        for sx, sy in stilt_pts:
                            add_obb_box(b_bm, b_uv, sx, sy, -2.8, deck_z - 0.05, 0.14, 0.14 if full_det else hw * 0.72, ux, uy, vx, vy, bldg_mat_idx["Mat_NgTimber"], uv_scale=2.0)
                        add_obb_box(b_bm, b_uv, cx, cy, deck_z, deck_z + h, hl, hw, ux, uy, vx, vy, bldg_mat_idx["Mat_NgTimber"], uv_scale=4.0)
                        add_pitched_hip_roof(b_bm, b_uv, cx, cy, deck_z + h, min(1.5, W * 0.28), hl + 0.36, hw + 0.38, ux, uy, vx, vy, bldg_mat_idx["Mat_RoofRust"], bldg_mat_idx["Mat_NgTimber"], is_gable=True, add_fascia=full_det)

                    elif arch in ("ng_bungalow", "ng_compound_duplex"):
                        plinth_z = 0.42 if full_det else 0.0
                        top_z = plinth_z + h
                        if full_det:
                            add_obb_box(b_bm, b_uv, cx, cy, 0.0, plinth_z, hl + 0.22, hw + 0.22, ux, uy, vx, vy, pop_i, uv_scale=4.0)
                            porch_x = cx + vx * (hw + 0.65)
                            porch_y = cy + vy * (hw + 0.65)
                            add_obb_box(b_bm, b_uv, porch_x, porch_y, 0.0, plinth_z * 0.55, min(1.8, hl * 0.45), 0.55, ux, uy, vx, vy, pop_i, uv_scale=3.0)

                        # Main walls + shaded front covered veranda portico
                        veranda_d = min(1.35, W * 0.20) if full_det else 0.0
                        main_hw = hw - veranda_d * 0.35
                        main_cx = cx - vx * (veranda_d * 0.35)
                        main_cy = cy - vy * (veranda_d * 0.35)
                        add_obb_box(b_bm, b_uv, main_cx, main_cy, plinth_z, top_z, hl, main_hw, ux, uy, vx, vy, w_idx, uv_scale=4.0)

                        if full_det:
                            # Projecting covered veranda portico canopy + Twin White POP Front Columns!
                            port_cx = cx + vx * (hw + 0.25)
                            port_cy = cy + vy * (hw + 0.25)
                            col_span = min(1.9, hl * 0.55)
                            for c_s in (-1.0, 1.0):
                                px = port_cx + ux * (col_span * c_s)
                                py = port_cy + uy * (col_span * c_s)
                                add_obb_box(b_bm, b_uv, px, py, plinth_z, top_z - 0.15, 0.19, 0.19, ux, uy, vx, vy, pop_i, uv_scale=2.0)
                            # Portico roof fascia slab
                            add_obb_box(b_bm, b_uv, port_cx, port_cy, top_z - 0.28, top_z + 0.05, col_span + 0.45, 0.85, ux, uy, vx, vy, pop_i, uv_scale=3.0)

                            # Split AC Condenser unit on side wall + elevated GeePee Water Tank Tower
                            if L >= 6.0 and W >= 5.0:
                                ac_x = main_cx + ux * (hl + 0.16) - vx * (main_hw * 0.35)
                                ac_y = main_cy + uy * (hl + 0.16) - vy * (main_hw * 0.35)
                                add_obb_box(d_bm, d_uv, ac_x, ac_y, plinth_z + 1.8, plinth_z + 2.38, 0.18, 0.44, ux, uy, vx, vy, 0, uv_scale=2.0)

                            if bldg["has_tank"]:
                                tx = main_cx - ux * max(0.8, hl - 0.9) - vx * max(0.6, main_hw - 0.9)
                                ty = main_cy - uy * max(0.8, hl - 0.9) - vy * max(0.6, main_hw - 0.9)
                                stand_top = top_z + 1.45
                                for lx in (-0.38, 0.38):
                                    for ly in (-0.38, 0.38):
                                        add_obb_box(d_bm, d_uv, tx + ux * lx + vx * ly, ty + uy * lx + vy * ly, top_z - 0.2, stand_top, 0.05, 0.05, ux, uy, vx, vy, 1, uv_scale=2.0)
                                tank_mat_i = 2 if (bi % 3 != 0) else 3  # Black or Royal-Blue GeePee tank!
                                add_cylinder_v(d_bm, d_uv, tx, ty, stand_top, stand_top + 1.25, 0.56, 8, tank_mat_i, cap_top=True)

                            # Perimeter Sandcrete Compound Wall & Black/Gold Iron Gate!
                            if bldg["has_wall"]:
                                fl = hl + 1.35
                                fw = hw + 1.45
                                wall_h = 1.85
                                # Rear wall, Left wall, Right wall
                                add_obb_box(b_bm, b_uv, cx - vx * fw, cy - vy * fw, 0.0, wall_h, fl, 0.13, ux, uy, vx, vy, fence_i, uv_scale=4.0)
                                add_obb_box(b_bm, b_uv, cx - ux * fl, cy - uy * fl, 0.0, wall_h, 0.13, fw, ux, uy, vx, vy, fence_i, uv_scale=4.0)
                                add_obb_box(b_bm, b_uv, cx + ux * fl, cy + uy * fl, 0.0, wall_h, 0.13, fw, ux, uy, vx, vy, fence_i, uv_scale=4.0)
                                # Front fence flanking left & right of central driveway gate
                                gate_hw = min(1.55, fl * 0.42)
                                side_len = (fl - gate_hw) * 0.5
                                if side_len > 0.35:
                                    for s in (-1.0, 1.0):
                                        sc = gate_hw + side_len
                                        add_obb_box(b_bm, b_uv, cx + ux * (s * sc) + vx * fw, cy + uy * (s * sc) + vy * fw, 0.0, wall_h, side_len, 0.13, ux, uy, vx, vy, fence_i, uv_scale=4.0)
                                # Gate pillars + black iron gate
                                for s in (-1.0, 1.0):
                                    add_obb_box(b_bm, b_uv, cx + ux * (s * gate_hw) + vx * fw, cy + uy * (s * gate_hw) + vy * fw, 0.0, 2.30, 0.24, 0.24, ux, uy, vx, vy, pop_i, uv_scale=2.0)
                                add_obb_box(b_bm, b_uv, cx + vx * fw, cy + vy * fw, 0.06, 1.85, gate_hw - 0.18, 0.06, ux, uy, vx, vy, gate_i, uv_scale=2.0)

                        # True 3D Overhanging Pitched Hip/Gable Aluminum Roof
                        ridge_h = min(2.45, max(1.25, W * 0.26))
                        add_pitched_hip_roof(b_bm, b_uv, cx, cy, top_z, ridge_h, hl + 0.52, hw + 0.52, ux, uy, vx, vy, r_idx, pop_i, is_gable=(bldg["roof_style"] == "gable"), add_fascia=full_det)

                    elif arch == "ng_tenement":
                        # 2-3 story Ebute Metta / Isale Eko "Face-Me-I-Face-You" with cantilevered front balconies & shop awnings!
                        plinth_z = 0.35
                        top_z = plinth_z + h
                        add_obb_box(b_bm, b_uv, cx, cy, 0.0, plinth_z, hl + 0.15, hw + 0.15, ux, uy, vx, vy, pop_i, uv_scale=4.0)
                        add_obb_box(b_bm, b_uv, cx, cy, plinth_z, top_z, hl, hw, ux, uy, vx, vy, bldg_mat_idx["Mat_NgTenement"], uv_scale=7.0)
                        if full_det:
                            # Cantilevered upper balconies + iron railings facing street (+v)
                            balc_cx = cx + vx * (hw + 0.58)
                            balc_cy = cy + vy * (hw + 0.58)
                            for fz in (3.65, 6.95):
                                if fz < top_z - 0.8:
                                    add_obb_box(b_bm, b_uv, balc_cx, balc_cy, fz - 0.14, fz + 0.08, hl * 0.92, 0.62, ux, uy, vx, vy, pop_i, uv_scale=4.0)
                                    # Balcony front railing rail + end rails
                                    add_obb_box(d_bm, d_uv, balc_cx + vx * 0.54, balc_cy + vy * 0.54, fz + 0.82, fz + 0.94, hl * 0.92, 0.05, ux, uy, vx, vy, 4, uv_scale=2.0)
                                    for rs in (-0.85, -0.4, 0.0, 0.4, 0.85):
                                        rx = balc_cx + ux * (hl * rs) + vx * 0.54
                                        ry = balc_cy + uy * (hl * rs) + vy * 0.54
                                        add_obb_box(d_bm, d_uv, rx, ry, fz + 0.08, fz + 0.90, 0.05, 0.05, ux, uy, vx, vy, 4, uv_scale=2.0)
                            # Ground-floor shopfront shade canopy
                            add_obb_box(d_bm, d_uv, cx + vx * (hw + 0.65), cy + vy * (hw + 0.65), 2.52, 2.66, hl * 0.88, 0.68, ux, uy, vx, vy, 5, uv_scale=3.0)
                            if bldg["has_tank"]:
                                tx = cx - ux * max(0.7, hl - 1.0) - vx * max(0.7, hw - 1.0)
                                ty = cy - uy * max(0.7, hl - 1.0) - vy * max(0.7, hw - 1.0)
                                add_cylinder_v(d_bm, d_uv, tx, ty, top_z + 1.1, top_z + 2.35, 0.56, 8, 2, cap_top=True)
                                add_obb_box(d_bm, d_uv, tx, ty, top_z, top_z + 1.15, 0.42, 0.42, ux, uy, vx, vy, 1, uv_scale=2.0)

                        ridge_h = min(2.3, max(1.2, W * 0.24))
                        add_pitched_hip_roof(b_bm, b_uv, cx, cy, top_z, ridge_h, hl + 0.46, hw + 0.46, ux, uy, vx, vy, r_idx, pop_i, is_gable=False)

                    elif arch == "ng_mosque":
                        # Crisp white Mosque with green trim, 4 corner minarets & central dome!
                        add_obb_box(b_bm, b_uv, cx, cy, 0.0, 0.45, hl + 0.25, hw + 0.25, ux, uy, vx, vy, pop_i, uv_scale=4.0)
                        add_obb_box(b_bm, b_uv, cx, cy, 0.45, h, hl, hw, ux, uy, vx, vy, bldg_mat_idx["Mat_NgPlasterWhite"], uv_scale=6.0)
                        add_obb_box(b_bm, b_uv, cx, cy, h, h + 0.55, hl + 0.15, hw + 0.15, ux, uy, vx, vy, bldg_mat_idx["Mat_RoofGreen"], uv_scale=4.0)
                        # Central Dome
                        dome_r = min(hl, hw) * 0.46
                        add_cylinder_v(b_bm, b_uv, cx, cy, h + 0.55, h + 2.2, dome_r, 10, bldg_mat_idx["Mat_RoofGreen"], cap_top=True)
                        add_cylinder_v(b_bm, b_uv, cx, cy, h + 2.2, h + 3.4, dome_r * 0.65, 10, bldg_mat_idx["Mat_RoofGreen"], cap_top=True)
                        # 4 Corner Minarets
                        for sx in (-1.0, 1.0):
                            for sy in (-1.0, 1.0):
                                mx = cx + ux * (hl - 0.65) * sx + vx * (hw - 0.65) * sy
                                my = cy + uy * (hl - 0.65) * sx + vy * (hw - 0.65) * sy
                                add_obb_box(b_bm, b_uv, mx, my, h, h + 4.4, 0.65, 0.65, ux, uy, vx, vy, bldg_mat_idx["Mat_NgPlasterWhite"], uv_scale=3.0)
                                add_cylinder_v(b_bm, b_uv, mx, my, h + 4.4, h + 5.8, 0.52, 8, bldg_mat_idx["Mat_RoofGreen"], cap_top=True)

                    else:
                        # ng_commercial_plaza (Lagos Island multi-story with horizontal slab sunbreakers & roof parapet)
                        add_obb_box(b_bm, b_uv, cx, cy, 0.0, h, hl, hw, ux, uy, vx, vy, bldg_mat_idx["Mat_NgCommercial"], uv_scale=8.0)
                        add_obb_box(b_bm, b_uv, cx, cy, h, h + 0.72, hl + 0.25, hw + 0.25, ux, uy, vx, vy, pop_i, uv_scale=4.0)
                        add_obb_box(b_bm, b_uv, cx, cy, h - 0.05, h + 0.45, hl * 0.45, hw * 0.45, ux, uy, vx, vy, bldg_mat_idx["Mat_RoofCharcoal"], uv_scale=4.0)
                        if full_det:
                            # Wrap-around concrete slab sunbreaker cornices every 3.4m
                            z_f = 3.5
                            while z_f < h - 1.0:
                                add_obb_box(d_bm, d_uv, cx, cy, z_f, z_f + 0.22, hl + 0.30, hw + 0.30, ux, uy, vx, vy, 0, uv_scale=5.0)
                                z_f += 3.4
                else:
                    # Irregular polygon footprint: faithful CCW extruded walls + white POP cornice + roof cap!
                    fp = bldg["fp"]
                    area2 = sum(fp[i][0] * fp[(i + 1) % len(fp)][1] - fp[(i + 1) % len(fp)][0] * fp[i][1] for i in range(len(fp)))
                    if area2 < 0:
                        fp = list(reversed(fp))
                    z_base = 1.1 if arch == "makoko_stilt" else 0.0
                    if arch == "makoko_stilt":
                        for pt in fp[::max(1, len(fp) // 4)]:
                            add_obb_box(b_bm, b_uv, pt[0], pt[1], -2.6, 1.1, 0.12, 0.12, 1, 0, 0, 1, bldg_mat_idx["Mat_NgTimber"], uv_scale=2.0)
                    n = len(fp)
                    top_h = z_base + h
                    bot_vs = [b_bm.verts.new((p[0], p[1], z_base)) for p in fp]
                    top_vs = [b_bm.verts.new((p[0], p[1], top_h)) for p in fp]
                    u_acc = 0.0
                    for i in range(n):
                        ni = (i + 1) % n
                        seg_w = math.hypot(fp[ni][0] - fp[i][0], fp[ni][1] - fp[i][1])
                        if seg_w < 0.2:
                            continue
                        u_next = u_acc + seg_w / 7.5
                        v_top = h / 7.5
                        add_quad_uv(b_bm, b_uv, (bot_vs[i], bot_vs[ni], top_vs[ni], top_vs[i]), ((u_acc, v_top), (u_next, v_top), (u_next, 0.0), (u_acc, 0.0)), w_idx)
                        u_acc = u_next
                    for tri in bldg["roof_tris"]:
                        vs = [b_bm.verts.new((p[0], p[1], top_h)) for p in tri]
                        uvs = [(p[0] / 5.0, p[1] / 5.0) for p in tri]
                        add_tri_uv(b_bm, b_uv, vs, uvs, r_idx)

            b_mesh = bpy.data.meshes.new(f"{ch['id']}_Buildings")
            b_bm.to_mesh(b_mesh)
            b_bm.free()
            b_obj = bpy.data.objects.new("ChunkBuildings-col", b_mesh)
            bpy.context.collection.objects.link(b_obj)
            for m in chunk_mats_bldgs:
                b_obj.data.materials.append(m)

            if len(d_bm.faces) > 0:
                d_mesh = bpy.data.meshes.new(f"{ch['id']}_DetailsLOD0")
                d_bm.to_mesh(d_mesh)
                d_obj = bpy.data.objects.new("ChunkDetailsLOD0", d_mesh)
                bpy.context.collection.objects.link(d_obj)
                for m in chunk_mats_det:
                    d_obj.data.materials.append(m)
            d_bm.free()

        raw_ch = BUILD_DIR / f"raw_{ch['id']}.glb"
        opt_ch = CHUNKS_DIR / f"{ch['id']}.glb"
        bpy.ops.export_scene.gltf(filepath=str(raw_ch), export_format="GLB", export_yup=True, export_materials="EXPORT")
        subprocess.run(["gltfpack", "-i", str(raw_ch), "-o", str(opt_ch), "-noq", "-kn"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        raw_ch.unlink(missing_ok=True)
        write_chunk_import_discard_images(opt_ch)
        total_chunk_bytes += opt_ch.stat().st_size

    print(f"[blender] Built {len(prep['chunks'])} authentic Nigerian chunk GLBs (total: {total_chunk_bytes // 1024} KB)")


def main() -> None:
    if "--blender-mode" in sys.argv:
        run_blender_stage()
    else:
        run_host_prep()
        subprocess.run(
            ["blender", "-b", "--python", str(Path(__file__).resolve()), "--", "--blender-mode"],
            check=True,
        )


if __name__ == "__main__":
    main()
