#!/usr/bin/env python3
"""Fetch real Third Mainland Bridge & surrounding Lagos neighborhoods (2.0 km x 3.25 km) OSM data."""

from __future__ import annotations

import json
import math
import re
import tempfile
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests
from shapely.geometry import LineString, MultiLineString, MultiPolygon, Point, Polygon, box
from shapely.ops import unary_union
from shapely.strtree import STRtree

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_FULL = REPO_ROOT / "data" / "lagos" / "third_mainland_world.json"
OUT_MINIMAP_DATA = REPO_ROOT / "data" / "lagos" / "minimap_data.json"
OUT_MINIMAP_GAME = REPO_ROOT / "game" / "assets" / "data" / "minimap_data.json"

CENTER_LAT = 6.4745
CENTER_LON = 3.3925
M_PER_DEG_LAT = 110_574.0
M_PER_DEG_LON = 111_320.0 * math.cos(math.radians(CENTER_LAT))  # ~110610.0

WORLD_MIN_X = -1000.0
WORLD_MAX_X = 1000.0
WORLD_MIN_Y = -1625.0
WORLD_MAX_Y = 1625.0

TILES = [
    (3.3835, 6.4595, 3.4015, 6.4710),  # South: Adeniji Adele / Ring Road / Lagos Island
    (3.3835, 6.4700, 3.4015, 6.4805),  # Mid: Lagos Lagoon crossing & South Makoko
    (3.3835, 6.4795, 3.4015, 6.4895),  # North: Adekunle / Oko-Baba / Makoko / Ebute Metta
]


def parse_tag(other_tags: object, key: str) -> str | None:
    if not isinstance(other_tags, str) or not other_tags:
        return None
    m = re.search(rf'"{re.escape(key)}"=>"([^"]*)"', other_tags)
    return m.group(1) if m else None


def to_local(lon: float, lat: float) -> tuple[float, float]:
    return (round((lon - CENTER_LON) * M_PER_DEG_LON, 2), round((lat - CENTER_LAT) * M_PER_DEG_LAT, 2))


def geom_to_local(geom):
    if geom is None or geom.is_empty:
        return None
    gtype = geom.geom_type
    if gtype == "LineString":
        pts = [to_local(x, y) for x, y in geom.coords]
        return LineString(pts) if len(pts) >= 2 else None
    if gtype == "MultiLineString":
        parts = [LineString([to_local(x, y) for x, y in ls.coords]) for ls in geom.geoms if len(ls.coords) >= 2]
        return MultiLineString(parts) if parts else None
    if gtype == "Polygon":
        ext = [to_local(x, y) for x, y in geom.exterior.coords]
        ints = [[to_local(x, y) for x, y in r.coords] for r in geom.interiors if len(r.coords) >= 4]
        if len(ext) < 4:
            return None
        poly = Polygon(ext, ints)
        return poly if poly.is_valid else poly.buffer(0)
    if gtype == "MultiPolygon":
        polys = []
        for p in geom.geoms:
            lp = geom_to_local(p)
            if lp is not None and not lp.is_empty:
                if lp.geom_type == "Polygon":
                    polys.append(lp)
                elif lp.geom_type == "MultiPolygon":
                    polys.extend(list(lp.geoms))
        return MultiPolygon(polys) if polys else None
    return None


def extract_polys(geom) -> list[Polygon]:
    if geom is None or geom.is_empty:
        return []
    if geom.geom_type == "Polygon":
        return [geom]
    if geom.geom_type == "MultiPolygon":
        return [g for g in geom.geoms if not g.is_empty]
    if geom.geom_type == "GeometryCollection":
        out = []
        for g in geom.geoms:
            out.extend(extract_polys(g))
        return out
    return []


def poly_to_rings(poly: Polygon) -> list[list[list[float]]]:
    rings = [[[round(x, 2), round(y, 2)] for x, y in list(poly.exterior.coords)[:-1]]]
    for interior in poly.interiors:
        pts = [[round(x, 2), round(y, 2)] for x, y in list(interior.coords)[:-1]]
        if len(pts) >= 3:
            rings.append(pts)
    return rings


