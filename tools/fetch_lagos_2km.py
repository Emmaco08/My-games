#!/usr/bin/env python3
"""Fetch real 2km x 2km Lagos (Victoria Island, Ikoyi & Lekki-Ikoyi Link Bridge) OSM data."""

from __future__ import annotations

import json
import math
import re
import tempfile
from pathlib import Path

import geopandas as gpd
import requests
from shapely.geometry import LineString, MultiLineString, MultiPolygon, Polygon, box
from shapely.ops import unary_union

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_FULL = REPO_ROOT / "data" / "lagos" / "vi_lekki_ikoyi_2km.json"
OUT_MINIMAP_DATA = REPO_ROOT / "data" / "lagos" / "minimap_data.json"
OUT_MINIMAP_GAME = REPO_ROOT / "game" / "assets" / "data" / "minimap_data.json"

CENTER_LAT = 6.4480
CENTER_LON = 3.4545
M_PER_DEG_LAT = 110_574.0
M_PER_DEG_LON = 111_320.0 * math.cos(math.radians(CENTER_LAT))  # ~110616.0
BBOX = (3.4455, 6.4390, 3.4635, 6.4570)  # minlon, minlat, maxlon, maxlat (~2km x 2km)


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


def poly_to_rings(poly: Polygon) -> list[list[list[float]]]:
    rings = [[[round(x, 2), round(y, 2)] for x, y in list(poly.exterior.coords)[:-1]]]
    for interior in poly.interiors:
        pts = [[round(x, 2), round(y, 2)] for x, y in list(interior.coords)[:-1]]
        if len(pts) >= 3:
            rings.append(pts)
    return rings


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


