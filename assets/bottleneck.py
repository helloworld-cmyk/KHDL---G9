"""F8 — hệ số K, V/C ở trạm và lát cắt nhỏ nhất (DU-2.3, DU-2.4; kế hoạch 7.3).

Đầu ra (ghi vào ``--output``):

- ``k_factor.csv``: ``city, osm_type_group, metric_type, k, n_stations, nguon``.
  K = tỷ lệ lưu lượng của giờ đông nhất trong ngày so với tổng lưu lượng ngày
  (phân số 0–1, không phải %). K ước từ số liệu theo giờ của Oslo (mẫu 4 tuần
  2023) và Zurich (cả năm 2024), theo 6 nhóm loại đường. Dòng ``nguon = gop``
  (``city = ALL``) là K gộp cho thành phố không có raw theo giờ.
- ``vc_stations.parquet``: V/C ở trạm cho 4 thành phố đợt 1 (Vienna, Zurich,
  Hamburg, Oslo) và Paris, Madrid; mọi năm, chỉ tiêu tổng ``AADT`` và ``AAWT``.
- ``cuts.parquet``, ``cuts_summary.csv``: M2, M2b cho 4 thành phố đợt 1
  (``--cut-cities``): cặp ``ring`` (2 km so với vành 8–10 km) và ``river``
  (hai bờ sông), mỗi cặp hai biến thể ``chi_doan`` và ``co_nut``.

Cách làm (PREREG_F8 §4):

- Ghép trạm → cạnh N0 gần nhất (khoảng cách điểm–đoạn trong EPSG:3035, ngưỡng
  ``--max-distance`` m; mặc định 20 m như M0 Paris). Không khớp thì ``edge_id``
  và ``capacity_vph``/V/C để trống nhưng vẫn giữ dòng.
- Khả năng = số làn theo hướng × ``s_vph_per_lane`` (``capacity_table.csv``).
  Thiếu làn thì suy theo trung vị ``lanes`` của loại đường trong thành phố, rồi
  tới ``default_lanes`` của bảng; đánh dấu ``lanes_imputed``.
- ``flow_scope``: ``whole_road`` và ``both_on_oneway_way`` so với khả năng cả
  hai chiều; ``one_direction`` so với khả năng một chiều; ``unknown`` không tính.
- ``vc_co_den`` cho đoạn có ít nhất một đầu là nút ``traffic_signals``, với
  ``g = 0,45`` (``L/C = 0,1``, hai pha).

Lát cắt (M2/M2b, 7.3): đồ thị có hướng từ N0, cạnh song song gộp khả năng; nguồn
giả nối mọi nút vùng A, đích giả nhận từ mọi nút vùng B (khả năng vô hạn);
``networkx.minimum_cut``. M2b tách mỗi nút có đèn ``v`` thành ``v_in → v_out`` với
khả năng ``c_v = g × tổng khả năng các đường dẫn vào``; nút khác không giới hạn.

Đường sông (cặp ``river``) tải một lần bằng Overpass rồi lưu cache; lúc chạy chỉ
đọc cache, không gọi mạng:

    python -m assets.bottleneck --output <outputs/bottleneck> --fetch-rivers

6 nhóm loại đường (dùng chung với F2, mục 7.2):

- ``motorway_trunk``: motorway, motorway_link, trunk, trunk_link;
- ``primary``: primary, primary_link;
- ``secondary``: secondary, secondary_link;
- ``tertiary``: tertiary, tertiary_link;
- ``residential``: residential;
- ``unclassified_living_street``: unclassified, living_street và các loại OSM còn lại.

    python -m assets.bottleneck --input <traffic_clean.parquet> \
        --network <thư mục data/network> --output <thư mục outputs/bottleneck>

Mã thoát (quy ước 4): ``0`` thành công · ``10`` không thành phố nào có mạng
đường (một dòng lý do ra stdout) · số khác là lỗi.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import networkx as nx
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import requests
from shapely.geometry import LineString, MultiLineString, Point
from shapely.ops import nearest_points
from shapely.strtree import STRtree

EXIT_SKIPPED = 10

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CITIES = ["Vienna", "Zurich", "Hamburg", "Oslo", "Paris", "Madrid"]
DEFAULT_HOURLY_OSLO = REPO_ROOT / "datasets/Norway/Oslo/raw/hourly_sample.csv"
DEFAULT_OSLO_STATIONS = REPO_ROOT / "datasets/Norway/Oslo/raw/annual_traffic_latest.csv"
DEFAULT_HOURLY_ZURICH = REPO_ROOT / "datasets/Switzerland/Zurich/raw/traffic_all_years.parquet"

TOTAL_METRICS = ["AADT", "AAWT"]
GROUP_MAP = {
    "motorway": "motorway_trunk",
    "motorway_link": "motorway_trunk",
    "trunk": "motorway_trunk",
    "trunk_link": "motorway_trunk",
    "primary": "primary",
    "primary_link": "primary",
    "secondary": "secondary",
    "secondary_link": "secondary",
    "tertiary": "tertiary",
    "tertiary_link": "tertiary",
    "residential": "residential",
    "unclassified": "unclassified_living_street",
    "living_street": "unclassified_living_street",
}
DEFAULT_S_VPH = 1500.0
DEFAULT_LANES = 2.0
MIN_HOURS_PER_DAY = 22
MIN_DAYS_PER_STATION = 5
# Dưới mức này K theo thành phố không đại diện, trạm/nhóm đó dùng K gộp (`gop`).
MIN_K_STATIONS = 5
OSLO_MIN_HOURLY_COVERAGE = 90.0
G_GREEN = 0.45
MAX_DISTANCE_M = 20.0

# M2/M2b (DU-2.4, 7.3; mở rộng DU-5.2): cặp vùng và lát cắt nhỏ nhất.
CUT_CITIES = ["Vienna", "Zurich", "Hamburg", "Oslo", "Paris", "Madrid", "London", "Rennes"]
RING_INNER_M = 2000.0
RING_OUTER_M = (8000.0, 10000.0)
INF_CAP = 1e12
OVERPASS_URLS = [
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]
# Tên đúng trên OSM (DU-5.2 dò ngày 2026-11-30): Seine = ``La Seine``,
# Manzanares = ``Río Manzanares``, Thames = ``River Thames``, Vilaine = ``La Vilaine``.
RIVER_ALIASES = {
    "Vienna": ["Donau", "Danube"],
    "Hamburg": ["Elbe"],
    "Zurich": ["Limmat"],
    "Paris": ["La Seine"],
    "Madrid": ["Río Manzanares"],
    "London": ["River Thames"],
    "Rennes": ["La Vilaine"],
}
RIVER_BBOX_DEG = {
    "Vienna": 0.25, "Hamburg": 0.30, "Zurich": 0.15,
    "Paris": 0.25, "Madrid": 0.25, "London": 0.30, "Rennes": 0.18,
}
DEFAULT_METADATA = REPO_ROOT / "assets/cities_metadata.csv"

K_COLUMNS = ["city", "osm_type_group", "metric_type", "k", "n_stations", "nguon"]
VC_COLUMNS = [
    "city", "location_id", "year", "metric_type", "direction", "flow_scope",
    "lon", "lat", "osm_type", "edge_id", "lanes_used", "lanes_imputed",
    "capacity_vph", "k", "peak_vph", "vc_doan", "co_den", "vc_co_den",
    "vc_rank_city", "data_version",
]
CUT_COLUMNS = [
    "city", "cut_id", "zone_pair", "bien_the", "edge_id", "node_id",
    "osm_type", "bridge", "tunnel", "capacity_vph", "has_counter",
    "observed_peak_vph", "data_version", "geometry",
]
SUMMARY_COLUMNS = [
    "city", "cut_id", "bien_the", "max_flow_vph", "n_phan_tu", "n_co_may",
    "observed_peak_vph", "ty_le_da_dem",
]
TRAFFIC_COLUMNS = [
    "city", "location_id", "year", "direction", "metric_type", "value",
    "flow_scope", "osm_type", "lon", "lat",
]
EDGE_ATTRS = [
    "edge_id", "u", "v", "osm_type", "lanes", "lanes_forward",
    "lanes_backward", "oneway",
]


def file_fingerprint(path: Path, n: int = 12) -> str:
    """12 ký tự đầu SHA-256 của file (quy ước `data_version`, 3B.4)."""
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()[:n]


def osm_type_group(osm_type) -> str | None:
    """Gán ``osm_type`` vào 6 nhóm loại đường (mục 7.2)."""
    if osm_type is None:
        return None
    try:
        if pd.isna(osm_type):
            return None
    except (TypeError, ValueError):
        pass
    text = str(osm_type).strip().lower()
    if not text or text in {"nan", "none"}:
        return None
    return GROUP_MAP.get(text, "unclassified_living_street")


def load_capacity_table(path: Path):
    """Đọc ``capacity_table.csv``: ``s`` mỗi làn và số làn mặc định theo loại."""
    table = pd.read_csv(path)
    for col in ("osm_type", "s_vph_per_lane", "default_lanes"):
        if col not in table.columns:
            raise ValueError(f"{path.name} thiếu cột {col}")
    table["osm_type"] = table["osm_type"].astype(str).str.strip().str.lower()
    s_map = table.set_index("osm_type")["s_vph_per_lane"].astype(float).to_dict()
    lanes_map = table.set_index("osm_type")["default_lanes"].astype(float).to_dict()
    return s_map, lanes_map


# Đoạn chỉ dành cho xe buýt: xe thường không đi, nên không ghép trạm (M1) và không đưa vào
# lát cắt (M2, M2b) hay đường dẫn vào nút (M3). Sửa đổi PREREG_F8 ngày 5/12.
BUS_ONLY_TYPES = frozenset({"busway", "bus_guideway"})


def load_edges(network_dir: Path, city: str) -> gpd.GeoDataFrame | None:
    """Đọc cạnh N0 của một thành phố, bỏ đoạn chỉ cho xe buýt; trả ``None`` nếu chưa có file."""
    path = network_dir / f"{city.lower()}_edges.parquet"
    if not path.exists():
        return None
    edges = gpd.read_parquet(path)
    bus_only = edges["osm_type"].astype("string").str.lower().isin(BUS_ONLY_TYPES).fillna(False)
    return edges.loc[~bus_only.to_numpy(dtype=bool)].reset_index(drop=True)


def signal_node_ids(network_dir: Path, city: str) -> set:
    """Mã nút ``traffic_signals`` của N0 (nodes parquet không có geo metadata)."""
    path = network_dir / f"{city.lower()}_nodes.parquet"
    if not path.exists():
        return set()
    nodes = pd.read_parquet(path, columns=["node_id", "highway"])
    mask = nodes["highway"].astype("string").str.lower().eq("traffic_signals")
    return set(nodes.loc[mask, "node_id"].tolist())


def map_points_to_edges(points: gpd.GeoDataFrame, edges: gpd.GeoDataFrame,
                        max_distance: float) -> pd.DataFrame:
    """Cạnh N0 gần nhất cho mỗi điểm (EPSG:3035), ngưỡng ``max_distance`` m.

    ``points`` phải có CRS 3035 và RangeIndex. Trả DataFrame cùng thứ tự, gồm
    ``dist_m`` và các cột trong ``EDGE_ATTRS``; điểm không khớp để trống.
    """
    out = pd.DataFrame(index=pd.RangeIndex(len(points)))
    out["dist_m"] = np.nan
    for col in EDGE_ATTRS:
        out[col] = np.nan
    if points.empty:
        return out

    right = edges[EDGE_ATTRS + ["geometry"]].to_crs(3035).reset_index(drop=True)
    right["__edge_row__"] = np.arange(len(right))
    if right.empty:
        return out

    joined = gpd.sjoin_nearest(
        points.reset_index(drop=True), right, how="left",
        max_distance=max_distance, distance_col="dist_m",
    )
    joined = joined.reset_index()
    joined = joined.sort_values(["index", "dist_m", "edge_id"], na_position="last")
    joined = joined.drop_duplicates("index", keep="first").set_index("index")
    joined = joined.reindex(pd.RangeIndex(len(points)))
    out["dist_m"] = joined["dist_m"].to_numpy(dtype=float)
    for col in EDGE_ATTRS:
        out[col] = joined[col].to_numpy() if col in joined.columns else np.nan
    return out


def points_from_lonlat(lon, lat) -> gpd.GeoDataFrame:
    """GeoDataFrame EPSG:3035 từ lon/lat EPSG:4326."""
    gdf = gpd.GeoDataFrame(
        {"__row__": np.arange(len(lon))},
        geometry=gpd.points_from_xy(np.asarray(lon, dtype=float),
                                    np.asarray(lat, dtype=float)),
        crs=4326,
    )
    return gdf.to_crs(3035)


def points_from_xy(x, y, crs) -> gpd.GeoDataFrame:
    """GeoDataFrame EPSG:3035 từ toạ độ trong ``crs``."""
    gdf = gpd.GeoDataFrame(
        {"__row__": np.arange(len(x))},
        geometry=gpd.points_from_xy(np.asarray(x, dtype=float),
                                    np.asarray(y, dtype=float)),
        crs=crs,
    )
    return gdf.to_crs(3035)


def city_lane_medians(edges: gpd.GeoDataFrame) -> dict:
    """Trung vị ``lanes`` theo loại đường trong một thành phố."""
    frame = pd.DataFrame({
        "osm_type": edges["osm_type"].astype("string").str.lower(),
        "lanes": pd.to_numeric(edges["lanes"], errors="coerce"),
    })
    return frame.groupby("osm_type")["lanes"].median().dropna().to_dict()


def station_day_volume(long: pd.DataFrame, station_col: str = "station") -> pd.DataFrame:
    """Gộp số đo theo giờ về ``(station, date)``: tổng ngày và giờ đông nhất.

    Loại ngày có dưới ``MIN_HOURS_PER_DAY`` số đo hợp lệ, tránh tính peak/daily
    từ ngày thiếu phần lớn giờ.
    """
    frame = long.dropna(subset=["vol"]).copy()
    frame = frame[frame["vol"] >= 0]
    if frame.empty:
        return pd.DataFrame(columns=[station_col, "date", "vol", "peak"])
    daily = frame.groupby([station_col, "date"], as_index=False).agg(
        vol=("vol", "sum"), peak=("vol", "max"), n_hours=("vol", "count")
    )
    return daily[daily["n_hours"] >= MIN_HOURS_PER_DAY].drop(columns="n_hours")


def per_station_k(day: pd.DataFrame, station_col: str = "station") -> pd.DataFrame:
    """K mỗi trạm: trung vị của (giờ đông nhất / tổng ngày).

    ``AADT`` dùng mọi ngày; ``AAWT`` chỉ ngày làm việc (thứ Hai–thứ Sáu).
    """
    frame = day.copy()
    frame = frame[frame["vol"] > 0]
    if frame.empty:
        return pd.DataFrame(columns=[station_col, "k_aadt", "n_aadt", "k_aawt", "n_aawt"])
    frame["ratio"] = frame["peak"] / frame["vol"]
    frame["dow"] = pd.to_datetime(frame["date"], errors="coerce").dt.dayofweek
    grouped = frame.groupby(station_col)
    weekday_frame = frame[frame["dow"] < 5]
    weekday = weekday_frame.groupby(station_col)
    out = pd.DataFrame({
        "k_aadt": grouped["ratio"].median(),
        "n_aadt": grouped.size(),
        "k_aawt": weekday["ratio"].median(),
        "n_aawt": weekday.size(),
    }).reset_index()
    return out[(out["n_aadt"] >= MIN_DAYS_PER_STATION)
               & (out["n_aawt"] >= MIN_DAYS_PER_STATION)].reset_index(drop=True)


def load_oslo_hourly(hourly_path: Path, stations_path: Path) -> pd.DataFrame:
    """Số theo giờ của Oslo → bảng ``(station, date, vol, peak, x, y, crs)``."""
    hourly = pd.read_csv(hourly_path)
    hourly = hourly.rename(columns={"station_id": "station", "from": "dt", "volume": "vol"})
    hourly["date"] = hourly["dt"].astype("string").str.slice(0, 10)
    hourly["dt"] = pd.to_datetime(hourly["dt"], errors="coerce", utc=True)
    hourly["vol"] = pd.to_numeric(hourly["vol"], errors="coerce")
    hourly["coverage_percentage"] = pd.to_numeric(
        hourly["coverage_percentage"], errors="coerce"
    )
    hourly = hourly.dropna(subset=["dt", "vol", "coverage_percentage"])
    hourly = hourly[hourly["coverage_percentage"] >= OSLO_MIN_HOURLY_COVERAGE]
    hourly["station"] = hourly["station"].astype("string")
    day = station_day_volume(hourly)

    stations = pd.read_csv(stations_path)
    stations = stations.dropna(subset=["longitude", "latitude"])
    stations["station"] = stations["station_id"].astype("string")
    stations = stations.sort_values("year")
    coords = stations.groupby("station", as_index=False).agg(
        x=("longitude", "first"), y=("latitude", "first")
    )
    day = day.merge(coords, on="station", how="left")
    day["crs"] = 4326
    return day


def load_zurich_hourly(path: Path, year: int) -> pd.DataFrame:
    """Số theo giờ của Zurich (LV95) → ``(station, date, vol, peak, x, y, crs)``."""
    columns = ["MSID", "EKoord", "NKoord", "MessungDatZeit", "AnzFahrzeuge",
               "AnzFahrzeugeStatus"]
    prefix = f"{year}-"
    frames = []
    parquet = pq.ParquetFile(path)
    for batch in parquet.iter_batches(columns=columns, batch_size=1_000_000):
        frame = batch.to_pandas()
        frame = frame[frame["MessungDatZeit"].astype("string").str.startswith(prefix)]
        if frame.empty:
            continue
        frame = frame[frame["AnzFahrzeugeStatus"].astype("string").eq("Gemessen")]
        if frame.empty:
            continue
        frame = frame.copy()
        frame["vol"] = pd.to_numeric(frame["AnzFahrzeuge"], errors="coerce")
        frame = frame.dropna(subset=["vol"])
        if frame.empty:
            continue
        frame["station"] = frame["MSID"].astype("string")
        frame["date"] = frame["MessungDatZeit"].astype("string").str.slice(0, 10)
        frames.append(frame.groupby(["station", "date"], as_index=False).agg(
            vol=("vol", "sum"), peak=("vol", "max"),
            n_hours=("vol", "count"), x=("EKoord", "first"), y=("NKoord", "first"),
        ))
    if not frames:
        return pd.DataFrame(columns=["station", "date", "vol", "peak", "x", "y", "crs"])
    day = pd.concat(frames, ignore_index=True)
    day = day.groupby(["station", "date"], as_index=False).agg(
        vol=("vol", "sum"), peak=("peak", "max"), n_hours=("n_hours", "sum"),
        x=("x", "first"), y=("y", "first"),
    )
    day = day[day["n_hours"] >= MIN_HOURS_PER_DAY].drop(columns="n_hours")
    day["crs"] = 2056
    return day


def attach_groups(day: pd.DataFrame, edges: gpd.GeoDataFrame,
                  max_distance: float) -> pd.DataFrame:
    """Gắn ``osm_type`` và ``osm_type_group`` cho từng trạm theo cạnh N0 gần nhất."""
    stations = day.groupby("station", as_index=False).agg(
        x=("x", "first"), y=("y", "first"), crs=("crs", "first")
    )
    stations = stations.dropna(subset=["x", "y"]).reset_index(drop=True)
    if stations.empty:
        return stations.assign(osm_type=np.nan, osm_type_group=None, edge_id=np.nan)
    crs = int(stations["crs"].iloc[0])
    points = points_from_xy(stations["x"], stations["y"], crs)
    matches = map_points_to_edges(points, edges, max_distance)
    stations["edge_id"] = matches["edge_id"].to_numpy()
    stations["osm_type"] = matches["osm_type"].to_numpy()
    stations["osm_type_group"] = [osm_type_group(value) for value in stations["osm_type"]]
    return stations


def compute_k_table(oslo_day, zurich_day, network_dir: Path, max_distance: float):
    """Bảng K thành phố + K gộp từ Oslo, Zurich. Trả ``None`` nếu không đủ dữ liệu."""
    city_frames = []
    for city, day in (("Oslo", oslo_day), ("Zurich", zurich_day)):
        if day is None or day.empty:
            continue
        edges = load_edges(network_dir, city)
        if edges is None:
            continue
        station_k = per_station_k(day)
        groups = attach_groups(day, edges, max_distance)
        merged = station_k.merge(groups[["station", "osm_type_group"]], on="station",
                                 how="left")
        city_frames.append((city, merged))
    if not city_frames:
        return None

    rows = []
    pooled_parts = []
    for city, merged in city_frames:
        for metric, kcol, ncol in (("AADT", "k_aadt", "n_aadt"),
                                   ("AAWT", "k_aawt", "n_aawt")):
            subset = merged.dropna(subset=["osm_type_group", kcol])
            subset = subset[subset[ncol] > 0]
            if subset.empty:
                continue
            grouped = subset.groupby("osm_type_group")[kcol].agg(["median", "size"])
            for group, record in grouped.iterrows():
                if record["size"] < MIN_K_STATIONS:
                    continue
                rows.append({
                    "city": city, "osm_type_group": group, "metric_type": metric,
                    "k": float(record["median"]), "n_stations": int(record["size"]),
                    "nguon": "thanh_pho",
                })
        pooled_parts.append(merged)

    pooled = pd.concat(pooled_parts, ignore_index=True)
    for metric, kcol, ncol in (("AADT", "k_aadt", "n_aadt"),
                               ("AAWT", "k_aawt", "n_aawt")):
        subset = pooled.dropna(subset=["osm_type_group", kcol])
        subset = subset[subset[ncol] > 0]
        if subset.empty:
            continue
        grouped = subset.groupby("osm_type_group")[kcol].agg(["median", "size"])
        for group, record in grouped.iterrows():
            rows.append({
                "city": "ALL", "osm_type_group": group, "metric_type": metric,
                "k": float(record["median"]), "n_stations": int(record["size"]),
                "nguon": "gop",
            })
    return pd.DataFrame(rows, columns=K_COLUMNS)


def k_lookups(k_table: pd.DataFrame):
    """Hai từ điển tra K: theo thành phố và K gộp."""
    if k_table is None or k_table.empty:
        return {}, {}
    city = k_table[k_table["nguon"] == "thanh_pho"]
    pooled = k_table[k_table["nguon"] == "gop"]
    city_map = city.set_index(["city", "osm_type_group", "metric_type"])["k"].to_dict()
    pooled_map = pooled.set_index(["osm_type_group", "metric_type"])["k"].to_dict()
    return city_map, pooled_map


def directional_lanes(attrs: pd.DataFrame, lanes_map: dict, city_medians: dict):
    """Số làn theo hướng (đi/về) cho mỗi cạnh, kèm cờ suy số làn.

    ``attrs`` cần ``osm_type``, ``lanes``, ``lanes_forward``, ``lanes_backward``,
    ``oneway``. Dùng chung cho ``capacity_frame`` (M1) và lát cắt (M2, M2b).
    """
    osm = pd.Series(attrs["osm_type"]).astype("string").str.lower()
    default_lanes = osm.map(lambda value: lanes_map.get(value, DEFAULT_LANES)
                            if pd.notna(value) else DEFAULT_LANES).astype(float)
    lanes_tag = pd.to_numeric(pd.Series(attrs["lanes"], index=attrs.index), errors="coerce")
    lanes = lanes_tag.fillna(osm.map(city_medians)).fillna(default_lanes)

    oneway = (pd.Series(attrs["oneway"]).astype("boolean").fillna(False)
              .astype(bool).to_numpy())
    lanes_forward = pd.to_numeric(pd.Series(attrs["lanes_forward"], index=attrs.index),
                                  errors="coerce")
    lanes_backward = pd.to_numeric(pd.Series(attrs["lanes_backward"], index=attrs.index),
                                   errors="coerce")
    lanes_arr = lanes.to_numpy(dtype=float)
    forward_tags = lanes_forward.notna().to_numpy()
    backward_tags = lanes_backward.notna().to_numpy()
    half = lanes_arr / 2.0
    forward_fallback = np.where(oneway, lanes_arr, half)
    backward_fallback = np.where(oneway, 0.0, half)
    only_forward_tag = ~oneway & forward_tags & ~backward_tags
    only_backward_tag = ~oneway & backward_tags & ~forward_tags
    backward_fallback = np.where(
        only_forward_tag,
        np.maximum(lanes_arr - lanes_forward.fillna(0).to_numpy(dtype=float), 0.0),
        backward_fallback,
    )
    backward_fallback = np.where(oneway, 0.0, backward_fallback)
    forward_fallback = np.where(
        only_backward_tag,
        np.maximum(lanes_arr - lanes_backward.fillna(0).to_numpy(dtype=float), 0.0),
        forward_fallback,
    )
    forward = lanes_forward.fillna(pd.Series(forward_fallback, index=attrs.index))
    backward = lanes_backward.fillna(pd.Series(backward_fallback, index=attrs.index))
    has_directional_lanes = forward_tags & (backward_tags | oneway)
    lanes_imputed = pd.Series(
        lanes_tag.isna().to_numpy() & ~has_directional_lanes,
        index=attrs.index, dtype="boolean",
    )
    return forward, backward, lanes_imputed, lanes, oneway


def capacity_frame(attrs: pd.DataFrame, s_map: dict, lanes_map: dict,
                   city_medians: dict) -> pd.DataFrame:
    """Số làn dùng và khả năng thông qua theo cạnh + ``flow_scope``."""
    osm = pd.Series(attrs["osm_type"]).astype("string").str.lower()
    s_lane = osm.map(lambda value: s_map.get(value, DEFAULT_S_VPH)
                     if pd.notna(value) else DEFAULT_S_VPH).astype(float)
    forward, backward, lanes_imputed, lanes, oneway = directional_lanes(
        attrs, lanes_map, city_medians
    )
    capacity_forward = forward * s_lane
    capacity_backward = backward * s_lane
    lanes_both = forward + backward
    capacity_both = capacity_forward + capacity_backward
    one_direction_lanes = pd.Series(np.where(
        oneway, forward.to_numpy(dtype=float),
        ((forward + backward) / 2.0).to_numpy(dtype=float),
    ), index=attrs.index)
    one_direction_capacity = one_direction_lanes * s_lane

    scope = pd.Series(attrs["flow_scope"]).astype("string")
    capacity = pd.Series(np.select(
        [scope.eq("whole_road"), scope.eq("both_on_oneway_way"),
         scope.eq("one_direction")],
        [capacity_both, capacity_both, one_direction_capacity],
        default=np.nan,
    ), index=attrs.index)
    lanes_used = pd.Series(np.select(
        [scope.eq("whole_road"), scope.eq("both_on_oneway_way"),
         scope.eq("one_direction")],
        [lanes_both, lanes_both, one_direction_lanes],
        default=np.nan,
    ), index=attrs.index)
    matched = pd.Series(attrs["edge_id"], index=attrs.index).notna()
    capacity = capacity.where(matched)
    lanes_used = lanes_used.where(matched)
    lanes_imputed = lanes_imputed.where(matched, pd.NA)
    return pd.DataFrame({
        "lanes_used": lanes_used.to_numpy(dtype=float),
        "lanes_imputed": lanes_imputed,
        "capacity_vph": capacity.to_numpy(dtype=float),
    })


def build_vc_city(traffic: pd.DataFrame, city: str, network_dir: Path, s_map: dict,
                  lanes_map: dict, city_map: dict, pooled_map: dict,
                  max_distance: float, green: float, data_version: str):
    """Dựng V/C cho một thành phố; trả ``None`` nếu thành phố chưa có mạng."""
    edges = load_edges(network_dir, city)
    if edges is None:
        return None
    frame = traffic[traffic["city"] == city].copy()
    frame = frame.dropna(subset=["lon", "lat"])
    if frame.empty:
        return frame

    unique = frame[["location_id", "lon", "lat"]].drop_duplicates("location_id")
    unique = unique.reset_index(drop=True)
    points = points_from_lonlat(unique["lon"], unique["lat"])
    matches = map_points_to_edges(points, edges, max_distance)
    matches["location_id"] = unique["location_id"].to_numpy()
    frame = frame.merge(matches, on="location_id", how="left")

    if "osm_type_x" in frame.columns:
        traffic_osm = frame["osm_type_x"]
        edge_osm = frame["osm_type_y"]
        frame = frame.drop(columns=["osm_type_x", "osm_type_y"])
    else:
        traffic_osm = frame["osm_type"] if "osm_type" in frame.columns else np.nan
        edge_osm = np.nan
    frame["osm_type"] = edge_osm
    frame["osm_type_out"] = pd.Series(edge_osm).where(
        pd.Series(edge_osm).notna(), pd.Series(traffic_osm)
    )
    frame["group"] = [osm_type_group(value) for value in frame["osm_type_out"]]

    signals = signal_node_ids(network_dir, city)
    medians = city_lane_medians(edges)
    capacity = capacity_frame(frame, s_map, lanes_map, medians)
    frame = pd.concat([frame.reset_index(drop=True), capacity], axis=1)

    k_values = []
    for row in frame.itertuples(index=False):
        key = (row.city, row.group, row.metric_type)
        value = city_map.get(key)
        if value is None:
            value = pooled_map.get((row.group, row.metric_type), np.nan)
        k_values.append(value)
    frame["k_used"] = pd.to_numeric(pd.Series(k_values), errors="coerce")

    value = pd.to_numeric(frame["value"], errors="coerce")
    peak = frame["k_used"] * value
    capacity_vph = pd.to_numeric(frame["capacity_vph"], errors="coerce")
    frame["peak_vph"] = peak
    frame["vc_doan"] = peak / capacity_vph

    u = pd.Series(frame["u"])
    v = pd.Series(frame["v"])
    matched = pd.Series(frame["edge_id"]).notna()
    co_den = (u.isin(signals) | v.isin(signals)) & matched
    frame["co_den"] = co_den.fillna(False).astype(bool)
    frame["vc_co_den"] = np.where(
        frame["co_den"], peak / (green * capacity_vph), np.nan
    )

    out = pd.DataFrame({
        "city": frame["city"],
        "location_id": frame["location_id"].astype(str),
        "year": pd.to_numeric(frame["year"], errors="coerce").astype("Int64"),
        "metric_type": frame["metric_type"],
        "direction": frame["direction"].astype("string"),
        "flow_scope": frame["flow_scope"].astype("string"),
        "lon": pd.to_numeric(frame["lon"], errors="coerce"),
        "lat": pd.to_numeric(frame["lat"], errors="coerce"),
        "osm_type": frame["osm_type_out"].astype("string"),
        "edge_id": frame["edge_id"],
        "lanes_used": frame["lanes_used"],
        "lanes_imputed": frame["lanes_imputed"],
        "capacity_vph": frame["capacity_vph"],
        "k": frame["k_used"],
        "peak_vph": frame["peak_vph"],
        "vc_doan": frame["vc_doan"],
        "co_den": frame["co_den"],
        "vc_co_den": frame["vc_co_den"],
        "vc_rank_city": np.nan,
        "data_version": data_version,
    })
    return out


def rank_within_city(frame: pd.DataFrame) -> pd.DataFrame:
    """Hạng V/C trong ``(city, year, metric_type)``: dùng ``vc_co_den`` nếu có đèn."""
    score = frame["vc_co_den"].where(frame["co_den"], frame["vc_doan"])
    frame["vc_rank_city"] = (
        score.groupby([frame["city"], frame["year"], frame["metric_type"]])
        .rank(method="min", ascending=False)
    )
    return frame


def load_city_centers(path: Path) -> dict:
    """Toạ độ tâm thành phố từ ``cities_metadata.csv``: ``{city: (lat, lon)}``."""
    table = pd.read_csv(path, usecols=["city_name", "lat", "lon"])
    table = table.dropna(subset=["lat", "lon"])
    return {str(row.city_name): (float(row.lat), float(row.lon))
            for row in table.itertuples(index=False)}


def overpass_ways(query: str, timeout: int = 200, connect: int = 8) -> list:
    """Một truy vấn Overpass; thử lần lượt các endpoint. Không dùng trong pipeline."""
    last = None
    for url in OVERPASS_URLS:
        try:
            response = requests.post(
                url, data={"data": query}, timeout=(connect, timeout),
                headers={"User-Agent": "KHDL-N9-F8/1.0"},
            )
            response.raise_for_status()
            return response.json().get("elements", [])
        except Exception as exc:  # noqa: BLE001 - thử endpoint kế tiếp
            last = exc
    raise RuntimeError(f"Overpass failed: {last}")


def fetch_rivers(centers: dict, output: Path) -> Path:
    """Tải đường sông một lần, lưu cache Geojson + metadata.

    Gồm Danube, Elbe, Limmat của 4 thành phố đợt 1 và Seine, Manzanares, Thames,
    Vilaine của 4 thành phố mở rộng (DU-5.2). Chạy tách riêng bằng ``--fetch-rivers``;
    lúc chạy F8 chỉ đọc cache, không gọi mạng.
    """
    features = []
    meta = {
        "source": "OpenStreetMap via Overpass",
        "urls": OVERPASS_URLS,
        "downloaded_utc": datetime.now(timezone.utc).isoformat(),
        "license": "ODbL 1.0",
        "cities": {},
    }
    for city, names in RIVER_ALIASES.items():
        if city not in centers:
            continue
        lat, lon = centers[city]
        d = RIVER_BBOX_DEG.get(city, 0.25)
        bbox = (lat - d, lon - d, lat + d, lon + d)
        name_re = "|".join(names)
        query = (f'[out:json][timeout:150];'
                 f'way["waterway"="river"]["name"~"^({name_re})$"]'
                 f'({bbox[0]},{bbox[1]},{bbox[2]},{bbox[3]});'
                 f'out geom;')
        elements = None
        last = None
        for attempt in range(4):
            try:
                elements = overpass_ways(query)
                break
            except RuntimeError as exc:
                last = exc
                time.sleep(3)
        if elements is None:
            raise RuntimeError(f"Overpass failed for {city}: {last}")
        lines = []
        way_ids = []
        for way in elements:
            if way.get("type") != "way":
                continue
            name = (way.get("tags") or {}).get("name")
            if name not in names:
                continue
            coords = [(g["lon"], g["lat"]) for g in (way.get("geometry") or []) if g]
            if len(coords) >= 2:
                lines.append(coords)
                way_ids.append(way.get("id"))
        if not lines:
            raise RuntimeError(f"no river geometry for {city} ({names})")
        features.append({
            "type": "Feature",
            "properties": {"city": city, "names": names, "n_segments": len(lines)},
            "geometry": MultiLineString(lines).__geo_interface__,
        })
        meta["cities"][city] = {"names": names, "n_segments": len(lines),
                                "osm_way_ids": way_ids, "bbox": list(bbox)}
        print(f"{city}: {len(lines)} river segments ({', '.join(names)})")
    sources = output / "sources"
    sources.mkdir(parents=True, exist_ok=True)
    path = sources / "osm_rivers.geojson"
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features},
                               ensure_ascii=False), encoding="utf-8")
    (sources / "osm_rivers.geojson.metadata.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"wrote {path}")
    return path


def load_rivers(path: Path) -> dict:
    """Đọc cache đường sông: ``{city: LineString|MultiLineString}`` (EPSG:4326)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rivers = {}
    for feature in data.get("features", []):
        city = feature["properties"]["city"]
        geom = feature["geometry"]
        if geom["type"] == "LineString":
            rivers[city] = LineString(geom["coordinates"])
        else:
            rivers[city] = MultiLineString(geom["coordinates"])
    return rivers