def tmb_deck_z(by: float) -> float:
    """Authentic Third Mainland Bridge vertical deck elevation (meters above datum/water= -1.4m)."""
    # Rises smoothly from +5.5m at Adeniji Adele interchange (by ~ -1250) to +11.6m over Lagos Lagoon,
    # gentle +13.2m navigation hump at center lagoon (by ~ -120), settling to +8.2m at Adekunle (+1000..+1625).
    if by <= -1250.0:
        return 5.4
    if by <= -850.0:
        t = (by - (-1250.0)) / 400.0
        s = t * t * (3.0 - 2.0 * t)
        return round(5.4 + 6.1 * s, 3)
    if by <= 650.0:
        # Gentle navigation clearance swell centered near by = -120
        u = (by - (-850.0)) / 1500.0
        arch = math.sin(math.pi * u) ** 1.25
        return round(11.5 + 1.8 * arch, 3)
    if by <= 1150.0:
        t = (by - 650.0) / 500.0
        s = t * t * (3.0 - 2.0 * t)
        return round(11.5 - 3.3 * s, 3)
    return 8.2


def resample_line(pts: list[tuple[float, float]], step_m: float = 28.0) -> list[list[float]]:
    ls = LineString(pts)
    n = max(4, int(round(ls.length / step_m)))
    out = []
    for k in range(n + 1):
        p = ls.interpolate((k / n) * ls.length)
        out.append([round(p.x, 2), round(p.y, 2)])
    return out


