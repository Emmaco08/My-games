#!/usr/bin/env python3
"""Fetch a real-world Lagos OpenStreetMap sample (roads + buildings) around Lekki-Ikoyi Link Bridge."""

import math
import re
import tempfile
from pathlib import Path

import geopandas as gpd
import osmnx as ox
import pandas as pd
import requests

CENTER_LAT = 6.4458
CENTER_LON = 3.4652
RADIUS_M = 400


def parse_hstore_tag(other_tags: object, key: str) -> str | None:
    if not isinstance(other_tags, str) or not other_tags:
        return None
    m = re.search(rf'"{re.escape(key)}"=>"([^"]*)"', other_tags)
    return m.group(1) if m else None


def fetch_via_overpass() -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    ox.settings.use_cache = True
    ox.settings.timeout = 15
    ox.settings.requests_kwargs = {"timeout": 15}

    roads_gdf = ox.features_from_point((CENTER_LAT, CENTER_LON), tags={"highway": True}, dist=RADIUS_M)
    roads_gdf = roads_gdf[roads_gdf.geometry.geom_type.isin(["LineString", "MultiLineString"])].copy()
    roads_gdf["feature_kind"] = "road"

    buildings_gdf = ox.features_from_point((CENTER_LAT, CENTER_LON), tags={"building": True}, dist=RADIUS_M)
    buildings_gdf = buildings_gdf[buildings_gdf.geometry.geom_type.isin(["Polygon", "MultiPolygon"])].copy()
    buildings_gdf["feature_kind"] = "building"
    return roads_gdf, buildings_gdf


def fetch_via_osm_api() -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    dlat = RADIUS_M / 111_320.0
    dlon = RADIUS_M / (111_320.0 * math.cos(math.radians(CENTER_LAT)))
    bbox = f"{CENTER_LON - dlon:.6f},{CENTER_LAT - dlat:.6f},{CENTER_LON + dlon:.6f},{CENTER_LAT + dlat:.6f}"
    url = f"https://api.openstreetmap.org/api/0.6/map?bbox={bbox}"
    print(f"Downloading OSM XML from {url} ...")
    resp = requests.get(url, timeout=30, headers={"User-Agent": "MyGames-Lagos-Pipeline/1.0"})
    resp.raise_for_status()

    with tempfile.NamedTemporaryFile(suffix=".osm", delete=False) as tmp:
        tmp.write(resp.content)
        osm_path = Path(tmp.name)

    try:
        lines = gpd.read_file(osm_path, layer="lines")
        roads = lines[lines["highway"].notna()].copy()
        roads["feature_kind"] = "road"
        for tag in ("lanes", "bridge", "surface"):
            roads[tag] = roads["other_tags"].apply(lambda s: parse_hstore_tag(s, tag))

        polys = gpd.read_file(osm_path, layer="multipolygons")
        buildings = polys[polys["building"].notna()].copy()
        buildings["feature_kind"] = "building"
        for tag in ("building:levels", "height"):
            buildings[tag] = buildings["other_tags"].apply(lambda s: parse_hstore_tag(s, tag))

        # Validate road graph construction via osmnx from the downloaded XML
        graph = ox.graph_from_xml(osm_path, bidirectional=False, simplify=True)
        print(f"OSMnx graph validated from XML: {len(graph.nodes)} nodes, {len(graph.edges)} edges")
        return roads, buildings
    finally:
        osm_path.unlink(missing_ok=True)


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    out_dir = repo_root / "data" / "lagos"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "lekki_ikoyi_sample.geojson"

    print(f"Fetching Lagos OSM data around ({CENTER_LAT}, {CENTER_LON}), radius={RADIUS_M}m...")
    try:
        roads_gdf, buildings_gdf = fetch_via_osm_api()
    except Exception as exc:
        print(f"Direct OSM API fetch failed ({exc}), trying Overpass via osmnx...")
        roads_gdf, buildings_gdf = fetch_via_overpass()

    keep_cols = [
        "feature_kind",
        "name",
        "highway",
        "building",
        "building:levels",
        "height",
        "lanes",
        "bridge",
        "surface",
        "geometry",
    ]
    roads_clean = roads_gdf[[c for c in keep_cols if c in roads_gdf.columns]].copy()
    buildings_clean = buildings_gdf[[c for c in keep_cols if c in buildings_gdf.columns]].copy()

    combined = gpd.GeoDataFrame(
        pd.concat([roads_clean, buildings_clean], ignore_index=True),
        crs="EPSG:4326",
    )

    for col in combined.columns:
        if col != "geometry":
            combined[col] = combined[col].apply(
                lambda v: None if pd.isna(v) else (str(v) if not isinstance(v, (str, int, float, bool)) else v)
            )

    combined.to_file(out_path, driver="GeoJSON")
    print(f"Saved GeoJSON: {out_path}")
    print(f"Lagos sample counts -> roads: {len(roads_clean)}, buildings: {len(buildings_clean)}, total features: {len(combined)}")


if __name__ == "__main__":
    main()