def river_segments(geometry) -> list:
    """Tách đường sông thành các đoạn thẳng (LineString 2 điểm)."""
    parts = list(geometry.geoms) if geometry.geom_type.startswith("Multi") else [geometry]
    segments = []
    for line in parts:
        coords = list(line.coords)
        for start, end in zip(coords, coords[1:]):
            if start != end:
                segments.append(LineString([start, end]))
    return segments


def _nodes_geo(nodes: pd.DataFrame) -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        {"node_id": nodes["node_id"].to_numpy()},
        geometry=gpd.points_from_xy(nodes["lon"], nodes["lat"]), crs=4326,
    )


def ring_zone_nodes(nodes: pd.DataFrame, center_lat: float, center_lon: float):
    """Vùng (b): trong bán kính 2 km và vành 8–10 km quanh tâm thành phố."""
    gdf = _nodes_geo(nodes).to_crs(3035)
    center = gpd.GeoSeries([Point(center_lon, center_lat)], crs=4326).to_crs(3035).iloc[0]
    distance = gdf.geometry.distance(center).to_numpy()
    ids = gdf["node_id"].to_numpy()
    inner = set(ids[distance <= RING_INNER_M].tolist())
    outer = set(ids[(distance >= RING_OUTER_M[0]) & (distance <= RING_OUTER_M[1])].tolist())
    return inner, outer