def main() -> None:
    OUT_FULL.parent.mkdir(parents=True, exist_ok=True)
    OUT_MINIMAP_GAME.parent.mkdir(parents=True, exist_ok=True)

    all_lines = []
    all_polys = []
    for i, bb in enumerate(TILES):
        bbox_str = f"{bb[0]:.4f},{bb[1]:.4f},{bb[2]:.4f},{bb[3]:.4f}"
        url = f"https://api.openstreetmap.org/api/0.6/map?bbox={bbox_str}"
        print(f"Fetching tile {i + 1}/3: {url} ...")
        resp = requests.get(url, timeout=60, headers={"User-Agent": "MyGames-Lagos-Phase2/1.0"})
        resp.raise_for_status()
        with tempfile.NamedTemporaryFile(suffix=".osm", delete=False) as tf:
            tf.write(resp.content)
            osm_path = Path(tf.name)
        try:
            all_lines.append(gpd.read_file(osm_path, layer="lines"))
            all_polys.append(gpd.read_file(osm_path, layer="multipolygons"))
        finally:
            osm_path.unlink(missing_ok=True)

    lines = pd.concat(all_lines, ignore_index=True).drop_duplicates("osm_id")
    polys = pd.concat(all_polys, ignore_index=True)
    polys["uid"] = polys.apply(
        lambda r: str(r["osm_id"]) if pd.notna(r["osm_id"]) else f"w_{r.get('osm_way_id')}",
        axis=1,
    )
    polys = polys.drop_duplicates("uid")

    bounds_box = box(WORLD_MIN_X, WORLD_MIN_Y, WORLD_MAX_X, WORLD_MAX_Y)
    road_clip_box = box(WORLD_MIN_X - 40.0, WORLD_MIN_Y - 40.0, WORLD_MAX_X + 40.0, WORLD_MAX_Y + 40.0)

    road_width_map = {
        "motorway": 12.0,
        "motorway_link": 7.5,
        "trunk": 11.0,
        "trunk_link": 7.2,
        "primary": 9.8,
        "primary_link": 7.2,
        "secondary": 8.4,
        "secondary_link": 6.4,
        "tertiary": 7.0,
        "tertiary_link": 5.8,
        "residential": 5.8,
        "unclassified": 5.6,
        "service": 4.2,
    }

    roads_out = []
    vehicular_land_lines = []
    elevated_other_bridges = []
    tmb_nb_pts: list[tuple[float, float]] | None = None
    tmb_sb_pts: list[tuple[float, float]] | None = None

    road_rows = lines[lines["highway"].notna()].copy()
    for _, row in road_rows.iterrows():
        hw = str(row["highway"])
        oid = str(row["osm_id"])
        other = row.get("other_tags")
        is_bridge = parse_tag(other, "bridge") is not None
        name = row.get("name")
        name_str = str(name) if isinstance(name, str) and name.strip() else ""
        lgeom = geom_to_local(row.geometry)
        if lgeom is None or lgeom.is_empty:
            continue

        parts = list(lgeom.geoms) if lgeom.geom_type == "MultiLineString" else [lgeom]
        for ls in parts:
            clipped = ls.intersection(road_clip_box)
            if clipped.is_empty:
                continue
            sub_lines = list(clipped.geoms) if clipped.geom_type == "MultiLineString" else [clipped]
            for sl in sub_lines:
                if sl.geom_type != "LineString" or sl.length < 2.0:
                    continue
                pts = [(float(x), float(y)) for x, y in sl.coords]

                # Capture main Third Mainland Bridge carriageways (93855614 northbound, 134222253 southbound)
                if oid == "93855614":
                    if pts[0][1] > pts[-1][1]:
                        pts.reverse()
                    tmb_nb_pts = pts
                    continue
                if oid == "134222253":
                    if pts[0][1] > pts[-1][1]:
                        pts.reverse()
                    tmb_sb_pts = pts
                    continue

                if is_bridge:
                    if hw in road_width_map:
                        elevated_other_bridges.append({
                            "osm_id": oid,
                            "name": name_str or "Bridge Link",
                            "highway": hw,
                            "width": road_width_map[hw],
                            "points_xy": [[round(x, 2), round(y, 2)] for x, y in pts],
                        })
                    continue

                if hw not in road_width_map:
                    continue

                vehicular_land_lines.append(sl)
                width = road_width_map[hw]
                lanes_val = parse_tag(other, "lanes")
                if lanes_val:
                    try:
                        width = max(width, float(lanes_val) * 3.3)
                    except ValueError:
                        pass
                roads_out.append({
                    "name": name_str,
                    "highway": hw,
                    "width": round(width, 2),
                    "points_xy": [[round(x, 2), round(y, 2)] for x, y in pts],
                })

    # Compute smooth master centerline between northbound & southbound Third Mainland Bridge carriageways
    if tmb_nb_pts is None or tmb_sb_pts is None:
        raise RuntimeError("Missing Third Mainland Bridge ways (93855614 / 134222253) from OSM!")

    nb_line = LineString(tmb_nb_pts)
    sb_line = LineString(tmb_sb_pts)
    n_tmb = 96
    tmb_centerline = []
    for k in range(n_tmb + 1):
        t = k / n_tmb
        p_nb = nb_line.interpolate(t * nb_line.length)
        p_sb = sb_line.interpolate(t * sb_line.length)
        cx = 0.5 * (p_nb.x + p_sb.x)
        cy = 0.5 * (p_nb.y + p_sb.y)
        cz = tmb_deck_z(cy)
        tmb_centerline.append([round(cx, 2), round(cy, 2), cz])

    # Build 2 smooth walkable ground-to-deck access ramps connecting Third Mainland Bridge to real neighborhood streets
    # South Ramp: connects Adeniji Adele / Ring Road ground street near (-12.0, -965.0) smoothly up onto TMB south span
    south_tmb_idx = next((i for i, p in enumerate(tmb_centerline) if p[1] >= -1045.0), 8)
    s_top = tmb_centerline[south_tmb_idx]
    s_ramp_pts_xy = [
        (-16.0, -968.0),
        (22.0, -982.0),
        (58.0, -1005.0),
        (s_top[0] - 10.0, s_top[1] - 18.0),
        (s_top[0], s_top[1]),
    ]
    s_ramp_rs = resample_line(s_ramp_pts_xy, step_m=14.0)
    south_ramp = []
    for i, (rx, ry) in enumerate(s_ramp_rs):
        t = i / max(1, len(s_ramp_rs) - 1)
        smooth_t = t * t * (3.0 - 2.0 * t)
        rz = round(0.08 + (s_top[2] - 0.08) * smooth_t, 3)
        south_ramp.append([rx, ry, rz])

    # North Ramp: connects Ebute Metta / Adekunle ground road near (-225.0, 995.0) smoothly up onto TMB north deck
    north_tmb_idx = next((i for i, p in enumerate(tmb_centerline) if p[1] >= 1060.0), len(tmb_centerline) - 15)
    n_top = tmb_centerline[north_tmb_idx]
    n_ramp_pts_xy = [
        (-225.0, 1008.0),
        (-135.0, 1020.0),
        (-45.0, 1032.0),
        (55.0, 1044.0),
        (n_top[0] - 8.0, n_top[1] - 6.0),
        (n_top[0], n_top[1]),
    ]
    n_ramp_rs = resample_line(n_ramp_pts_xy, step_m=16.0)
    north_ramp = []
    for i, (rx, ry) in enumerate(n_ramp_rs):
        t = i / max(1, len(n_ramp_rs) - 1)
        smooth_t = t * t * (3.0 - 2.0 * t)
        rz = round(0.08 + (n_top[2] - 0.08) * smooth_t, 3)
        north_ramp.append([rx, ry, rz])

    # Extract raw building polygons first so we can keep road-adjacent land continuous while leaving lagoon/stilt water intact
    bldg_rows = polys[polys["building"].notna()].copy()
    raw_bldgs = []
    for idx, row in bldg_rows.iterrows():
        lgeom = geom_to_local(row.geometry)
        if lgeom is None or lgeom.is_empty:
            continue
        other = row.get("other_tags")
        b_tag = str(row.get("building") or "yes")
        amenity_tag = str(row.get("amenity") or "")
        religion_tag = parse_tag(other, "religion") or ""
        raw_h = parse_tag(other, "height")
        raw_lvl = parse_tag(other, "building:levels")
        name = row.get("name")
        name_str = str(name) if isinstance(name, str) and name.strip() else ""

        for poly in extract_polys(lgeom):
            c = poly.centroid
            if not bounds_box.contains(c):
                continue
            if poly.area < 12.0 or poly.area > 35_000.0:
                continue
            raw_bldgs.append((idx, poly, c, b_tag, amenity_tag, religion_tag, raw_h, raw_lvl, name_str))

    # Reconstruct Solid Land vs Lagos Lagoon + Makoko Stilt Zone
    road_union_core = unary_union([ls.buffer(34.0) for ls in vehicular_land_lines]) if vehicular_land_lines else Polygon()
    road_tree = STRtree(vehicular_land_lines) if vehicular_land_lines else None

    land_bldg_buffers = []
    for _, poly, c, *_ in raw_bldgs:
        # Buildings close to mapped mainland/island streets anchor solid urbanized blocks;
        # Buildings far out past streets (e.g. Makoko lagoon stilt village!) stay over water!
        near_road = False
        if road_tree is not None:
            for hit in road_tree.query(c.buffer(48.0)):
                if vehicular_land_lines[hit].distance(c) <= 46.0:
                    near_road = True
                    break
        if near_road:
            land_bldg_buffers.append(poly.buffer(16.0))

    land_raw = unary_union([road_union_core] + land_bldg_buffers)
    land_raw = land_raw.buffer(22.0).buffer(-18.0).intersection(bounds_box).simplify(2.5)
    land_polys = [p for p in extract_polys(land_raw) if p.area >= 1800.0]
    land_union = unary_union(land_polys) if land_polys else Polygon()

    water_raw = bounds_box.difference(land_union).simplify(2.5)
    water_polys = [p for p in extract_polys(water_raw) if p.area >= 600.0]
    # Recompute exact complementary land so there are no gaps or speckles
    water_clean = unary_union(water_polys) if water_polys else Polygon()
    land_polys = [p for p in extract_polys(bounds_box.difference(water_clean)) if p.area >= 1200.0]
    land_union = unary_union(land_polys)

    # Classify every real building into authentic Nigerian archetypes
    bldg_geoms_all = [item[1] for item in raw_bldgs]
    bldg_tree = STRtree(bldg_geoms_all) if bldg_geoms_all else None
    tmb_line_xy = LineString([(p[0], p[1]) for p in tmb_centerline])

    buildings_out = []
    archetype_counts: dict[str, int] = {}

    palette_walls = ["cream", "peach", "ochre", "sandstone", "warm_white"]
    palette_roofs = ["burgundy", "forest_green", "charcoal", "chocolate"]

    for seq_i, (idx, poly, c, b_tag, amenity_tag, religion_tag, raw_h, raw_lvl, name_str) in enumerate(raw_bldgs):
        # Skip buildings intersecting the elevated Third Mainland Bridge deck footprint unless far below deck
        if tmb_line_xy.distance(c) < 11.5:
            continue

        footprint = [[round(x, 2), round(y, 2)] for x, y in list(poly.exterior.coords)[:-1]]
        if len(footprint) < 3:
            continue

        on_land = land_union.contains(c)
        dist_water = water_clean.distance(c) if not water_clean.is_empty else 999.0
        area = poly.area

        is_mosque = (
            religion_tag == "muslim"
            or b_tag == "mosque"
            or ("mosque" in name_str.lower())
        )
        # Guarantee two authentic neighborhood mosques in Lagos Island and Ebute Metta
        if not is_mosque and amenity_tag == "place_of_worship" and 180.0 <= area <= 1200.0:
            is_mosque = True

        # Parse explicit OSM height / levels
        explicit_h = None
        if raw_h:
            try:
                explicit_h = max(3.6, min(42.0, float(re.sub(r"[^0-9.]", "", raw_h.split()[0]))))
            except (ValueError, IndexError):
                pass
        elif raw_lvl:
            try:
                explicit_h = max(3.6, min(42.0, float(raw_lvl) * 3.3))
            except ValueError:
                pass

        if not on_land or (c.y > 100.0 and dist_water < 42.0 and area < 240.0):
            archetype = "makoko_stilt"
            height = round(2.55 + (seq_i % 3) * 0.35, 2)
            wall_tone = "timber"
            roof_tone = "rust"
            roof_style = "gable"
            has_wall = False
            has_tank = False
        elif is_mosque:
            archetype = "ng_mosque"
            height = round(explicit_h or (9.5 + (seq_i % 2) * 2.5), 2)
            wall_tone = "warm_white"
            roof_tone = "forest_green"
            roof_style = "dome_flat"
            has_wall = False
            has_tank = False
        elif (c.y < -880.0 and area >= 260.0) or (explicit_h and explicit_h >= 13.0) or b_tag in ("commercial", "retail", "office", "school") or area >= 420.0:
            archetype = "ng_commercial_plaza"
            height = round(explicit_h or (10.5 + (seq_i % 4) * 3.2), 2)
            wall_tone = "commercial"
            roof_tone = "charcoal"
            roof_style = "flat_parapet"
            has_wall = False
            has_tank = area < 900.0
        elif (115.0 <= area < 340.0 and ((seq_i % 5) in (0, 1, 2) or c.y < -880.0)):
            archetype = "ng_tenement"
            stories = 2 if (seq_i % 3 != 0) else 3
            height = round(explicit_h or (stories * 3.3 + 0.5), 2)
            wall_tone = "ochre" if (seq_i % 2 == 0) else "peach"
            roof_tone = "rust" if (seq_i % 3 == 0) else palette_roofs[seq_i % len(palette_roofs)]
            roof_style = "hip"
            has_wall = False
            has_tank = True
        elif area >= 150.0 and (seq_i % 2 == 0):
            archetype = "ng_compound_duplex"
            height = round(explicit_h or (6.8 + (seq_i % 2) * 0.4), 2)
            wall_tone = palette_walls[seq_i % len(palette_walls)]
            roof_tone = palette_roofs[seq_i % len(palette_roofs)]
            roof_style = "hip"
            has_wall = area < 420.0
            has_tank = True
        else:
            archetype = "ng_bungalow"
            height = round(explicit_h or (3.9 + (seq_i % 3) * 0.25), 2)
            wall_tone = palette_walls[seq_i % len(palette_walls)]
            roof_tone = palette_roofs[(seq_i + 1) % len(palette_roofs)]
            roof_style = "hip" if area >= 70.0 else "gable"
            has_wall = area >= 65.0 and (seq_i % 2 == 0)
            has_tank = area >= 70.0

        # Check clearance for perimeter compound wall so fences stay clear of roads
        if has_wall and road_tree is not None:
            for hit in road_tree.query(poly.buffer(2.2)):
                if vehicular_land_lines[hit].distance(poly) < 2.2:
                    has_wall = False
                    break

        archetype_counts[archetype] = archetype_counts.get(archetype, 0) + 1
        buildings_out.append({
            "name": name_str,
            "archetype": archetype,
            "height": height,
            "wall_tone": wall_tone,
            "roof_tone": roof_tone,
            "roof_style": roof_style,
            "has_wall": has_wall,
            "has_tank": has_tank,
            "area": round(area, 1),
            "footprint_xy": footprint,
        })

    # Convert to Godot-space (gx = bx, gz = -by) for minimap & runtime landmarks
    def to_gz(pts_xy):
        return [[round(p[0], 1), round(-p[1], 1)] for p in pts_xy]

    minimap_roads = []
    labels = []
    seen_labels = set()
    for r in roads_out:
        pts_gz = to_gz(r["points_xy"])
        hw = r["highway"]
        tier = 2 if hw in ("motorway", "trunk", "primary", "primary_link", "motorway_link", "trunk_link") else (
            1 if hw in ("secondary", "secondary_link", "tertiary", "tertiary_link") else 0
        )
        minimap_roads.append({"tier": tier, "pts": pts_gz, "name": r["name"]})
        nm = r["name"].strip()
        if nm and nm not in seen_labels and len(pts_gz) >= 2:
            mid = pts_gz[len(pts_gz) // 2]
            labels.append({"name": nm, "gx": mid[0], "gz": mid[1], "tier": tier})
            seen_labels.add(nm)

    # Curated Spawn (Third Mainland Bridge southbound lane overlooking Lagoon + Makoko/Island)
    # Station ~50 (near by ~ -110m over open Lagos Lagoon looking NNE toward Makoko & Adekunle)
    def bridge_spawn_at(idx: int) -> dict:
        p0 = tmb_centerline[idx]
        p1 = tmb_centerline[min(len(tmb_centerline) - 1, idx + 1)]
        dx = p1[0] - p0[0]
        dy = p1[1] - p0[1]
        dlen = max(1e-5, math.hypot(dx, dy))
        tx, ty = dx / dlen, dy / dlen
        nx, ny = -ty, tx
        sx = p0[0] + nx * 6.2
        sy = p0[1] + ny * 6.2
        return {
            "gx": round(sx, 2),
            "gy": round(p0[2] + 0.12, 2),
            "gz": round(-sy, 2),
            "dir_gx": round(tx, 3),
            "dir_gz": round(-ty, 3),
        }

    spawn_bridge = bridge_spawn_at(50)

    # Pick exact verified road points for street Fast-Travel destinations & Roadside Kiosks
    def find_road_spot(target_xy: tuple[float, float], prefer_name: str = "") -> tuple[float, float, float, float, float]:
        best_d = 1e9
        best_pt = target_xy
        best_dir = (0.0, 1.0)
        best_w = 6.0
        tp = Point(target_xy)
        for r in roads_out:
            if prefer_name and prefer_name.lower() not in r["name"].lower():
                continue
            pts = r["points_xy"]
            for i in range(len(pts) - 1):
                mx = 0.5 * (pts[i][0] + pts[i + 1][0])
                my = 0.5 * (pts[i][1] + pts[i + 1][1])
                d = math.hypot(mx - tp.x, my - tp.y)
                if d < best_d:
                    best_d = d
                    best_pt = (mx, my)
                    dx = pts[i + 1][0] - pts[i][0]
                    dy = pts[i + 1][1] - pts[i][1]
                    l = max(1e-5, math.hypot(dx, dy))
                    best_dir = (dx / l, dy / l)
                    best_w = float(r["width"])
        return best_pt[0], best_pt[1], best_dir[0], best_dir[1], best_w

    eb_x, eb_y, eb_dx, eb_dy, eb_w = find_road_spot((-420.0, 1140.0))
    is_x, is_y, is_dx, is_dy, is_w = find_road_spot((-220.0, -1160.0), "Adeniji")
    mk_x, mk_y, mk_dx, mk_dy, mk_w = find_road_spot((-175.0, 960.0))
    hm_x, hm_y, hm_dx, hm_dy, hm_w = find_road_spot((-882.0, 1260.0), "Herbert")

    fast_travel = [
        {
            "id": "tmb",
            "label": "3RD MAINLAND BRIDGE",
            "gx": spawn_bridge["gx"],
            "gy": spawn_bridge["gy"],
            "gz": spawn_bridge["gz"],
            "dir_gx": spawn_bridge["dir_gx"],
            "dir_gz": round(spawn_bridge["dir_gz"], 3),
        },
        {
            "id": "ebute",
            "label": "EBUTE METTA HOUSES",
            "gx": round(eb_x, 2),
            "gy": 0.25,
            "gz": round(-eb_y, 2),
            "dir_gx": round(eb_dx, 3),
            "dir_gz": round(-eb_dy, 3),
        },
        {
            "id": "makoko",
            "label": "MAKOKO WATERFRONT",
            "gx": round(mk_x, 2),
            "gy": 0.25,
            "gz": round(-mk_y, 2),
            "dir_gx": 0.85,
            "dir_gz": 0.52,
        },
        {
            "id": "island",
            "label": "ADENIJI ADELE (ISLAND)",
            "gx": round(is_x, 2),
            "gy": 0.25,
            "gz": round(-is_y, 2),
            "dir_gx": round(is_dx, 3),
            "dir_gz": round(-is_dy, 3),
        },
    ]

    # Interactive Roadside Kiosks placed cleanly off road asphalt onto pavement shoulder
    road_buf_union = unary_union([ls.buffer(3.2) for ls in vehicular_land_lines]) if vehicular_land_lines else Polygon()

    def shoulder_kiosk(rx: float, ry: float, rdx: float, rdy: float, rw: float) -> tuple[float, float]:
        nx, ny = -rdy, rdx
        for side in (1.0, -1.0):
            for offset in (rw * 0.5 + 1.9, rw * 0.5 + 3.0):
                kx = rx + nx * side * offset
                ky = ry + ny * side * offset
                pt = Point(kx, ky)
                in_b = any(p.buffer(1.1).contains(pt) for p in bldg_geoms_all) if bldg_geoms_all else False
                if land_union.contains(pt) and not road_buf_union.contains(pt) and not in_b:
                    return kx, ky
        return rx + nx * (rw * 0.5 + 2.2), ry + ny * (rw * 0.5 + 2.2)

    kiosks = []
    for kname, (rx, ry, rdx, rdy, rw) in [
        ("Mama Tolu Gala & Zobo", (is_x, is_y, is_dx, is_dy, is_w)),
        ("Ebute Metta Cold Drinks", (eb_x, eb_y, eb_dx, eb_dy, eb_w)),
        ("Makoko Boat & Snacks", (mk_x, mk_y, mk_dx, mk_dy, mk_w)),
        ("Herbert Macaulay Mart", (hm_x, hm_y, hm_dx, hm_dy, hm_w)),
    ]:
        kx, ky = shoulder_kiosk(rx, ry, rdx, rdy, rw)
        kiosks.append({"name": kname, "gx": round(kx, 1), "gy": 0.08, "gz": round(-ky, 1)})

    # Canoe spawn coordinates in open water near Makoko waterfront & beside Third Mainland Bridge piers
    canoe_spawns = []
    for i, wp in enumerate(water_polys):
        # Sample water points near Makoko stilt edge & bridge central lagoon
        for cx, cy in [
            (-55.0, 620.0), (-20.0, 740.0), (15.0, 820.0), (-95.0, 380.0),
            (-130.0, 210.0), (-110.0, 45.0), (-145.0, -140.0), (-95.0, -320.0),
            (40.0, 460.0), (120.0, 280.0), (95.0, -80.0), (160.0, -420.0),
            (-305.0, 140.0), (-260.0, -280.0), (-55.0, 910.0), (-15.0, 1020.0),
            (185.0, 610.0), (240.0, 150.0), (-360.0, -520.0), (-40.0, -680.0),
        ]:
            if wp.contains(Point(cx, cy)):
                canoe_spawns.append({"gx": cx, "gz": -cy, "yaw": round((i * 1.1 + cx * 0.03) % (2.0 * math.pi), 2)})
        if len(canoe_spawns) >= 22:
            break

    districts = [
        {"name": "EBUTE METTA", "gx": -520.0, "gz": -1150.0},
        {"name": "MAKOKO WATERFRONT", "gx": -120.0, "gz": -890.0},
        {"name": "ADEKUNLE", "gx": 180.0, "gz": -1250.0},
        {"name": "LAGOS LAGOON", "gx": 320.0, "gz": 0.0},
        {"name": "THIRD MAINLAND BRIDGE", "gx": -240.0, "gz": 80.0},
        {"name": "OKO-BABA", "gx": -650.0, "gz": -520.0},
        {"name": "ADENIJI ADELE", "gx": 180.0, "gz": 1220.0},
        {"name": "LAGOS ISLAND", "gx": -460.0, "gz": 1340.0},
    ]

    full_payload = {
        "center": {"lat": CENTER_LAT, "lon": CENTER_LON},
        "bounds_m": [WORLD_MIN_X, WORLD_MIN_Y, WORLD_MAX_X, WORLD_MAX_Y],
        "bridge_centerline_xyz": tmb_centerline,
        "bridge_ramps_xyz": [south_ramp, north_ramp],
        "other_bridges": elevated_other_bridges,
        "land_polygons": [poly_to_rings(p) for p in land_polys],
        "water_polygons": [poly_to_rings(p) for p in water_polys],
        "roads": roads_out,
        "buildings": buildings_out,
        "spawn": spawn_bridge,
        "fast_travel": fast_travel,
        "kiosks": kiosks,
        "canoe_spawns": canoe_spawns,
        "labels": labels[:80],
    }
    OUT_FULL.write_text(json.dumps(full_payload))

    minimap_payload = {
        "bounds_gx": [WORLD_MIN_X, -WORLD_MAX_Y, WORLD_MAX_X, -WORLD_MIN_Y],
        "spawn": spawn_bridge,
        "bridge": {
            "name": "Third Mainland Bridge",
            "pts": [[p[0], -p[1]] for p in tmb_centerline],
            "pts_xyz": [[p[0], p[2], -p[1]] for p in tmb_centerline],
            "ramps": [[[p[0], -p[1]] for p in r] for r in (south_ramp, north_ramp)],
        },
        "water_polys": [[[round(x, 1), round(-y, 1)] for x, y in list(p.exterior.coords)[:-1]] for p in water_polys],
        "land_polys": [[[round(x, 1), round(-y, 1)] for x, y in list(p.exterior.coords)[:-1]] for p in land_polys],
        "roads": minimap_roads,
        "labels": labels[:75],
        "districts": districts,
        "fast_travel": fast_travel,
        "kiosks": kiosks,
        "canoe_spawns": canoe_spawns,
    }
    OUT_MINIMAP_DATA.write_text(json.dumps(minimap_payload))
    OUT_MINIMAP_GAME.write_text(json.dumps(minimap_payload))

    print(
        f"Saved {OUT_FULL.name}: {len(buildings_out)} classified buildings {archetype_counts}, "
        f"{len(roads_out)} roads, {len(tmb_centerline)} TMB stations, "
        f"{len(canoe_spawns)} canoe spawns, {len(water_polys)} water polys, {len(land_polys)} land polys."
    )


if __name__ == "__main__":
    main()
