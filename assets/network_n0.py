"""Export the shared road network N0 (plan 3B.9) to data/network/.

Region and download follow Team 6 step 6 (src/team6/mang_duong.py): GHSL FUA + 2 km
intersected with the convex hull of the city's AADT stations + 5 km, osmnx
network_type="drive", simplify=True. Edge betweenness uses k=50 sampled sources,
seed 42, weighted by travel time only.

    python -m assets.network_n0 --input harmonized_traffic_data/traffic_clean.parquet \
        --cities Vienna Zurich Hamburg Oslo --output data/network

Exit codes: 0 success, 10 no requested city has stations (reason on stdout), other = error.
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from shapely.geometry import Point

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from team6 import mang_duong  # noqa: E402

EXIT_SKIPPED = 10
EXTRA_WAY_TAGS = ["lanes:forward", "lanes:backward", "junction", "bridge", "tunnel"]
EXTRA_NODE_TAGS = ["highway"]
EDGE_COLUMNS = ["edge_id", "u", "v", "key", "osm_type", "length_m", "lanes", "lanes_forward",
                "lanes_backward", "oneway", "maxspeed", "junction", "bridge", "tunnel", "bearing",
                "betweenness_pct", "geometry", "network_date"]
NODE_COLUMNS = ["node_id", "lon", "lat", "highway", "street_count", "network_date"]
META_KEY = b"n0_meta"
MPH = 1.609344


def stations(path: Path) -> pd.DataFrame:
    """One row per station with a valid observed AADT label (the stations Team 6 used)."""
    cols = ["city", "country", "location_id", "lon", "lat", "metric_type", "data_kind", "ml_label_ok"]
    df = pd.read_parquet(path, columns=cols)
    keep = df["ml_label_ok"].fillna(False) & (df["metric_type"] == "AADT") & (df["data_kind"] == "observed")
    df = df.loc[keep].dropna(subset=["lon", "lat"])
    return df.drop_duplicates(["city", "location_id"])[["city", "country", "location_id", "lon", "lat"]]


def _first(value):
    if isinstance(value, str) and value.startswith("["):  # list saved as text by save_graphml
        try:
            value = ast.literal_eval(value)
        except (ValueError, SyntaxError):
            return value
    if isinstance(value, (list, tuple)):
        return value[0] if value else None
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    return value


def _number(value) -> float:
    value = _first(value)
    if value is None:
        return np.nan
    match = re.search(r"\d+(?:\.\d+)?", str(value))
    return float(match.group()) if match else np.nan


def _speed_kmh(value) -> float:
    speed = _number(value)
    return speed * MPH if "mph" in str(_first(value)) else speed


def _text(value):
    value = _first(value)
    return None if value is None else str(value)


def _bool(value):
    value = _first(value)
    if value is None:
        return None
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    return str(value).lower() in {"yes", "true", "1", "-1"}


def edges_table(G, bc: pd.DataFrame, network_date: str) -> gpd.GeoDataFrame:
    import osmnx as ox

    e = ox.convert.graph_to_gdfs(G, nodes=False, fill_edge_geometry=True).reset_index()
    for tag in EXTRA_WAY_TAGS + ["lanes", "maxspeed", "bearing"]:
        if tag not in e:
            e[tag] = None
    e = e.merge(bc[["u", "v", "bc_pct"]], on=["u", "v"], how="left")
    out = gpd.GeoDataFrame({
        "edge_id": e["u"].astype(str) + "_" + e["v"].astype(str) + "_" + e["key"].astype(str),
        "u": e["u"].astype("int64"),
        "v": e["v"].astype("int64"),
        "key": e["key"].astype("int64"),
        "osm_type": e["highway"].map(_text),
        "length_m": e["length"].astype(float),
        "lanes": e["lanes"].map(_number),
        "lanes_forward": e["lanes:forward"].map(_number),
        "lanes_backward": e["lanes:backward"].map(_number),
        "oneway": e["oneway"].map(_bool),
        "maxspeed": e["maxspeed"].map(_speed_kmh),
        "junction": e["junction"].map(_text),
        "bridge": e["bridge"].map(_text),
        "tunnel": e["tunnel"].map(_text),
        "bearing": pd.to_numeric(e["bearing"], errors="coerce"),
        "betweenness_pct": e["bc_pct"].fillna(0.0).astype(float),
        "network_date": network_date,
    }, geometry=e.geometry.to_crs(4326).to_numpy(), crs=4326)
    return out[EDGE_COLUMNS]


def nodes_table(G, network_date: str) -> pd.DataFrame:
    import osmnx as ox

    n = ox.convert.graph_to_gdfs(G, edges=False).reset_index()
    if "highway" not in n:
        n["highway"] = None
    return pd.DataFrame({
        "node_id": n["osmid"].astype("int64"),
        "lon": n["x"].astype(float),
        "lat": n["y"].astype(float),
        "highway": n["highway"].map(_text),
        "street_count": pd.to_numeric(n["street_count"], errors="coerce").astype("Int64"),
        "network_date": network_date,
    })[NODE_COLUMNS]


def _write_with_meta(table_path: Path, meta: dict) -> None:
    table = pq.read_table(table_path)
    merged = {**(table.schema.metadata or {}), META_KEY: json.dumps(meta, ensure_ascii=False).encode()}
    pq.write_table(table.replace_schema_metadata(merged), table_path)


def export_city(city: str, st: pd.DataFrame, output: Path) -> dict:
    import osmnx as ox

    t0 = time.perf_counter()
    pts = gpd.GeoSeries([Point(xy) for xy in zip(st.lon, st.lat)], crs=4326).to_crs(3035)
    poly, region = mang_duong.vung_fua(city, st.country.iloc[0], pts)
    region.pop("_goc_3035")
    G, download = mang_duong.tai_do_thi(city, poly)
    G = ox.bearing.add_edge_bearings(G)
    bc, bc_info = mang_duong.betweenness(G)
    network_date = download.get("ngay_tai_utc", "")[:10] or datetime.now(timezone.utc).strftime("%Y-%m-%d")

    edges = edges_table(G, bc, network_date)
    nodes = nodes_table(G, network_date)
    edge_path = output / f"{city.lower()}_edges.parquet"
    node_path = output / f"{city.lower()}_nodes.parquet"
    edges.to_parquet(edge_path, index=False)
    nodes.to_parquet(node_path, index=False)
    meta = {
        "city": city, "network_date": network_date, "osmnx_version": ox.__version__,
        "n_stations": int(len(st)), "region": region, "download": download, "betweenness": bc_info,
        "n_edges": int(len(edges)), "n_nodes": int(len(nodes)),
        "pct_lanes_forward": round(100 * float(edges.lanes_forward.notna().mean()), 2),
        "pct_signal_nodes": round(100 * float((nodes.highway == "traffic_signals").mean()), 2),
        "seconds_total": round(time.perf_counter() - t0, 1),
    }
    _write_with_meta(edge_path, meta)
    meta["mb_edges"] = round(edge_path.stat().st_size / 1e6, 1)
    meta["mb_nodes"] = round(node_path.stat().st_size / 1e6, 1)
    _write_with_meta(edge_path, meta)
    return meta


def write_readme(output: Path) -> None:
    rows = []
    for path in sorted(output.glob("*_edges.parquet")):
        raw = (pq.read_schema(path).metadata or {}).get(META_KEY)
        if raw:
            rows.append(json.loads(raw))
    lines = [
        "# N0: shared road network",
        "",
        "Generated by `python -m assets.network_n0`. Not committed; shared through the team Drive.",
        "",
        "- Region (as Team 6 step 6): GHSL FUA 2015 (`datasets/_shared/geography/GHS_FUA_*.gpkg`) + 2 km,",
        "  intersected with the convex hull of the city's AADT stations + 5 km (EPSG:3035).",
        "  Stations: rows with `ml_label_ok`, `metric_type = AADT`, `data_kind = observed`.",
        "- Download: osmnx `graph_from_polygon`, `network_type=\"drive\"`, `simplify=True`, Overpass API.",
        f"- OSM tags kept besides osmnx defaults: ways {', '.join(EXTRA_WAY_TAGS)}; nodes {', '.join(EXTRA_NODE_TAGS)}.",
        "- `betweenness_pct`: within-city percentile rank (0–1) of edge betweenness on the directed graph,",
        "  k = 50 sampled sources, seed 42, weight = travel time from OSM speeds (fallback 50 km/h).",
        "- OSM list values (merged ways) keep the first element; `lanes*` and `maxspeed` are numeric",
        "  (km/h, mph converted). Empty `lanes_forward`/`lanes_backward` means the tag is absent in OSM.",
        "- `geometry` is WKB in EPSG:4326 (GeoParquet). `edge_id` = `<u>_<v>_<key>`.",
        "",
        "| City | Network date | osmnx | Stations | Region km² | Edges | Nodes | lanes:forward % | Signal nodes % | Download s | Total s | MB edges | MB nodes |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for m in rows:
        lines.append(
            f"| {m['city']} | {m['network_date']} | {m['osmnx_version']} | {m['n_stations']} | "
            f"{m['region'].get('vung_km2', '')} | {m['n_edges']} | {m['n_nodes']} | {m['pct_lanes_forward']} | "
            f"{m['pct_signal_nodes']} | {m['download'].get('giay_tai', m['download'].get('giay_doc', ''))} | "
            f"{m['seconds_total']} | {m.get('mb_edges', '')} | {m.get('mb_nodes', '')} |")
    (output / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", type=Path, required=True, help="traffic_clean.parquet (station coordinates)")
    parser.add_argument("--cities", nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--force", action="store_true", help="Re-export cities that already have files")
    args = parser.parse_args(argv)

    import osmnx as ox
    ox.settings.useful_tags_way = list(dict.fromkeys(list(ox.settings.useful_tags_way) + EXTRA_WAY_TAGS))
    ox.settings.useful_tags_node = list(dict.fromkeys(list(ox.settings.useful_tags_node) + EXTRA_NODE_TAGS))

    st = stations(args.input)
    args.output.mkdir(parents=True, exist_ok=True)
    done = 0
    for city in args.cities:
        city_st = st[st.city == city]
        if city_st.empty:
            print(f"[{city}] skipped: no stations with valid AADT labels in {args.input}")
            continue
        if (args.output / f"{city.lower()}_edges.parquet").exists() and not args.force:
            print(f"[{city}] already exported, skipped (use --force to redo)")
            done += 1
            continue
        meta = export_city(city, city_st, args.output)
        print(json.dumps({k: meta[k] for k in ("city", "n_edges", "n_nodes", "seconds_total", "mb_edges")}),
              flush=True)
        done += 1
        write_readme(args.output)
    write_readme(args.output)
    if done == 0:
        print("No requested city has stations; nothing exported")
        return EXIT_SKIPPED
    return 0


if __name__ == "__main__":
    sys.exit(main())