def river_zone_nodes(nodes: pd.DataFrame, river):
    """Vùng (a): hai bờ sông, chia theo dấu tích có hướng so với đoạn sông gần nhất."""
    gdf = _nodes_geo(nodes).to_crs(3035)
    river_proj = gpd.GeoSeries([river], crs=4326).to_crs(3035).iloc[0]
    segments = river_segments(river_proj)
    if not segments:
        return set(), set()
    tree = STRtree(segments)
    bank_a, bank_b = set(), set()
    for node_id, point in zip(gdf["node_id"].to_numpy(), gdf.geometry):
        segment = segments[tree.nearest(point)]
        foot = nearest_points(segment, point)[0]
        (x0, y0), (x1, y1) = segment.coords[0], segment.coords[-1]
        cross = (x1 - x0) * (point.y - foot.y) - (y1 - y0) * (point.x - foot.x)
        (bank_a if cross >= 0 else bank_b).add(node_id)
    return bank_a, bank_b


def directional_capacity(edges: gpd.GeoDataFrame, s_map: dict, lanes_map: dict,
                         city_medians: dict) -> pd.DataFrame:
    """Khả năng theo hướng cho mỗi cạnh: ``cap_f`` (u→v) và ``cap_b`` (v→u).

    osmnx lưu mỗi đường hai chiều thành hai dòng ``(u, v)`` và ``(v, u)``. Dòng có dòng ngược
    (``has_reverse``) chỉ góp ``cap_f`` theo chiều của chính nó; ``merged_arcs`` bỏ ``cap_b`` của
    nó, nếu không mỗi chiều bị tính hai lần (sửa đổi PREREG_F8 ngày 5/12). ``lanes:forward`` và
    ``lanes:backward`` theo hướng vẽ con đường trong OSM, mà N0 không cho biết dòng nào bị đảo,
    nên với các cặp này mỗi chiều lấy nửa tổng số làn.
    """
    osm = edges["osm_type"].astype("string").str.lower()
    s_lane = osm.map(lambda value: s_map.get(value, DEFAULT_S_VPH)
                     if pd.notna(value) else DEFAULT_S_VPH).astype(float).to_numpy()
    forward, backward, _, _, _ = directional_lanes(edges, lanes_map, city_medians)
    forward = np.asarray(forward, dtype=float)
    backward = np.asarray(backward, dtype=float)
    u = edges["u"].to_numpy()
    v = edges["v"].to_numpy()
    pairs = set(zip(u.tolist(), v.tolist()))
    has_reverse = np.fromiter(((b, a) in pairs for a, b in zip(u.tolist(), v.tolist())),
                              dtype=bool, count=len(edges))
    oneway = pd.Series(edges["oneway"]).astype("boolean").fillna(False).to_numpy(dtype=bool)
    twin = has_reverse & ~oneway
    half = (forward + backward) / 2.0
    forward = np.where(twin, half, forward)
    return pd.DataFrame({
        "edge_id": edges["edge_id"].to_numpy(),
        "u": edges["u"].to_numpy(),
        "v": edges["v"].to_numpy(),
        "osm_type": edges["osm_type"].to_numpy(),
        "bridge": edges["bridge"].to_numpy(),
        "tunnel": edges["tunnel"].to_numpy(),
        "cap_f": forward * s_lane,
        "cap_b": backward * s_lane,
        "has_reverse": has_reverse,
    })