def main() -> None:
    bbox_str = f"{BBOX[0]:.4f},{BBOX[1]:.4f},{BBOX[2]:.4f},{BBOX[3]:.4f}"
    url = f"https://api.openstreetmap.org/api/0.6/map?bbox={bbox_str}"
    print(f"Fetching 2km x 2km Lagos OSM data from {url} ...")
    resp = requests.get(url, timeout=60, headers={"User-Agent": "MyGames-Lagos-Phase1/1.0"})
    resp.raise_for_status()

    with tempfile.NamedTemporaryFile(suffix=".osm", delete=False) as tmp:
        tmp.write(resp.content)
        osm_path = Path(tmp.name)

    try:
        lines = gpd.read_file(osm_path, layer="lines")
        polys = gpd.read_file(osm_path, layer="multipolygons")
    finally:
        osm_path.unlink(missing_ok=True)

    bounds_box = box(-1050.0, -1050.0, 1050.0, 1050.0)

    # 1. Roads & Bridge ways
    road_rows = lines[lines["highway"].notna()].copy()
    roads_out = []
    bridge_ways_out = []
    non_bridge_geoms = []

    road_width_map = {
        "motorway": 12.0,
        "trunk": 11.0,
        "primary": 9.5,
        "primary_link": 7.5,
        "secondary": 8.0,
        "secondary_link": 6.5,
        "tertiary": 7.0,
        "tertiary_link": 6.0,
        "residential": 5.6,
        "unclassified": 5.4,
        "service": 4.2,
    }

    for _, row in road_rows.iterrows():
        hw = str(row["highway"])
        other = row.get("other_tags")
        is_bridge = parse_tag(other, "bridge") is not None
        name = row.get("name")
        name_str = str(name) if isinstance(name, str) and name.strip() else ""
        lgeom = geom_to_local(row.geometry)
        if lgeom is None or lgeom.is_empty:
            continue

        line_parts = list(lgeom.geoms) if lgeom.geom_type == "MultiLineString" else [lgeom]
        for ls in line_parts:
            if is_bridge:
                pts = [[round(x, 2), round(y, 2)] for x, y in ls.coords]
                if pts[0][0] > pts[-1][0]:
                    pts.reverse()
                bridge_ways_out.append({
                    "name": name_str or "Lekki - Ikoyi Link Bridge",
                    "highway": hw,
                    "points_xy": pts,
                })
                continue

            if hw not in road_width_map:
                continue
            clipped = ls.intersection(bounds_box)
            if clipped.is_empty:
                continue
            sub_lines = list(clipped.geoms) if clipped.geom_type == "MultiLineString" else [clipped]
            for sl in sub_lines:
                if sl.geom_type != "LineString" or sl.length < 2.0:
                    continue
                non_bridge_geoms.append(sl)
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
                    "points_xy": [[round(x, 2), round(y, 2)] for x, y in sl.coords],
                })

    # 2. Buildings
    bldg_rows = polys[polys["building"].notna()].copy()
    buildings_out = []
    bldg_geoms = []
    for idx, row in bldg_rows.iterrows():
        lgeom = geom_to_local(row.geometry)
        if lgeom is None or lgeom.is_empty:
            continue
        other = row.get("other_tags")
        raw_h = parse_tag(other, "height")
        raw_lvl = parse_tag(other, "building:levels")
        b_tag = str(row.get("building") or "yes")
        name = row.get("name")
        name_str = str(name) if isinstance(name, str) and name.strip() else ""

        for poly in extract_polys(lgeom):
            c = poly.centroid
            if not bounds_box.contains(c):
                continue
            if poly.area < 12.0 or poly.area > 35_000.0:
                continue
            bldg_geoms.append(poly)
            height = 7.5 + (idx % 4) * 3.2
            if raw_h:
                try:
                    height = max(4.0, min(95.0, float(re.sub(r"[^0-9.]", "", raw_h.split()[0]))))
                except (ValueError, IndexError):
                    pass
            elif raw_lvl:
                try:
                    height = max(4.0, min(95.0, float(raw_lvl) * 3.4))
                except ValueError:
                    pass
            elif b_tag in ("commercial", "office", "apartments", "hotel"):
                height = 18.0 + (idx % 5) * 4.5
            elif poly.area > 900.0:
                height = 14.0 + (idx % 4) * 3.5

            style = "glass" if (height >= 17.5 or b_tag in ("commercial", "office")) else "res"
            footprint = [[round(x, 2), round(y, 2)] for x, y in list(poly.exterior.coords)[:-1]]
            if len(footprint) >= 3:
                buildings_out.append({
                    "name": name_str,
                    "height": round(height, 2),
                    "style": style,
                    "footprint_xy": footprint,
                })

    # 3. Reconstruct Five Cowries Creek water polygon & land polygon
    creek_lines = lines[
        lines["waterway"].eq("river")
        | lines["osm_id"].astype(str).eq("129586395")
        | lines["name"].fillna("").str.contains("Five Cowries", case=False)
    ]
    creek_geoms = []
    for _, row in creek_lines.iterrows():
        lg = geom_to_local(row.geometry)
        if lg is not None and not lg.is_empty:
            creek_geoms.append(lg)

    if creek_geoms:
        creek_raw = unary_union(creek_geoms).buffer(255.0).intersection(bounds_box)
    else:
        # Safe fallback channel along y ~ 0 if river way absent
        creek_raw = LineString([(-1050.0, -50.0), (1050.0, 220.0)]).buffer(230.0)

    protect_parts = [g.buffer(18.0) for g in non_bridge_geoms] + [g.buffer(12.0) for g in bldg_geoms]
    land_protect = unary_union(protect_parts) if protect_parts else Polygon()
    water_raw = creek_raw.difference(land_protect).intersection(bounds_box).simplify(2.0)

    # Filter tiny disconnected water pockets and clean tiny isolated land specks
    water_polys = [p for p in extract_polys(water_raw) if p.area >= 1500.0]
    water_clean = unary_union(water_polys) if water_polys else Polygon()
    land_raw = bounds_box.difference(water_clean).simplify(2.0)
    land_polys = [p for p in extract_polys(land_raw) if p.area >= 400.0]

    # Recompute clean water as difference from kept land so land/water are exact complements inside bounds_box
    land_union = unary_union(land_polys) if land_polys else bounds_box
    water_final_geom = bounds_box.difference(land_union)
    water_polys = [p for p in extract_polys(water_final_geom) if p.area >= 400.0]

    # 4. Determine primary bridge centerline & West (Ikoyi) spawn point
    primary_bridges = [b for b in bridge_ways_out if b["highway"] == "primary"]
    if primary_bridges:
        # Average the twin carriageways or use the first sorted West->East
        pts0 = primary_bridges[0]["points_xy"]
        if len(primary_bridges) >= 2:
            # Interpolate centerline between twin decks by resampled t
            ls0 = LineString(primary_bridges[0]["points_xy"])
            ls1 = LineString(primary_bridges[1]["points_xy"])
            samples = 40
            center_pts = []
            for i in range(samples + 1):
                t = i / samples
                p0 = ls0.interpolate(t, normalized=True)
                p1 = ls1.interpolate(t, normalized=True)
                center_pts.append([round((p0.x + p1.x) * 0.5, 2), round((p0.y + p1.y) * 0.5, 2)])
        else:
            center_pts = pts0
    else:
        center_pts = [[-520.0, -55.0], [650.0, 275.0]]

    # Spawn slightly west of bridge deck start on solid Ikoyi approach road
    p_start = center_pts[0]
    p_next = center_pts[min(3, len(center_pts) - 1)]
    dx = p_next[0] - p_start[0]
    dy = p_next[1] - p_start[1]
    dlen = max(1.0, math.hypot(dx, dy))
    ux, uy = dx / dlen, dy / dlen
    spawn_east = round(p_start[0] - ux * 10.0, 2)
    spawn_north = round(p_start[1] - uy * 10.0, 2)

    full_payload = {
        "center_lat": CENTER_LAT,
        "center_lon": CENTER_LON,
        "bounds_m": [-1000.0, -1000.0, 1000.0, 1000.0],
        "land_polygons": [poly_to_rings(p) for p in land_polys],
        "water_polygons": [poly_to_rings(p) for p in water_polys],
        "bridge_centerline_xy": center_pts,
        "bridge_ways": bridge_ways_out,
        "roads": roads_out,
        "buildings": buildings_out,
    }

    OUT_FULL.parent.mkdir(parents=True, exist_ok=True)
    OUT_FULL.write_text(json.dumps(full_payload))

    # 5. Minimap & HUD payload in Godot (gx, gz) coords: gx = east_m, gz = -north_m
    def xy_to_xz(pt: list[float]) -> list[float]:
        return [round(pt[0], 1), round(-pt[1], 1)]

    minimap_roads = []
    seen_labels: dict[str, tuple[float, float]] = {}
    for r in roads_out:
        tier = 2 if r["highway"] in ("primary", "motorway", "trunk") else (1 if r["highway"] in ("secondary", "tertiary") else 0)
        minimap_roads.append({
            "name": r["name"],
            "tier": tier,
            "pts": [xy_to_xz(p) for p in r["points_xy"]],
        })
        if r["name"] and r["name"] not in seen_labels and len(r["points_xy"]) >= 2:
            mid = r["points_xy"][len(r["points_xy"]) // 2]
            seen_labels[r["name"]] = (round(mid[0], 1), round(-mid[1], 1))

    bridge_xz = [xy_to_xz(p) for p in center_pts]
    water_xz = [[xy_to_xz(p) for p in poly_to_rings(wp)[0]] for wp in water_polys]
    street_labels = [{"name": k, "gx": v[0], "gz": v[1]} for k, v in seen_labels.items()]

    minimap_payload = {
        "spawn": {
            "gx": spawn_east,
            "gy": 1.2,
            "gz": -spawn_north,
            "dir_gx": round(ux, 4),
            "dir_gz": round(-uy, 4),
        },
        "bridge": {
            "name": "Lekki-Ikoyi Link Bridge",
            "pts": bridge_xz,
        },
        "water_polys": water_xz,
        "roads": minimap_roads,
        "labels": street_labels,
    }

    minimap_json = json.dumps(minimap_payload)
    OUT_MINIMAP_DATA.write_text(minimap_json)
    OUT_MINIMAP_GAME.parent.mkdir(parents=True, exist_ok=True)
    OUT_MINIMAP_GAME.write_text(minimap_json)

    print(f"Saved {OUT_FULL} ({OUT_FULL.stat().st_size // 1024} KB)")
    print(f"Saved {OUT_MINIMAP_GAME} ({OUT_MINIMAP_GAME.stat().st_size // 1024} KB)")
    print(
        f"2km Lagos stats -> land_polys: {len(land_polys)}, water_polys: {len(water_polys)}, "
        f"roads: {len(roads_out)}, bridge_ways: {len(bridge_ways_out)}, buildings: {len(buildings_out)}, "
        f"bridge_len_m: {round(LineString(center_pts).length, 1)}"
    )
    print(f"Spawn (Godot XZ): ({spawn_east}, {-spawn_north}) dir=({ux:.3f}, {-uy:.3f})")


if __name__ == "__main__":
    main()
