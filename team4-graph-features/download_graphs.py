#!/usr/bin/env python3
"""Tải graphml OSMnx (bản gốc, chưa thêm speed/travel_time) cho Team 4.

Mặc định tải 3 thành phố Zurich, Oslo, Hamburg vào
`team4-graph-features/outputs/graph/cache/graph_before/`.

Ví dụ:
    python team4-graph-features/download_graphs.py
    python team4-graph-features/download_graphs.py --cities Zurich --force
    python team4-graph-features/download_graphs.py --buffer-m 2000
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import geopandas as gpd
import osmnx as ox

try:
    import osmnx._http as ox_http

    # OSMnx ghim DNS vào một IP cố định trước mỗi truy vấn; trên macOS việc này
    # có thể làm kết nối bị từ chối dù server còn IP khác hoạt động.
    ox_http._config_dns = lambda url: None
except Exception:
    pass

DEFAULT_CITIES = ["Zurich", "Oslo", "Hamburg"]
OVERPASS_URLS = [
    "https://lz4.overpass-api.de/api",
    "https://overpass-api.de/api",
    "https://maps.mail.ru/osm/tools/overpass/api",
    "https://overpass.private.coffee/api",
    "https://overpass.kumi.systems/api",
]


def get_root() -> Path:
    return Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Tải graphml gốc vào cache/graph_before."
    )
    parser.add_argument(
        "--cities",
        nargs="+",
        default=DEFAULT_CITIES,
        help="Danh sách thành phố (mặc định: Zurich Oslo Hamburg)",
    )
    parser.add_argument(
        "--buffer-m",
        type=float,
        default=2_000,
        help="Buffer quanh FUA, tính bằng mét trong EPSG:3035 (mặc định: 2000)",
    )
    parser.add_argument(
        "--network-type",
        default="drive",
        help="Loại mạng OSMnx (mặc định: drive)",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Thư mục đích (mặc định: outputs/graph/cache/graph_before)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Tải lại và ghi đè cả khi graphml đã tồn tại",
    )
    return parser.parse_args()


def fua_polygon(gpkg_path: Path, city: str, buffer_m: float):
    fua = gpd.read_file(gpkg_path)
    row = fua.loc[fua["eFUA_name"].eq(city)]
    if len(row) != 1:
        raise ValueError(
            f"eFUA_name == {city!r} phải khớp đúng 1 dòng, nhận được {len(row)}"
        )
    polygon = row.to_crs(3035).buffer(buffer_m).to_crs(4326).union_all()
    return row.iloc[0], polygon


def download_city(
    city: str,
    polygon,
    out_path: Path,
    network_type: str,
    simplify: bool,
) -> dict:
    last_error = None
    for url in OVERPASS_URLS:
        ox.settings.overpass_url = url
        for attempt in range(1, 3):
            try:
                print(f"[{city}] tải từ {url} (lần {attempt}/2)...", flush=True)
                started = time.perf_counter()
                graph = ox.graph_from_polygon(
                    polygon, network_type=network_type, simplify=simplify
                )
                seconds = time.perf_counter() - started
                last_error = None
                break
            except Exception as exc:
                last_error = exc
                print(
                    f"[{city}] lỗi {type(exc).__name__}: {exc}",
                    flush=True,
                )
                if attempt < 2:
                    time.sleep(20 * attempt)
        if last_error is None:
            break

    if last_error is not None:
        raise RuntimeError(
            f"Không tải được đồ thị {city} từ các Overpass mirror"
        ) from last_error

    tmp_path = out_path.with_suffix(".tmp.graphml")
    ox.save_graphml(graph, tmp_path)
    tmp_path.replace(out_path)

    info = {
        "city": city,
        "path": str(out_path),
        "nodes": graph.number_of_nodes(),
        "edges": graph.number_of_edges(),
        "overpass_url": ox.settings.overpass_url,
        "download_seconds": round(seconds, 1),
        "size_mib": round(out_path.stat().st_size / 1024**2, 1),
    }
    print(
        f"[{city}] xong: {info['nodes']:,} nút | {info['edges']:,} cạnh | "
        f"{info['size_mib']:,} MiB | {info['download_seconds']:,} giây",
        flush=True,
    )
    return info


def main() -> None:
    args = parse_args()
    root = get_root()
    gpkg_path = (
        root
        / "assets"
        / "GHS_FUA_UCDB2015_GLOBE_R2019A_54009_1K_V1_0"
        / "GHS_FUA_UCDB2015_GLOBE_R2019A_54009_1K_V1_0.gpkg"
    )
    out_dir = args.out_dir or (
        root / "team4-graph-features" / "outputs" / "graph" / "cache" / "graph_before"
    )
    osmnx_cache_dir = (
        root / "team4-graph-features" / "outputs" / "graph" / "cache" / "osmnx"
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    osmnx_cache_dir.mkdir(parents=True, exist_ok=True)

    ox.settings.cache_folder = str(osmnx_cache_dir)
    ox.settings.use_cache = True
    ox.settings.requests_timeout = 600
    ox.settings.log_console = True

    print(f"ROOT: {root}")
    print(f"Đích: {out_dir.relative_to(root)}")
    print(f"Cache OSMnx: {osmnx_cache_dir.relative_to(root)}")
    print(f"Thành phố: {', '.join(args.cities)}")
    print(
        f"buffer={args.buffer_m:,.0f} m | network_type={args.network_type} | "
        f"simplify=True | force={args.force}",
        flush=True,
    )

    results = []
    for city in args.cities:
        slug = city.lower().replace(" ", "_")
        out_path = out_dir / f"road_graph_{slug}.graphml"
        if out_path.exists() and not args.force:
            print(
                f"[{city}] đã có {out_path.name} "
                f"({out_path.stat().st_size / 1024**2:,.1f} MiB) — bỏ qua",
                flush=True,
            )
            results.append({"city": city, "path": str(out_path), "skipped": True})
            continue

        _, polygon = fua_polygon(gpkg_path, city, args.buffer_m)
        results.append(
            download_city(
                city,
                polygon,
                out_path,
                network_type=args.network_type,
                simplify=True,
            )
        )

    print("\nTổng kết:")
    for item in results:
        status = "bỏ qua" if item.get("skipped") else "đã tải"
        print(f"  - {item['city']:<8} {status:<7} {item['path']}")


if __name__ == "__main__":
    main()