def merged_arcs(dcap: pd.DataFrame) -> dict:
    """Gộp cạnh song song theo ``(u, v)``, cộng khả năng; giữ danh sách cạnh gốc.

    Chiều ngược ``(v, u)`` chỉ sinh từ ``cap_b`` khi N0 không có sẵn dòng ``(v, u)``.
    """
    arcs: dict = {}
    has_reverse = dcap["has_reverse"] if "has_reverse" in dcap else pd.Series(False, index=dcap.index)
    for row, reverse_listed in zip(dcap.itertuples(index=False), has_reverse.to_numpy(dtype=bool)):
        directions = [(row.u, row.v, row.cap_f)]
        if not reverse_listed:
            directions.append((row.v, row.u, row.cap_b))
        for a, b, cap in directions:
            if not (cap > 0):
                continue
            entry = arcs.setdefault((a, b), {"cap": 0.0, "members": []})
            entry["cap"] += float(cap)
            entry["members"].append((row.edge_id, float(cap), row.osm_type,
                                     row.bridge, row.tunnel))
    return arcs


def incoming_capacity(arcs: dict) -> dict:
    """Tổng khả năng của các đường dẫn vào mỗi nút (cho ``c_v`` của M2b)."""
    incoming: dict = {}
    for (_u, v), entry in arcs.items():
        incoming[v] = incoming.get(v, 0.0) + entry["cap"]
    return incoming


