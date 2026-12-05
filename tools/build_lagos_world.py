#!/usr/bin/env python3
"""Build 8x8 streamed 250m Lagos city chunks + iconic Lekki-Ikoyi Link Bridge GLBs."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_JSON = REPO_ROOT / "data" / "lagos" / "vi_lekki_ikoyi_2km.json"
PREP_JSON = REPO_ROOT / "build" / "world_chunks_prep.json"
BUILD_DIR = REPO_ROOT / "build"
CHUNKS_DIR = REPO_ROOT / "game" / "assets" / "chunks"
MODELS_DIR = REPO_ROOT / "game" / "assets" / "models"


def run_host_prep() -> dict:
    import shapely
    from shapely.geometry import LineString, MultiLineString, Polygon, box
    from shapely.ops import unary_union
    from shapely.strtree import STRtree

    data = json.loads(DATA_JSON.read_text())
    land_polys = [Polygon(rings[0], rings[1:]) for rings in data["land_polygons"] if len(rings[0]) >= 3]
    land_polys = [p if p.is_valid else p.buffer(0) for p in land_polys]
    land_union = unary_union(land_polys)

    # Shoreline boundaries excluding outer map frame
    frame_boundary = box(-1050.0, -1050.0, 1050.0, 1050.0).boundary.buffer(1.5)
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
        bldg_items.append((c.x, c.y, b["height"], b["style"], p))

    bldg_tree = STRtree(bldg_polys) if bldg_polys else None

    road_items = []
    road_buffers = []
    for r in data["roads"]:
        pts = r["points_xy"]
        if len(pts) >= 2:
            ls = LineString(pts)
            tier = 2 if r["highway"] in ("motorway", "trunk", "primary", "primary_link") else (
                1 if r["highway"] in ("secondary", "secondary_link", "tertiary", "tertiary_link") else 0
            )
            w = float(r["width"])
            road_items.append((ls, tier, w))
            road_buffers.append(ls.buffer(w * 0.5 + 0.8))
    road_tree = STRtree(road_buffers) if road_buffers else None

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
            # Ensure CCW winding for +Z up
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

    chunks_prep = []
    manifest_chunks = []

    for r in range(8):
        for c in range(8):
            bx0 = -1000.0 + c * 250.0
            by0 = -1000.0 + r * 250.0
            cbox = box(bx0, by0, bx0 + 250.0, by0 + 250.0)
            cid = f"chunk_{r}_{c}"

            # 1. Land triangles clipped to chunk
            land_tris = []
            for lp in extract_poly_list(land_union.intersection(cbox)):
                land_tris.extend(triangulate_poly(lp))

            # 2. Seawall segments along water shoreline in chunk
            seawall_segs = []
            for sl in extract_lines(shore_lines.intersection(cbox)):
                coords = list(sl.coords)
                for i in range(len(coords) - 1):
                    p0, p1 = coords[i], coords[i + 1]
                    if math.hypot(p1[0] - p0[0], p1[1] - p0[1]) >= 0.4:
                        seawall_segs.append([[round(p0[0], 2), round(p0[1], 2)], [round(p1[0], 2), round(p1[1], 2)]])

            # 3. Clipped roads + palms/streetlamps
            chunk_roads = []
            palms = []
            lamps = []
            road_clip_box = box(bx0 - 2.0, by0 - 2.0, bx0 + 252.0, by0 + 252.0)

            for ls, tier, width in road_items:
                if not ls.intersects(road_clip_box):
                    continue
                for cls in extract_lines(ls.intersection(road_clip_box)):
                    if cls.length < 1.5:
                        continue
                    pts = [[round(x, 2), round(y, 2)] for x, y in cls.coords]
                    chunk_roads.append({"tier": tier, "width": width, "pts": pts})

                    # Sample streetlamps & palms along major avenues (tier >= 1)
                    if tier >= 1 and cls.length >= 25.0:
                        step = 32.0 if tier == 2 else 42.0
                        dist = 12.0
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
                                off = (width * 0.5) + 2.1
                                px, py = p.x + nx * off * side, p.y + ny * off * side
                                pt_geom = shapely.Point(px, py)
                                in_bldg = False
                                if bldg_tree is not None:
                                    for hit in bldg_tree.query(pt_geom.buffer(1.8)):
                                        if bldg_polys[hit].buffer(1.2).contains(pt_geom):
                                            in_bldg = True
                                            break
                                in_road = False
                                if road_tree is not None:
                                    for hit in road_tree.query(pt_geom):
                                        if road_buffers[hit].contains(pt_geom):
                                            in_road = True
                                            break
                                if not in_bldg and not in_road and land_union.contains(pt_geom):
                                    yaw = math.atan2(-nx * side, ny * side)
                                    # Godot coords: gx = bx, gz = -by
                                    if idx_side % 2 == 0:
                                        lamps.append([round(px, 2), 0.0, round(-py, 2), round(yaw, 3)])
                                    else:
                                        palms.append([round(px, 2), 0.0, round(-py, 2), round(yaw, 3)])
                            dist += step
                            idx_side += 1

            # 4. Buildings whose centroid is inside this chunk
            chunk_bldgs = []
            for cx, cy, bh, style, poly in bldg_items:
                if bx0 <= cx < bx0 + 250.0 and by0 <= cy < by0 + 250.0:
                    fp = [[round(x, 2), round(y, 2)] for x, y in list(poly.exterior.coords)[:-1]]
                    roof_tris = triangulate_poly(poly)
                    if len(fp) >= 3 and roof_tris:
                        chunk_bldgs.append({
                            "h": bh,
                            "style": style,
                            "fp": fp,
                            "roof_tris": roof_tris,
                        })

            if not land_tris and not chunk_roads and not chunk_bldgs:
                continue

            chunks_prep.append({
                "id": cid,
                "land_tris": land_tris,
                "seawall_segs": seawall_segs,
                "roads": chunk_roads,
                "buildings": chunk_bldgs,
            })
            manifest_chunks.append({
                "id": cid,
                "gx_center": round(bx0 + 125.0, 1),
                "gz_center": round(-(by0 + 125.0), 1),
                "path": f"res://assets/chunks/{cid}.glb",
                "palms": palms[:40],
                "lamps": lamps[:40],
            })

    prep_payload = {
        "bridge_centerline_xy": data["bridge_centerline_xy"],
        "chunks": chunks_prep,
    }
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    CHUNKS_DIR.mkdir(parents=True, exist_ok=True)
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    PREP_JSON.write_text(json.dumps(prep_payload))
    (CHUNKS_DIR / "manifest.json").write_text(json.dumps({"chunks": manifest_chunks}))
    print(f"[host] Prepared {len(chunks_prep)} chunks (manifest -> {CHUNKS_DIR / 'manifest.json'})")
    return {"chunk_ids": [c["id"] for c in chunks_prep]}


def run_blender_stage() -> None:
    import bmesh
    import bpy
    from mathutils import Vector

    prep = json.loads(PREP_JSON.read_text())

    def clear_scene() -> None:
        bpy.ops.object.select_all(action="SELECT")
        bpy.ops.object.delete(use_global=False)
        for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.armatures):
            for item in list(coll):
                if item.users == 0:
                    coll.remove(item)

    def make_mat(name: str, rgba: tuple[float, float, float, float], rough: float = 0.7, metallic: float = 0.0):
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
            "Mat_Land": make_mat("Mat_Land", (0.58, 0.55, 0.49, 1.0), 0.85),
            "Mat_Seawall": make_mat("Mat_Seawall", (0.42, 0.41, 0.39, 1.0), 0.88),
            "Mat_Road": make_mat("Mat_Road", (0.14, 0.145, 0.155, 1.0), 0.78),
            "Mat_Sidewalk": make_mat("Mat_Sidewalk", (0.64, 0.61, 0.56, 1.0), 0.80),
            "Mat_FacadeGlass": make_mat("Mat_FacadeGlass", (0.18, 0.38, 0.52, 1.0), 0.18, 0.35),
            "Mat_FacadeRes": make_mat("Mat_FacadeRes", (0.82, 0.75, 0.63, 1.0), 0.78),
            "Mat_Roof": make_mat("Mat_Roof", (0.52, 0.27, 0.21, 1.0), 0.70),
            "Mat_BridgeConcrete": make_mat("Mat_BridgeConcrete", (0.84, 0.83, 0.80, 1.0), 0.65),
            "Mat_BridgeCable": make_mat("Mat_BridgeCable", (0.92, 0.93, 0.96, 1.0), 0.25, 0.80),
            "Mat_TollCanopy": make_mat("Mat_TollCanopy", (0.76, 0.80, 0.84, 1.0), 0.28, 0.70),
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
            add_quad_uv(
                bm,
                uv_layer,
                (ring0[i], ring0[ni], ring1[ni], ring1[i]),
                ((0.0, 0.0), (1.0, 0.0), (1.0, seg_len), (0.0, seg_len)),
                mat_idx,
            )

    def add_box(bm, uv_layer, center: Vector, sx: float, sy: float, sz: float, mat_idx: int, tx: Vector = Vector((1, 0, 0)), ty: Vector = Vector((0, 1, 0))) -> None:
        hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
        tz = Vector((0, 0, 1))
        corners = [
            center - tx * hx - ty * hy - tz * hz,
            center + tx * hx - ty * hy - tz * hz,
            center + tx * hx + ty * hy - tz * hz,
            center - tx * hx + ty * hy - tz * hz,
            center - tx * hx - ty * hy + tz * hz,
            center + tx * hx - ty * hy + tz * hz,
            center + tx * hx + ty * hy + tz * hz,
            center - tx * hx + ty * hy + tz * hz,
        ]
        vs = [bm.verts.new(c) for c in corners]
        faces = [
            (0, 1, 5, 4, sx, sz),
            (1, 2, 6, 5, sy, sz),
            (2, 3, 7, 6, sx, sz),
            (3, 0, 4, 7, sy, sz),
            (4, 5, 6, 7, sx, sy),
            (3, 2, 1, 0, sx, sy),
        ]
        for a, b, c, d, w, h in faces:
            add_quad_uv(bm, uv_layer, (vs[a], vs[b], vs[c], vs[d]), ((0, 0), (w / 6.0, 0), (w / 6.0, h / 6.0), (0, h / 6.0)), mat_idx)

    # =========================================================================
    # PART A: Iconic Lekki-Ikoyi Link Bridge GLB
    # =========================================================================
    clear_scene()
    mats = create_world_mats()
    raw_pts = prep["bridge_centerline_xy"]

    # Resample bridge centerline uniformly to 64 segments
    cum = [0.0]
    for i in range(1, len(raw_pts)):
        cum.append(cum[-1] + math.hypot(raw_pts[i][0] - raw_pts[i - 1][0], raw_pts[i][1] - raw_pts[i - 1][1]))
    total_len = cum[-1]
    N = 64
    samples = []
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
        z = 11.5 * (math.sin(math.pi * t) ** 0.85) + 0.08
        samples.append((t, x, y, z, target))

    deck_bm = bmesh.new()
    deck_uv = deck_bm.loops.layers.uv.new("UVMap")
    deck_mats = [mats["Mat_Road"], mats["Mat_Sidewalk"], mats["Mat_BridgeConcrete"], mats["Mat_TollCanopy"]]
    # Indices: 0=Road, 1=Sidewalk, 2=Concrete, 3=TollCanopy

    # Compute normals at each sample station
    frames = []
    for k, (t, x, y, z, dist) in enumerate(samples):
        k0 = max(0, k - 1)
        k1 = min(N, k + 1)
        tx = samples[k1][1] - samples[k0][1]
        ty = samples[k1][2] - samples[k0][2]
        tlen = max(1e-5, math.hypot(tx, ty))
        tx /= tlen
        ty /= tlen
        nx, ny = -ty, tx
        frames.append((t, Vector((x, y, z)), Vector((tx, ty, 0.0)), Vector((nx, ny, 0.0)), dist))

    # Extrude continuous bridge deck profile across stations
    # Cross-section offsets (lateral_m, dz_m): road lanes, median, sidewalks, outer parapets
    def extrude_strip(lat_a: float, dz_a: float, lat_b: float, dz_b: float, mat_idx: int, u_scale: float = 1.0, v_scale: float = 1.0 / 14.0):
        prev_va = prev_vb = None
        for _, pos, _, nrm, dist in frames:
            va = deck_bm.verts.new(pos + nrm * lat_a + Vector((0, 0, dz_a)))
            vb = deck_bm.verts.new(pos + nrm * lat_b + Vector((0, 0, dz_b)))
            if prev_va is not None:
                v0 = (dist - (total_len / N)) * v_scale
                v1 = dist * v_scale
                add_quad_uv(deck_bm, deck_uv, (prev_va, va, vb, prev_vb), ((0.0, v0), (0.0, v1), (u_scale, v1), (u_scale, v0)), mat_idx)
            prev_va, prev_vb = va, vb

    # Two carriageways (westbound & eastbound)
    extrude_strip(-8.8, 0.0, -0.8, 0.0, 0, u_scale=1.0)
    extrude_strip(0.8, 0.0, 8.8, 0.0, 0, u_scale=1.0)
    # Central median barrier
    extrude_strip(-0.8, 0.0, -0.8, 0.45, 2, u_scale=0.3)
    extrude_strip(-0.8, 0.45, 0.8, 0.45, 2, u_scale=0.3)
    extrude_strip(0.8, 0.45, 0.8, 0.0, 2, u_scale=0.3)
    # Jogging sidewalks
    extrude_strip(-11.0, 0.22, -8.8, 0.22, 1, u_scale=1.0)
    extrude_strip(-8.8, 0.22, -8.8, 0.0, 2, u_scale=0.2)
    extrude_strip(8.8, 0.0, 8.8, 0.22, 2, u_scale=0.2)
    extrude_strip(8.8, 0.22, 11.0, 0.22, 1, u_scale=1.0)
    # Outer parapets & deck soffit underside
    extrude_strip(-11.45, 1.05, -11.0, 1.05, 2, u_scale=0.2)
    extrude_strip(-11.0, 1.05, -11.0, 0.22, 2, u_scale=0.2)
    extrude_strip(-11.45, -1.1, -11.45, 1.05, 2, u_scale=0.4)
    extrude_strip(11.0, 0.22, 11.0, 1.05, 2, u_scale=0.2)
    extrude_strip(11.0, 1.05, 11.45, 1.05, 2, u_scale=0.2)
    extrude_strip(11.45, 1.05, 11.45, -1.1, 2, u_scale=0.4)
    extrude_strip(11.45, -1.1, -11.45, -1.1, 2, u_scale=2.0)

    # Support piers across Five Cowries Creek & approaches
    for k in range(6, N - 4, 6):
        _, pos, tang, nrm, _ = frames[k]
        pier_h = max(1.0, pos.z + 3.5)
        pier_center = Vector((pos.x, pos.y, (pos.z - 4.0) * 0.5))
        for lat in (-7.2, 7.2):
            add_box(deck_bm, deck_uv, pier_center + nrm * lat, 2.2, 2.8, pier_h, 2, tang, nrm)

    # Lekki Toll Plaza Canopy at eastern approach (station k ~ 57, t ~ 0.89)
    _, toll_pos, toll_tang, toll_nrm, _ = frames[int(N * 0.89)]
    add_box(deck_bm, deck_uv, toll_pos + Vector((0, 0, 6.2)), 14.0, 29.0, 1.1, 3, toll_tang, toll_nrm)
    for lat in (-10.5, -5.2, 0.0, 5.2, 10.5):
        add_box(deck_bm, deck_uv, toll_pos + toll_nrm * lat + Vector((0, 0, 2.9)), 6.0, 1.1, 5.8, 2, toll_tang, toll_nrm)

    deck_mesh = bpy.data.meshes.new("BridgeDeckMesh")
    deck_bm.to_mesh(deck_mesh)
    deck_bm.free()
    deck_obj = bpy.data.objects.new("BridgeDeck-col", deck_mesh)
    bpy.context.collection.objects.link(deck_obj)
    for m in deck_mats:
        deck_obj.data.materials.append(m)

    # Iconic 90m Cable-Stayed Pylon + 28 Stay Cables at center (k = N // 2)
    pylon_bm = bmesh.new()
    pylon_uv = pylon_bm.loops.layers.uv.new("UVMap")
    pylon_mats = [mats["Mat_BridgeConcrete"], mats["Mat_BridgeCable"]]

    _, mid_pos, mid_tang, mid_nrm, _ = frames[N // 2]
    # Twin tapering A-frame legs straddling deck at +/- 12.6m -> converging to +/- 2.0m at z=88m
    leg_segments = 8
    z_bot = -4.0
    z_top = 88.0
    for side in (-1.0, 1.0):
        for s in range(leg_segments):
            f0 = s / leg_segments
            f1 = (s + 1) / leg_segments
            z0 = z_bot + (z_top - z_bot) * f0
            z1 = z_bot + (z_top - z_bot) * f1
            lat0 = side * (12.8 * (1.0 - f0) + 1.8 * f0)
            lat1 = side * (12.8 * (1.0 - f1) + 1.8 * f1)
            r0 = 1.9 * (1.0 - 0.45 * f0)
            p0 = Vector((mid_pos.x, mid_pos.y, z0)) + mid_nrm * lat0
            p1 = Vector((mid_pos.x, mid_pos.y, z1)) + mid_nrm * lat1
            add_prism_between(pylon_bm, pylon_uv, p0, p1, r0, 0)

    # Crossbeams & central top spire
    add_box(pylon_bm, pylon_uv, Vector((mid_pos.x, mid_pos.y, 44.0)), 3.0, 15.0, 2.4, 0, mid_tang, mid_nrm)
    add_box(pylon_bm, pylon_uv, Vector((mid_pos.x, mid_pos.y, 76.0)), 2.6, 8.2, 2.6, 0, mid_tang, mid_nrm)
    add_box(pylon_bm, pylon_uv, Vector((mid_pos.x, mid_pos.y, 88.5)), 2.8, 5.2, 4.5, 0, mid_tang, mid_nrm)

    # 28 Stay Cables (14 West + 14 East fanning from pylon upper anchor zone to central median)
    # 7 pairs on West side, 7 pairs on East side -> 28 cables total!
    for dir_sign in (-1, 1):
        for c_idx in range(7):
            k_anchor = (N // 2) + dir_sign * (2 + c_idx * 2)
            _, a_pos, _, a_nrm, _ = frames[k_anchor]
            pylon_z = 52.0 + c_idx * 5.0
            for lat_sign in (-1.0, 1.0):
                top_pt = Vector((mid_pos.x, mid_pos.y, pylon_z)) + mid_nrm * (lat_sign * 1.4)
                bot_pt = a_pos + a_nrm * (lat_sign * 0.45) + Vector((0, 0, 0.55))
                add_prism_between(pylon_bm, pylon_uv, top_pt, bot_pt, 0.14, 1)

    pylon_mesh = bpy.data.meshes.new("BridgePylonMesh")
    pylon_bm.to_mesh(pylon_mesh)
    pylon_bm.free()
    pylon_obj = bpy.data.objects.new("BridgePylon-col", pylon_mesh)
    bpy.context.collection.objects.link(pylon_obj)
    for m in pylon_mats:
        pylon_obj.data.materials.append(m)

    raw_bridge = BUILD_DIR / "raw_bridge.glb"
    opt_bridge = MODELS_DIR / "lekki_ikoyi_bridge.glb"
    bpy.ops.export_scene.gltf(filepath=str(raw_bridge), export_format="GLB", export_yup=True, export_materials="EXPORT")
    subprocess.run(["gltfpack", "-i", str(raw_bridge), "-o", str(opt_bridge), "-noq", "-kn"], check=True)
    print(f"[blender] Exported optimized bridge: {opt_bridge} ({opt_bridge.stat().st_size // 1024} KB)")

    # =========================================================================
    # PART B: 8x8 Streamed 250m Chunks
    # =========================================================================
    chunk_mats_terrain = [mats["Mat_Land"], mats["Mat_Seawall"]]
    chunk_mats_roads = [mats["Mat_Road"]]
    chunk_mats_bldgs = [mats["Mat_FacadeRes"], mats["Mat_FacadeGlass"], mats["Mat_Roof"]]

    total_chunk_bytes = 0
    for ch in prep["chunks"]:
        clear_scene()
        mats = create_world_mats()
        chunk_mats_terrain = [mats["Mat_Land"], mats["Mat_Seawall"]]
        chunk_mats_roads = [mats["Mat_Road"]]
        chunk_mats_bldgs = [mats["Mat_FacadeRes"], mats["Mat_FacadeGlass"], mats["Mat_Roof"]]

        # 1. Terrain + Seawalls
        if ch["land_tris"] or ch["seawall_segs"]:
            t_bm = bmesh.new()
            t_uv = t_bm.loops.layers.uv.new("UVMap")
            for tri in ch["land_tris"]:
                vs = [t_bm.verts.new((p[0], p[1], 0.0)) for p in tri]
                uvs = [(p[0] / 12.0, p[1] / 12.0) for p in tri]
                add_tri_uv(t_bm, t_uv, vs, uvs, 0)
            for p0, p1 in ch["seawall_segs"]:
                seglen = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
                v0 = t_bm.verts.new((p0[0], p0[1], 0.0))
                v1 = t_bm.verts.new((p1[0], p1[1], 0.0))
                v2 = t_bm.verts.new((p1[0], p1[1], -2.6))
                v3 = t_bm.verts.new((p0[0], p0[1], -2.6))
                add_quad_uv(t_bm, t_uv, (v0, v1, v2, v3), ((0, 1), (seglen / 6.0, 1), (seglen / 6.0, 0), (0, 0)), 1)
                # Also add reverse face in case shoreline orientation varies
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
                    v_next = v_acc + slen / 14.0
                    add_quad_uv(r_bm, r_uv, (va, vd, vc, vb), ((0.0, v_acc), (0.0, v_next), (1.0, v_next), (1.0, v_acc)), 0)
                    v_acc = v_next
            r_mesh = bpy.data.meshes.new(f"{ch['id']}_Roads")
            r_bm.to_mesh(r_mesh)
            r_bm.free()
            r_obj = bpy.data.objects.new("ChunkRoads-col", r_mesh)
            bpy.context.collection.objects.link(r_obj)
            for m in chunk_mats_roads:
                r_obj.data.materials.append(m)

        # 3. Merged Buildings with Box-Projected UVs & Triangulated Roofs
        if ch["buildings"]:
            b_bm = bmesh.new()
            b_uv = b_bm.loops.layers.uv.new("UVMap")
            for bldg in ch["buildings"]:
                fp = bldg["fp"]
                h = bldg["h"]
                wall_mat = 1 if bldg["style"] == "glass" else 0
                # Ensure CCW footprint so outward wall normals face out
                area2 = sum(fp[i][0] * fp[(i + 1) % len(fp)][1] - fp[(i + 1) % len(fp)][0] * fp[i][1] for i in range(len(fp)))
                if area2 < 0:
                    fp = list(reversed(fp))
                n = len(fp)
                bot_vs = [b_bm.verts.new((p[0], p[1], 0.0)) for p in fp]
                top_vs = [b_bm.verts.new((p[0], p[1], h)) for p in fp]
                u_acc = 0.0
                for i in range(n):
                    ni = (i + 1) % n
                    seg_w = math.hypot(fp[ni][0] - fp[i][0], fp[ni][1] - fp[i][1])
                    if seg_w < 0.2:
                        continue
                    u_next = u_acc + seg_w / 12.0
                    v_top = h / 12.0
                    add_quad_uv(
                        b_bm,
                        b_uv,
                        (bot_vs[i], bot_vs[ni], top_vs[ni], top_vs[i]),
                        ((u_acc, v_top), (u_next, v_top), (u_next, 0.0), (u_acc, 0.0)),
                        wall_mat,
                    )
                    u_acc = u_next
                for tri in bldg["roof_tris"]:
                    vs = [b_bm.verts.new((p[0], p[1], h)) for p in tri]
                    uvs = [(p[0] / 6.0, p[1] / 6.0) for p in tri]
                    add_tri_uv(b_bm, b_uv, vs, uvs, 2)

            b_mesh = bpy.data.meshes.new(f"{ch['id']}_Buildings")
            b_bm.to_mesh(b_mesh)
            b_bm.free()
            b_obj = bpy.data.objects.new("ChunkBuildings-col", b_mesh)
            bpy.context.collection.objects.link(b_obj)
            for m in chunk_mats_bldgs:
                b_obj.data.materials.append(m)

        raw_ch = BUILD_DIR / f"raw_{ch['id']}.glb"
        opt_ch = CHUNKS_DIR / f"{ch['id']}.glb"
        bpy.ops.export_scene.gltf(filepath=str(raw_ch), export_format="GLB", export_yup=True, export_materials="EXPORT")
        subprocess.run(["gltfpack", "-i", str(raw_ch), "-o", str(opt_ch), "-noq", "-kn"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        raw_ch.unlink(missing_ok=True)
        total_chunk_bytes += opt_ch.stat().st_size

    raw_bridge.unlink(missing_ok=True)
    print(f"[blender] Built {len(prep['chunks'])} optimized chunk GLBs (total: {total_chunk_bytes // 1024} KB)")


def main() -> None:
    if "--blender-mode" in sys.argv:
        run_blender_stage()
    else:
        run_host_prep()
        subprocess.run(
            ["blender", "-b", "--python", str(Path(__file__).resolve()), "--", "--blender-mode"],
            check=True,
        )
        # Clean obsolete Phase 0 smoke models
        for old_name in ("lagos_sample_block.glb", "lagos_sample_block.glb.import", "hero_mobile.glb", "hero_mobile.glb.import"):
            (MODELS_DIR / old_name).unlink(missing_ok=True)


if __name__ == "__main__":
    main()
