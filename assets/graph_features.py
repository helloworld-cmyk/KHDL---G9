"""Đặc trưng đồ thị cho trạm (DU-2.2, kế hoạch 6.2 bước B).

Theo kế hoạch, việc dựng đồ thị và tính betweenness vẫn làm **offline** (GraphML
80–96 MiB, Overpass chậm). Lệnh trong pipeline chỉ **nối** các đặc trưng đã tính
với ``traffic_clean.parquet`` mới rồi ghi lại ``data_version``.

Đầu vào đặc trưng đã tính là bảng cạnh mỗi thành phố ``edges_<slug>.parquet``
(cột ``u``, ``v``, ``key``, ``osmids``, ``length``, ``geometry`` và 7 cột đặc
trưng; xem ``EDGE_COLS``). Đầu ra là ``graph_features.parquet``, mỗi ``(city,
location_id)`` đúng một dòng, kể cả vị trí không nối được với đồ thị.

    python -m assets.graph_features --input <traffic_clean.parquet> \
        --output <thư mục> [--graph-source <thư mục>]

Thành phố **chưa có đồ thị** thì không có dòng nào trong đầu ra và không làm
pipeline dừng; nếu không thành phố nào có đồ thị thì trả mã 10 kèm một dòng lý do.

Lưu ý vùng tải: đồ thị N0 (``data/network/``) dùng vùng của Thái (GHSL FUA + 2 km
giao bao lồi trạm + 5 km), khác vùng của Team 4 (FUA + buffer 2 km), nên đặc trưng
tính lại sẽ khác bản cũ; xem README của thư mục đầu ra.

Mã thoát (3B.3): ``0`` thành công · ``10`` không thành phố nào có đồ thị (một dòng
lý do ra stdout) · số khác là lỗi.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import sys
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from pyproj import Transformer

EXIT_SKIPPED = 10

REPO_ROOT = Path(__file__).resolve().parents[1]
# Thư mục cache đặc trưng cạnh đã tính offline (mỗi thành phố một file).
DEFAULT_GRAPH_SOURCE = REPO_ROOT / "outputs" / "graph" / "cache" / "gd2"

FEATURE_COLS = [
    "betweenness_length",
    "betweenness_time",
    "betweenness_local_2km",
    "betweenness_local_5km",
    "degree_avg",
    "closeness_avg",
    "intersection_density_300m",
]
REQUIRED_COLS = [
    "city", "location_id", *FEATURE_COLS, "graph_match_status", "data_version",
]
EXTRA_COLS = [
    "lon", "lat", "osm_type", "flow_scope", "direction",
    "n_edges_matched", "matched_osmids", "direction_mode",
]
EDGE_COLS = ["u", "v", "key", "osmids", "length", "geometry", *FEATURE_COLS]

INBOUND_DIRECTIONS = {"einwärts", "inbound", "in", "towards_center", "toward_center"}
OUTBOUND_DIRECTIONS = {"auswärts", "outbound", "out", "away_from_center"}

TRAFFIC_COLUMNS = [
    "city", "location_id", "osmid", "flow_scope", "direction",
    "osm_type", "lon", "lat", "year",
]


def file_fingerprint(path: Path, n: int = 12) -> str:
    """12 ký tự đầu SHA-256 của file (quy ước python, 3B.4)."""
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()[:n]


def normalize_osmids(value):
    """Chuẩn hoá osmid về danh sách chuỗi chữ số, bỏ trùng, sắp xếp."""
    if value is None:
        return []
    if isinstance(value, str) and value.startswith("["):
        try:
            value = ast.literal_eval(value)
        except (ValueError, SyntaxError):
            pass
    if isinstance(value, (list, tuple, set, np.ndarray)):
        values = list(value)
    else:
        values = [value]
    out = []
    for item in values:
        if item is None:
            continue
        try:
            if pd.isna(item):
                continue
        except (TypeError, ValueError):
            pass
        text = str(item).strip()
        if text.endswith(".0"):
            text = text[:-2]
        if text and text.lower() not in {"nan", "none", ""}:
            out.append(text)
    return sorted(set(out))


def read_edge_table(path: Path) -> gpd.GeoDataFrame:
    """Đọc bảng cạnh đã tính đặc trưng; kiểm cột bắt buộc."""
    edges = gpd.read_parquet(path)
    missing = [col for col in EDGE_COLS if col not in edges.columns]
    if missing:
        raise ValueError(f"{path.name} thiếu cột {missing}")
    return edges


def node_xy_from_edges(edges: gpd.GeoDataFrame) -> dict:
    """Toạ độ nút (EPSG:3035) suy từ hai đầu mút hình học của mỗi cạnh."""
    geom = edges.to_crs(3035).geometry
    node_xy: dict = {}
    for u, v, line in zip(edges["u"], edges["v"], geom):
        if line is None or line.is_empty:
            continue
        coords = np.asarray(line.coords)
        node_xy[u] = (float(coords[0][0]), float(coords[0][1]))
        node_xy[v] = (float(coords[-1][0]), float(coords[-1][1]))
    return node_xy


def traffic_location_frame(traffic: pd.DataFrame, city: str):
    """Mọi cặp ``(location_id, osmid)`` khác nhau + giữ mọi vị trí của thành phố."""
    d = traffic[traffic["city"].eq(city)].sort_values(["location_id", "year"])

    def first_non_null(series):
        s = series.dropna()
        return s.iloc[0] if len(s) else np.nan

    loc = d.groupby("location_id", as_index=False).agg(
        osmid=("osmid", first_non_null),
        flow_scope=("flow_scope", first_non_null),
        direction=("direction", first_non_null),
        osm_type=("osm_type", first_non_null),
        lon=("lon", "first"),
        lat=("lat", "first"),
        n_rows=("osmid", "size"),
    )
    loc["location_id"] = loc["location_id"].astype(str)

    pairs = d[["location_id", "osmid"]].dropna(subset=["osmid"]).copy()
    pairs["location_id"] = pairs["location_id"].astype(str)
    pairs["osmid"] = pairs["osmid"].map(
        lambda value: normalize_osmids(value)[0] if normalize_osmids(value) else None
    )
    pairs = pairs.dropna(subset=["osmid"]).drop_duplicates()
    return loc, pairs


def explode_edge_osmids(edges: gpd.GeoDataFrame) -> pd.DataFrame:
    """Explode cột ``osmids`` rồi đổi sang chuỗi (một cạnh gộp nhiều way)."""
    e = edges[["u", "v", "key", "osmids", "length", *FEATURE_COLS]].copy()
    e["osmid"] = e["osmids"].str.split(";")
    e = e.explode("osmid")
    e = e[e["osmid"].notna() & e["osmid"].ne("")]
    e["osmid"] = e["osmid"].astype(str)
    return e


def join_edges(pairs: pd.DataFrame, edge_frame: pd.DataFrame) -> pd.DataFrame:
    """Nối hai bảng theo ``osmid``; bỏ trùng ``(location_id, u, v, key)``."""
    merged = pairs.merge(edge_frame, on="osmid", how="inner")
    return merged.drop_duplicates(subset=["location_id", "u", "v", "key"])


def resolve_one_direction(merged: pd.DataFrame, loc: pd.DataFrame, node_xy: dict):
    """Lọc cạnh đúng chiều cho ``flow_scope = one_direction``.

    So hướng ``u -> v`` của cạnh với vector tới/rời tâm các điểm đo (EPSG:3035).
    Hướng khác hoặc không xác định: giữ cả hai chiều, ghi ``fallback_both``.
    """
    transformer = Transformer.from_crs(4326, 3035, always_xy=True)
    loc_xy = {
        row.location_id: transformer.transform(float(row.lon), float(row.lat))
        for row in loc.itertuples()
        if pd.notna(row.lon) and pd.notna(row.lat)
    }
    if loc_xy:
        center_x = float(np.median([p[0] for p in loc_xy.values()]))
        center_y = float(np.median([p[1] for p in loc_xy.values()]))
    else:
        center_x = center_y = np.nan

    loc_meta = loc.set_index("location_id")
    direction_modes: dict = {}
    drop_idx = []
    if not merged.empty:
        for loc_id, group in merged.groupby("location_id"):
            meta = loc_meta.loc[loc_id]
            flow_scope = str(meta.get("flow_scope", ""))
            direction = str(meta.get("direction", "")).lower()
            if flow_scope != "one_direction":
                direction_modes[loc_id] = "not_applicable"
                continue
            if direction in {"nan", "none", ""}:
                direction_modes[loc_id] = "no_direction_info"
                continue
            if direction not in INBOUND_DIRECTIONS and direction not in OUTBOUND_DIRECTIONS:
                direction_modes[loc_id] = "fallback_both"
                continue
            if loc_id not in loc_xy or not np.isfinite(center_x):
                direction_modes[loc_id] = "fallback_both"
                continue
            lx, ly = loc_xy[loc_id]
            if direction in INBOUND_DIRECTIONS:
                ref_x, ref_y = center_x - lx, center_y - ly
            else:
                ref_x, ref_y = lx - center_x, ly - center_y
            ref_norm = float(np.hypot(ref_x, ref_y))
            if ref_norm == 0:
                direction_modes[loc_id] = "fallback_both"
                continue
            cosines = []
            for _, edge_row in group.iterrows():
                if edge_row["u"] not in node_xy or edge_row["v"] not in node_xy:
                    cosines.append(0.0)
                    continue
                ux, uy = node_xy[edge_row["u"]]
                vx, vy = node_xy[edge_row["v"]]
                ex, ey = vx - ux, vy - uy
                edge_norm = float(np.hypot(ex, ey))
                cosines.append(
                    0.0
                    if edge_norm == 0
                    else (ex * ref_x + ey * ref_y) / (edge_norm * ref_norm)
                )
            group = group.assign(_cos=cosines)
            selected = group.loc[group["_cos"] > 0.0]
            if selected.empty:
                direction_modes[loc_id] = "fallback_both"
            else:
                direction_modes[loc_id] = "resolved"
                drop_idx.extend(group.index.difference(selected.index))
        if drop_idx:
            merged = merged.drop(index=drop_idx)
    return merged, direction_modes


def aggregate_weighted(merged: pd.DataFrame, direction_modes: dict | None = None) -> pd.DataFrame:
    """Gộp về ``(city, location_id)`` bằng trung bình có trọng số ``length``."""
    direction_modes = direction_modes or {}
    agg_rows = []
    if not merged.empty:
        for loc_id, group in merged.groupby("location_id"):
            group = group.drop_duplicates(subset=["u", "v", "key"])
            rec = {
                "location_id": loc_id,
                "n_edges_matched": int(len(group)),
                "matched_osmids": ";".join(sorted(group["osmid"].astype(str).unique())),
                "direction_mode": direction_modes.get(loc_id, "not_applicable"),
            }
            for col in FEATURE_COLS:
                values = pd.to_numeric(group[col], errors="coerce").to_numpy(dtype=float)
                weights = pd.to_numeric(group["length"], errors="coerce").to_numpy(dtype=float)
                mask = np.isfinite(values) & np.isfinite(weights) & (weights > 0)
                rec[col] = (
                    float(np.average(values[mask], weights=weights[mask]))
                    if mask.any()
                    else np.nan
                )
            agg_rows.append(rec)
    return pd.DataFrame(agg_rows)


def attach_status(loc: pd.DataFrame, matched: pd.DataFrame, pairs: pd.DataFrame,
                  city: str, data_version: str) -> pd.DataFrame:
    """Nối lại danh sách vị trí và gán ``graph_match_status``."""
    out = loc.copy()
    if not matched.empty:
        out = out.merge(matched, on="location_id", how="left")
    for col in ["n_edges_matched", "matched_osmids", "direction_mode", *FEATURE_COLS]:
        if col not in out.columns:
            out[col] = np.nan
    out["n_edges_matched"] = out["n_edges_matched"].fillna(0).astype(int)
    out["direction_mode"] = out["direction_mode"].fillna("no_match")

    has_osmid = out["location_id"].isin(set(pairs["location_id"]))
    if matched.empty:
        is_matched = pd.Series(False, index=out.index)
    else:
        is_matched = out["location_id"].isin(set(matched["location_id"]))
    out["graph_match_status"] = np.select(
        [~has_osmid, has_osmid & ~is_matched],
        ["no_osmid", "osmid_not_in_graph"],
        default="matched",
    )
    out["city"] = city
    out["data_version"] = data_version

    for col in REQUIRED_COLS + EXTRA_COLS:
        if col not in out.columns:
            out[col] = np.nan
    return out[REQUIRED_COLS + EXTRA_COLS].copy()


def match_city(traffic: pd.DataFrame, city: str, edges: gpd.GeoDataFrame,
               data_version: str):
    """Nối đặc trưng cạnh với các vị trí của một thành phố."""
    loc, pairs = traffic_location_frame(traffic, city)
    e = explode_edge_osmids(edges)
    merged = join_edges(pairs, e)
    node_xy = node_xy_from_edges(edges)
    merged, direction_modes = resolve_one_direction(merged, loc, node_xy)
    matched = aggregate_weighted(merged, direction_modes)
    out = attach_status(loc, matched, pairs, city, data_version)
    metrics = {
        "city": city,
        "locations": int(len(out)),
        "matched": int(out["graph_match_status"].eq("matched").sum()),
        "no_osmid": int(out["graph_match_status"].eq("no_osmid").sum()),
        "osmid_not_in_graph": int(out["graph_match_status"].eq("osmid_not_in_graph").sum()),
        "direction_resolved": int(out["direction_mode"].eq("resolved").sum()),
        "direction_fallback_both": int(out["direction_mode"].eq("fallback_both").sum()),
    }
    rate = metrics["matched"] / metrics["locations"] if metrics["locations"] else 0.0
    metrics["match_rate"] = round(rate, 4)
    return out, metrics


def available_cities(graph_source: Path) -> list[str]:
    """Thành phố có bảng cạnh ``edges_<slug>.parquet`` trong nguồn đồ thị."""
    cities = []
    for path in sorted(graph_source.glob("edges_*.parquet")):
        slug = path.stem[len("edges_"):]
        cities.append(slug)
    return cities


def write_readme(output: Path, data_version: str, graph_source: Path,
                 metrics: list[dict], skipped: list[str]) -> None:
    lines = [
        "# Đặc trưng đồ thị (bước `graph`, DU-2.2)",
        "",
        "Sinh bởi `python -m assets.graph_features`. Bước này **chỉ nối** đặc trưng",
        "cạnh đã tính offline với `traffic_clean.parquet` mới rồi ghi lại",
        "`data_version`; không dựng đồ thị, không tính betweenness.",
        "",
        f"- Nguồn đặc trưng cạnh (offline): `{graph_source}`",
        f"- `data_version` = `{data_version}` (12 ký tự đầu SHA-256 của `traffic_clean.parquet`).",
        "- Thành phố chưa có đồ thị thì không có dòng nào trong `graph_features.parquet`.",
        "- Đầu ra: `graph_features.parquet`, mỗi `(city, location_id)` một dòng.",
        "",
        "## Lưu ý vùng tải (khác Team 4)",
        "",
        "Đồ thị N0 (`data/network/`, do Thái xuất) dùng vùng **GHSL FUA 2015 + 2 km",
        "giao với bao lồi các trạm AADT + 5 km** (EPSG:3035). Team 4 dùng FUA + buffer",
        "2 km. Vùng khác nhau nên đặc trưng tính lại trên N0 sẽ **khác bản Team 4**",
        "(số nút/cạnh, betweenness, mật độ giao lộ). Bảng dưới là kết quả của nguồn",
        "đồ thị đang dùng.",
        "",
        "| Thành phố | Vị trí | Matched | Tỷ lệ | no_osmid | osmid_not_in_graph |",
        "|---|---|---|---|---|---|",
    ]
    for m in metrics:
        lines.append(
            f"| {m['city']} | {m['locations']} | {m['matched']} | "
            f"{m['match_rate']:.1%} | {m['no_osmid']} | {m['osmid_not_in_graph']} |"
        )
    if skipped:
        lines += ["", "Thành phố không có đồ thị (bỏ qua): " + ", ".join(skipped) + "."]
    lines += [
        "",
        f"Cập nhật: {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} (UTC).",
        "",
    ]
    (output / "README.md").write_text("\n".join(lines), encoding="utf-8")


def run(input_path: Path, output: Path, graph_source: Path,
        cities: list[str] | None = None) -> int:
    data_version = file_fingerprint(input_path)
    traffic = pd.read_parquet(input_path, columns=TRAFFIC_COLUMNS)
    traffic["location_id"] = traffic["location_id"].astype(str)

    output.mkdir(parents=True, exist_ok=True)

    source_cities = available_cities(graph_source)
    if cities:
        wanted = [c.lower() for c in cities]
        source_cities = [s for s in source_cities if s in wanted]
    # Chỉ giữ thành phố vừa có đồ thị vừa có trạm trong traffic_clean.
    traffic_cities = set(traffic["city"].dropna().str.lower())
    graph_cities = [s for s in source_cities if s in traffic_cities]
    skipped = sorted(set(traffic_cities) - set(graph_cities))

    if not graph_cities:
        print(
            f"no city has a graph in {graph_source}; nothing written "
            f"(data_version {data_version})"
        )
        write_readme(output, data_version, graph_source, [], skipped)
        return EXIT_SKIPPED

    frames = []
    metrics = []
    for slug in graph_cities:
        city = next(
            (c for c in traffic["city"].dropna().unique() if c.lower() == slug), slug
        )
        edges = read_edge_table(graph_source / f"edges_{slug}.parquet")
        out, city_metrics = match_city(traffic, city, edges, data_version)
        frames.append(out)
        metrics.append(city_metrics)
        print(
            f"{city}: {city_metrics['matched']}/{city_metrics['locations']} matched "
            f"({city_metrics['match_rate']:.1%})"
        )

    features = pd.concat(frames, ignore_index=True)
    features["city"] = features["city"].astype(str)
    features["location_id"] = features["location_id"].astype(str)
    for col in FEATURE_COLS:
        features[col] = pd.to_numeric(features[col], errors="coerce")
    features = features[REQUIRED_COLS + EXTRA_COLS]

    if features.duplicated(["city", "location_id"]).any():
        dup = features.loc[features.duplicated(["city", "location_id"], keep=False),
                           ["city", "location_id"]]
        raise ValueError(f"trùng (city, location_id):\n{dup.head()}")

    out_path = output / "graph_features.parquet"
    features.to_parquet(out_path, index=False)
    write_readme(output, data_version, graph_source, metrics, skipped)
    print(
        f"wrote {out_path} ({len(features):,} rows, {features['city'].nunique()} cities, "
        f"data_version {data_version})"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--input", type=Path, required=True,
                        help="traffic_clean.parquet hiện hành")
    parser.add_argument("--output", type=Path, required=True,
                        help="thư mục đầu ra cho graph_features.parquet")
    parser.add_argument("--graph-source", type=Path, default=DEFAULT_GRAPH_SOURCE,
                        help="thư mục chứa edges_<slug>.parquet (đặc trưng cạnh đã tính)")
    parser.add_argument("--cities", nargs="+", default=None,
                        help="chỉ xử lý các thành phố này (mặc định: mọi thành phố có đồ thị)")
    args = parser.parse_args(argv)

    return run(args.input, args.output, args.graph_source, args.cities)


if __name__ == "__main__":
    sys.exit(main())