def build_cut_graph(arcs: dict, bien_the: str, signals: set, green: float,
                    incoming: dict) -> nx.DiGraph:
    """Đồ thị có hướng cho M2 (``chi_doan``) hoặc M2b (``co_nut``, tách nút có đèn)."""
    graph = nx.DiGraph()
    if bien_the == "chi_doan":
        for (u, v), entry in arcs.items():
            graph.add_edge(u, v, capacity=entry["cap"])
        return graph
    for (u, v), entry in arcs.items():
        graph.add_edge(("out", u), ("in", v), capacity=entry["cap"])
    for node in {end for key in arcs for end in key}:
        capacity = green * incoming.get(node, 0.0) if node in signals else INF_CAP
        graph.add_edge(("in", node), ("out", node), capacity=capacity)
    return graph


def add_terminals(graph: nx.DiGraph, bien_the: str, zone_a: set, zone_b: set):
    """Nguồn giả nối mọi nút vùng A, đích giả nhận từ mọi nút vùng B (khả năng vô hạn)."""
    source, sink = ("source",), ("sink",)
    present = set(graph.nodes)
    for node in zone_a:
        tail = node if bien_the == "chi_doan" else ("out", node)
        if tail in present:
            graph.add_edge(source, tail, capacity=INF_CAP)
    for node in zone_b:
        head = node if bien_the == "chi_doan" else ("in", node)
        if head in present:
            graph.add_edge(head, sink, capacity=INF_CAP)
    return source, sink


def extract_cut_members(graph: nx.DiGraph, source, sink, arcs: dict, bien_the: str):
    """Lát cắt nhỏ nhất: trả ``(giá trị, danh sách phần tử)``."""
    value, (reachable, _) = nx.minimum_cut(graph, source, sink)
    members = []
    threshold = INF_CAP * 0.5
    for u in reachable:
        for v in graph.successors(u):
            if v in reachable:
                continue
            capacity = graph[u][v]["capacity"]
            if capacity >= threshold:
                continue
            if bien_the == "chi_doan":
                for eid, cap, osm_type, bridge, tunnel in arcs[(u, v)]["members"]:
                    members.append({"edge_id": eid, "node_id": None, "osm_type": osm_type,
                                    "bridge": bridge, "tunnel": tunnel,
                                    "capacity_vph": cap})
            elif (isinstance(u, tuple) and isinstance(v, tuple)
                  and u[0] == "in" and v[0] == "out" and u[1] == v[1]):
                members.append({"edge_id": None, "node_id": u[1], "osm_type": None,
                                "bridge": None, "tunnel": None, "capacity_vph": capacity})
            elif (isinstance(u, tuple) and isinstance(v, tuple)
                  and u[0] == "out" and v[0] == "in"):
                for eid, cap, osm_type, bridge, tunnel in arcs[(u[1], v[1])]["members"]:
                    members.append({"edge_id": eid, "node_id": None, "osm_type": osm_type,
                                    "bridge": bridge, "tunnel": tunnel,
                                    "capacity_vph": cap})
    return float(value), members


def counter_lookup(vc_path: Path) -> dict:
    """``{edge_id: (has_counter, observed_peak_vph)}`` từ ``vc_stations.parquet``."""
    if vc_path is None or not Path(vc_path).exists():
        return {}
    frame = pd.read_parquet(vc_path, columns=["edge_id", "peak_vph"])
    frame = frame.dropna(subset=["edge_id"])
    lookup = {}
    for edge_id, group in frame.groupby("edge_id"):
        peak = pd.to_numeric(group["peak_vph"], errors="coerce").max()
        lookup[edge_id] = (True, float(peak) if pd.notna(peak) else np.nan)
    return lookup


def load_nodes(network_dir: Path, city: str) -> pd.DataFrame | None:
    """Nút N0 của một thành phố; ``None`` nếu chưa có file hoặc thiếu lon/lat."""
    path = network_dir / f"{city.lower()}_nodes.parquet"
    if not path.exists():
        return None
    frame = pd.read_parquet(path)
    if not {"node_id", "lon", "lat"}.issubset(frame.columns):
        return None
    columns = [col for col in ("node_id", "lon", "lat", "highway") if col in frame.columns]
    return frame[columns]


def build_cuts(network_dir: Path, centers: dict, rivers: dict, cities: list,
               s_map: dict, lanes_map: dict, counter: dict, data_version: str,
               green: float, vc_cities: set | None = None):
    """M2/M2b cho các thành phố đợt 1: cặp ``ring`` (mọi TP) và ``river`` (có sông).

    ``vc_cities`` là phạm vi M1/V-C. Thành phố ngoài phạm vi đó không có
    ``vc_stations`` để ghép máy, nên ba cột số máy trong ``cuts_summary.csv`` để
    trống thay vì 0 (0 trong phạm vi là "không có máy trên lát cắt", khác hẳn).
    """
    cut_rows = []
    summary_rows = []
    for city in cities:
        edges = load_edges(network_dir, city)
        nodes = load_nodes(network_dir, city)
        if edges is None or nodes is None:
            print(f"{city}: no N0 network/nodes, cuts skipped")
            continue
        no_counter = vc_cities is not None and city not in vc_cities
        medians = city_lane_medians(edges)
        dcap = directional_capacity(edges, s_map, lanes_map, medians)
        arcs = merged_arcs(dcap)
        if not arcs:
            print(f"{city}: no arc with capacity, cuts skipped")
            continue
        signals = signal_node_ids(network_dir, city)
        incoming = incoming_capacity(arcs)
        edge_geometry = dict(zip(edges["edge_id"], edges.geometry))
        node_xy = dict(zip(nodes["node_id"], zip(nodes["lon"], nodes["lat"])))

        zone_sets = []
        if city in centers:
            lat, lon = centers[city]
            zone_sets.append(("ring", *ring_zone_nodes(nodes, lat, lon)))
        if city in rivers:
            zone_sets.append(("river", *river_zone_nodes(nodes, rivers[city])))

        for zone_pair, zone_a, zone_b in zone_sets:
            if not zone_a or not zone_b:
                print(f"{city} {zone_pair}: empty zone, skipped")
                continue
            for bien_the in ("chi_doan", "co_nut"):
                graph = build_cut_graph(arcs, bien_the, signals, green, incoming)
                source, sink = add_terminals(graph, bien_the, zone_a, zone_b)
                if graph.out_degree(source) == 0 or graph.in_degree(sink) == 0:
                    print(f"{city} {zone_pair} {bien_the}: no connecting path, skipped")
                    continue
                value, members = extract_cut_members(graph, source, sink, arcs, bien_the)
                cut_id = f"{city}:{zone_pair}:{bien_the}"
                observed_sum = 0.0
                n_counter = 0
                for member in members:
                    edge_id = member["edge_id"]
                    has_counter, peak = (counter.get(edge_id, (False, np.nan))
                                         if edge_id is not None else (False, np.nan))
                    if has_counter:
                        n_counter += 1
                        if pd.notna(peak):
                            observed_sum += float(peak)
                    if edge_id is not None:
                        geometry = edge_geometry.get(edge_id)
                    else:
                        xy = node_xy.get(member["node_id"])
                        geometry = Point(xy[0], xy[1]) if xy else None
                    cut_rows.append({
                        "city": city, "cut_id": cut_id, "zone_pair": zone_pair,
                        "bien_the": bien_the, "edge_id": edge_id,
                        "node_id": member["node_id"], "osm_type": member["osm_type"],
                        "bridge": member["bridge"], "tunnel": member["tunnel"],
                        "capacity_vph": float(member["capacity_vph"]),
                        # Ngoài phạm vi M1 thì không biết cạnh có máy hay không: để trống.
                        "has_counter": None if no_counter else bool(has_counter),
                        "observed_peak_vph": float(peak) if pd.notna(peak) else np.nan,
                        "data_version": data_version, "geometry": geometry,
                    })
                summary_rows.append({
                    "city": city, "cut_id": cut_id, "bien_the": bien_the,
                    "max_flow_vph": value, "n_phan_tu": len(members),
                    "n_co_may": np.nan if no_counter else n_counter,
                    "observed_peak_vph": np.nan if no_counter else observed_sum,
                    "ty_le_da_dem": (np.nan if (no_counter or value <= 0)
                                     else observed_sum / value),
                })
                print(f"{city} {zone_pair} {bien_the}: max_flow {value:,.0f} vph, "
                      f"{len(members)} members, {n_counter} with counter")

    if not cut_rows:
        return gpd.GeoDataFrame(columns=CUT_COLUMNS, geometry="geometry", crs=4326), \
            pd.DataFrame(columns=SUMMARY_COLUMNS)
    cuts = gpd.GeoDataFrame(cut_rows, columns=CUT_COLUMNS, geometry="geometry", crs=4326)
    summary = pd.DataFrame(summary_rows, columns=SUMMARY_COLUMNS)
    # Giữ ``n_co_may`` là số nguyên (0, 6, …) và để trống (NA) cho thành phố ngoài
    # phạm vi M1, thay vì ép thành float và in ``0.000000``.
    summary["n_co_may"] = summary["n_co_may"].astype("Int64")
    cuts["has_counter"] = cuts["has_counter"].astype("boolean")
    return cuts, summary


def write_k_factor(k_table: pd.DataFrame, output: Path) -> Path:
    path = output / "k_factor.csv"
    k_table.to_csv(path, index=False, float_format="%.6f")
    return path


def run(input_path: Path, network_dir: Path, output: Path,
        capacity_table: Path | None, cities: list[str], max_distance: float,
        green: float, k_factor_path: Path | None, zurich_year: int,
        hourly_oslo: Path, oslo_stations: Path, hourly_zurich: Path,
        cut_cities: list[str] | None = None, metadata: Path | None = None,
        rivers_path: Path | None = None) -> int:
    data_version = file_fingerprint(input_path)
    output.mkdir(parents=True, exist_ok=True)

    capacity_table = capacity_table or (output / "capacity_table.csv")
    if not capacity_table.exists():
        print(f"missing capacity table: {capacity_table}", file=sys.stderr)
        return 2
    s_map, lanes_map = load_capacity_table(capacity_table)

    if k_factor_path is not None:
        k_table = pd.read_csv(k_factor_path)
        k_table = k_table[K_COLUMNS]
        print(f"K: read {len(k_table)} rows from {k_factor_path}")
    elif hourly_oslo.exists() and oslo_stations.exists() and hourly_zurich.exists():
        oslo_day = load_oslo_hourly(hourly_oslo, oslo_stations)
        zurich_day = load_zurich_hourly(hourly_zurich, zurich_year)
        print(f"hourly: Oslo {oslo_day['station'].nunique()} stations, "
              f"Zurich {zurich_day['station'].nunique()} stations")
        k_table = compute_k_table(oslo_day, zurich_day, network_dir, max_distance)
        if k_table is None:
            k_table = pd.DataFrame(columns=K_COLUMNS)
    else:
        fallback = output / "k_factor.csv"
        if fallback.exists():
            k_table = pd.read_csv(fallback)[K_COLUMNS]
            print(f"K: hourly sources missing, reused {fallback}")
        else:
            k_table = pd.DataFrame(columns=K_COLUMNS)
            print("K: no hourly source and no existing k_factor.csv; V/C for K will be blank",
                  file=sys.stderr)
    write_k_factor(k_table, output)

    traffic = pd.read_parquet(input_path, columns=TRAFFIC_COLUMNS)
    traffic["location_id"] = traffic["location_id"].astype(str)
    traffic = traffic[traffic["metric_type"].isin(TOTAL_METRICS)]
    traffic = traffic[traffic["city"].isin(cities)]

    city_map, pooled_map = k_lookups(k_table)
    frames = []
    for city in cities:
        result = build_vc_city(traffic, city, network_dir, s_map, lanes_map,
                               city_map, pooled_map, max_distance, green,
                               data_version)
        if result is None:
            print(f"{city}: no N0 network, skipped")
            continue
        if result.empty:
            print(f"{city}: no station rows")
            continue
        frames.append(result)
        matched = int(result["edge_id"].notna().sum())
        print(f"{city}: {len(result):,} rows, {matched:,} mapped to N0 edges "
              f"({matched / len(result):.1%})")

    if not frames:
        print("no city has an N0 network; nothing written", flush=True)
        return EXIT_SKIPPED

    vc = pd.concat(frames, ignore_index=True)
    vc = rank_within_city(vc)
    for column in ("lanes_used", "capacity_vph", "k", "peak_vph", "vc_doan",
                   "vc_co_den", "vc_rank_city"):
        vc[column] = pd.to_numeric(vc[column], errors="coerce").astype("float64")
    vc["lanes_imputed"] = vc["lanes_imputed"].astype("boolean")
    vc["co_den"] = vc["co_den"].astype(bool)
    vc = vc[VC_COLUMNS]
    out_path = output / "vc_stations.parquet"
    vc.to_parquet(out_path, index=False)
    print(f"wrote {out_path} ({len(vc):,} rows, data_version {data_version})")

    if cut_cities:
        metadata = Path(metadata) if metadata else DEFAULT_METADATA
        rivers_path = (Path(rivers_path) if rivers_path
                       else output / "sources/osm_rivers.geojson")
        centers = load_city_centers(metadata) if metadata.exists() else {}
        if not centers:
            print(f"cut centers missing: {metadata}", file=sys.stderr)
        rivers = load_rivers(rivers_path) if rivers_path.exists() else {}
        if not rivers:
            print(f"river pairs skipped: {rivers_path} missing (run --fetch-rivers)")
        counter = counter_lookup(out_path)
        cuts, summary = build_cuts(network_dir, centers, rivers, cut_cities,
                                   s_map, lanes_map, counter, data_version, green,
                                   set(cities))
        if cuts.empty:
            print("no cut produced")
        else:
            cuts_path = output / "cuts.parquet"
            cuts.to_parquet(cuts_path, index=False)
            summary.to_csv(output / "cuts_summary.csv", index=False, float_format="%.6f")
            print(f"wrote {cuts_path} ({len(cuts):,} rows) and cuts_summary.csv "
                  f"({len(summary)} cuts)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--input", type=Path, default=None,
                        help="traffic_clean.parquet hiện hành")
    parser.add_argument("--network", type=Path, default=None,
                        help="thư mục chứa <city>_{edges,nodes}.parquet")
    parser.add_argument("--output", type=Path, required=True,
                        help="thư mục đầu ra (k_factor.csv, vc_stations.parquet, cuts)")
    parser.add_argument("--capacity-table", type=Path, default=None,
                        help="mặc định <output>/capacity_table.csv")
    parser.add_argument("--cities", nargs="+", default=DEFAULT_CITIES)
    parser.add_argument("--max-distance", type=float, default=MAX_DISTANCE_M,
                        help="ngưỡng ghép trạm–cạnh N0 (m), mặc định 20")
    parser.add_argument("--g", type=float, default=G_GREEN,
                        help="tỷ lệ đèn xanh mỗi pha, mặc định 0,45")
    parser.add_argument("--k-factor", type=Path, default=None,
                        help="đọc K sẵn thay vì tính từ raw theo giờ")
    parser.add_argument("--zurich-year", type=int, default=2024)
    parser.add_argument("--hourly-oslo", type=Path, default=DEFAULT_HOURLY_OSLO)
    parser.add_argument("--oslo-stations", type=Path, default=DEFAULT_OSLO_STATIONS)
    parser.add_argument("--hourly-zurich", type=Path, default=DEFAULT_HOURLY_ZURICH)
    parser.add_argument("--cut-cities", nargs="+", default=CUT_CITIES,
                        help="thành phố chạy M2/M2b (mặc định 4 TP đợt 1)")
    parser.add_argument("--no-cuts", action="store_true",
                        help="bỏ bước lát cắt nhỏ nhất (M2, M2b)")
    parser.add_argument("--metadata", type=Path, default=DEFAULT_METADATA,
                        help="cities_metadata.csv (tâm thành phố cho vành đai)")
    parser.add_argument("--rivers", type=Path, default=None,
                        help="geojson đường sông; mặc định <output>/sources/osm_rivers.geojson")
    parser.add_argument("--fetch-rivers", action="store_true",
                        help="tải đường sông OSM một lần rồi thoát (không gọi mạng lúc chạy)")
    args = parser.parse_args(argv)

    if args.fetch_rivers:
        fetch_rivers(load_city_centers(args.metadata), args.output)
        return 0
    if args.input is None or args.network is None:
        parser.error("--input and --network are required unless --fetch-rivers")
    cut_cities = [] if args.no_cuts else args.cut_cities
    return run(args.input, args.network, args.output, args.capacity_table,
               args.cities, args.max_distance, args.g, args.k_factor,
               args.zurich_year, args.hourly_oslo, args.oslo_stations,
               args.hourly_zurich, cut_cities, args.metadata, args.rivers)


if __name__ == "__main__":
    sys.exit(main())
