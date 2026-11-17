"""Bước 6: đặc trưng mạng đường (KHÔNG dùng nhãn) — betweenness xấp xỉ k mẫu + mật độ đường 1 km.

Vùng (người dùng chốt 2026-11-15, phương án a): (FUA GHSL 2015 + đệm 2 km) GIAO (bao lồi các máy của TP
+ đệm 5 km), EPSG:3035. Chỉ dùng tọa độ máy, không dùng nhãn. Lý do: FUA Paris/London/Milan quá lớn
(Milan hết bộ nhớ khi tải), máy chỉ nằm trong phần nhỏ của FUA. osmnx network_type="drive", simplify=True.
Betweenness cạnh: nx.edge_betweenness_centrality(DiGraph, k=K, weight="travel_time", seed=42).
Trọng số CHỈ là thời gian đi (từ tốc độ OSM), tuyệt đối không dùng lưu lượng (TN 4.5).
Giá trị thô phụ thuộc kích thước đồ thị → thêm hạng phần trăm trong thành phố (so được giữa TP).
"""
from __future__ import annotations

import glob
import json
import time
from pathlib import Path

import geopandas as gpd
import networkx as nx
import numpy as np
import pandas as pd
from shapely.geometry import Point
from shapely.strtree import STRtree

from team6.de_thi import ten_thanh_pho_de_thi
from team6.du_lieu import ROOT

K = 50  # người dùng chốt 2026-11-15 (Rennes k=200 mất 144 s; TN 4.x: k=25 Spearman 0,93)
NGUONG_KHOP_M = 50  # không khớp osmid và cạnh gần nhất > 50 m → NaN + cờ (người dùng chốt)
SEED = 42
DEM_M = 2000
DEM_BAO_LOI_M = 5000  # = cỡ ô CV, chống hiệu ứng mép cho betweenness
BAN_KINH_MAT_DO_M = 1000
NETWORK_TYPE = "drive"
FUA_GPKG = Path(glob.glob(str(ROOT / "datasets" / "_shared" / "geography" / "GHS_FUA_*.gpkg"))[0])
CACHE = ROOT / "outputs" / "buoc_06" / "cache"
OVERPASS_URLS = ["https://overpass-api.de/api", "https://lz4.overpass-api.de/api",
                 "https://overpass.kumi.systems/api", "https://maps.mail.ru/osm/tools/overpass/api"]
# tên TP trong dữ liệu → (eFUA_name, mã nước ISO3 hợp lệ). Geneva có 2 mảnh (CHE + FRA) → gộp.
FUA_TEN = {"Geneva": ("Geneva", ["CHE", "FRA"])}
ISO3 = {"United Kingdom": "GBR", "France": "FRA", "Spain": "ESP", "Germany": "DEU", "Czechia": "CZE",
        "Norway": "NOR", "Ireland": "IRL", "Switzerland": "CHE", "Denmark": "DNK", "Luxembourg": "LUX",
        "Austria": "AUT", "Italy": "ITA", "Portugal": "PRT"}


MO_DE_THI = False  # chỉ Bước 10 (sau câu "Mở đề thi cuối – Bước 10") được đặt True


def _chan_de_thi(city: str) -> None:
    if not MO_DE_THI and city.strip().casefold() == ten_thanh_pho_de_thi().casefold():
        raise PermissionError("Thành phố đề thi: chỉ được tải ở Bước 10 sau câu 'Mở đề thi cuối – Bước 10'.")


def vung_fua(city: str, country: str, pts3035=None) -> tuple[object, dict]:
    """Polygon (FUA + đệm 2 km) ∩ (bao lồi máy + đệm 5 km) (EPSG:4326) và thông tin diện tích.
    pts3035 = None → chỉ FUA + đệm 2 km."""
    _chan_de_thi(city)
    ten, nuoc = FUA_TEN.get(city, (city, [ISO3[country]]))
    f = gpd.read_file(FUA_GPKG, where=f"eFUA_name = '{ten}'")
    f = f[f.Cntry_ISO.isin(nuoc)]
    if f.empty:
        raise ValueError(f"Không thấy FUA {ten!r} ({nuoc})")
    f3035 = f.to_crs(3035)
    goc = f3035.geometry.union_all()
    dem = goc.buffer(DEM_M)
    info = {"eFUA_name": ten, "so_manh": int(len(f)), "fua_km2": round(goc.area / 1e6, 1),
            "fua_dem_km2": round(dem.area / 1e6, 1), "dem_m": DEM_M}
    vung = dem
    if pts3035 is not None:
        from shapely.geometry import MultiPoint
        vung = dem.intersection(MultiPoint(list(pts3035)).convex_hull.buffer(DEM_BAO_LOI_M))
        info.update(dem_bao_loi_m=DEM_BAO_LOI_M, vung_km2=round(vung.area / 1e6, 1))
    return gpd.GeoSeries([vung], crs=3035).to_crs(4326).iloc[0], {**info, "_goc_3035": goc}


def tai_do_thi(city: str, poly, ep_tai: bool = False):
    import osmnx as ox
    _chan_de_thi(city)
    CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / f"vung_{city.lower()}.graphml"
    p_fua = CACHE / f"do_thi_{city.lower()}.graphml"  # bản cũ tải cả FUA + 2 km (chứa trọn vùng mới)
    info = {"file": str(p.relative_to(ROOT))}
    if p.exists() and not ep_tai:
        t = time.perf_counter(); G = ox.load_graphml(p)
        info.update(nguon="graphml (đọc lại)", giay_doc=round(time.perf_counter() - t, 1))
        return G, info
    if p_fua.exists() and not ep_tai:
        t = time.perf_counter()
        G = ox.truncate.truncate_graph_polygon(ox.load_graphml(p_fua), poly)
        ox.save_graphml(G, p)
        info.update(nguon=f"cắt từ {p_fua.name}", giay_doc=round(time.perf_counter() - t, 1))
        return G, info
    ox.settings.use_cache = True
    ox.settings.cache_folder = str(CACHE / "osmnx_http")
    ox.settings.requests_timeout = 600
    loi = None
    for url in OVERPASS_URLS:
        ox.settings.overpass_url = url
        for lan in (1, 2):
            try:
                t = time.perf_counter()
                G = ox.graph_from_polygon(poly, network_type=NETWORK_TYPE, simplify=True)
                info.update(nguon="Overpass", overpass_url=url, giay_tai=round(time.perf_counter() - t, 1),
                            ngay_tai_utc=pd.Timestamp.utcnow().strftime("%Y-%m-%d %H:%M"))
                G = ox.add_edge_speeds(G, fallback=50)
                G = ox.add_edge_travel_times(G)
                ox.save_graphml(G, p)
                return G, info
            except Exception as e:  # 429/502/timeout
                loi = e
                print(f"[{city}] {url} lần {lan} lỗi: {type(e).__name__}: {str(e)[:200]}", flush=True)
                time.sleep(15 * lan)
    raise RuntimeError(f"Tải đồ thị {city} thất bại: {loi}")


def betweenness(G, k: int = K, seed: int = SEED) -> tuple[pd.DataFrame, dict]:
    """Edge betweenness trên DiGraph (gộp cạnh song song lấy travel_time nhỏ nhất)."""
    D = nx.DiGraph()
    for u, v, d in G.edges(data=True):
        tt = float(d.get("travel_time", np.nan))
        if u == v or not np.isfinite(tt):
            continue
        if not D.has_edge(u, v) or tt < D[u][v]["travel_time"]:
            D.add_edge(u, v, travel_time=tt)
    t = time.perf_counter()
    bc = nx.edge_betweenness_centrality(D, k=min(k, D.number_of_nodes()), weight="travel_time", seed=seed)
    giay = time.perf_counter() - t
    s = pd.Series(bc, name="bc")
    s.index = pd.MultiIndex.from_tuples(s.index, names=["u", "v"])
    df = s.reset_index()
    df["bc_pct"] = df.bc.rank(pct=True)
    return df, {"k": k, "seed": seed, "weight": "travel_time", "n_canh_digraph": D.number_of_edges(),
                "n_nut": D.number_of_nodes(), "giay_betweenness": round(giay, 1)}


def _canh_gdf(G) -> gpd.GeoDataFrame:
    import osmnx as ox
    e = ox.convert.graph_to_gdfs(G, nodes=False, fill_edge_geometry=True).reset_index()
    e = e[["u", "v", "key", "osmid", "length", "geometry"]].copy()
    return e.to_crs(3035)


def gan_cho_may(may: pd.DataFrame, G, bc: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """may: location_id, osmid, lon, lat (1 thành phố). Trả betweenness + mật độ đường cho từng máy."""
    e = _canh_gdf(G).merge(bc, on=["u", "v"], how="left")
    e["bc"] = e.bc.fillna(0.0); e["bc_pct"] = e.bc_pct.fillna(0.0)
    # osmid → các cạnh (osmid của cạnh có thể là list)
    ex = e[["osmid", "bc", "bc_pct"]].explode("osmid")
    ex["osmid"] = ex.osmid.astype(str)
    theo_osmid = ex.groupby("osmid")[["bc", "bc_pct"]].mean()
    pts = gpd.GeoSeries([Point(xy) for xy in zip(may.lon, may.lat)], crs=4326).to_crs(3035)
    cay = STRtree(e.geometry.to_numpy())
    gan_nhat = cay.nearest(pts.to_numpy())
    kc = np.array([pts.iloc[i].distance(e.geometry.iloc[j]) for i, j in enumerate(gan_nhat)])
    out = pd.DataFrame({"location_id": may.location_id.to_numpy()})
    osm = may.osmid.astype("string").to_numpy()
    khop = pd.Series(osm).isin(theo_osmid.index).to_numpy()
    out["betweenness"] = np.where(khop, theo_osmid.bc.reindex(osm).to_numpy(), e.bc.to_numpy()[gan_nhat])
    out["betweenness_pct"] = np.where(khop, theo_osmid.bc_pct.reindex(osm).to_numpy(), e.bc_pct.to_numpy()[gan_nhat])
    out["nguon_betweenness"] = np.where(khop, "osmid", "canh_gan_nhat")
    out["kc_canh_gan_nhat_m"] = kc
    xa = (~khop) & (kc > NGUONG_KHOP_M)
    out["thieu_mang_duong"] = xa.astype(int)
    out.loc[xa, ["betweenness", "betweenness_pct"]] = np.nan
    out.loc[xa, "nguon_betweenness"] = "khong_khop"
    # mật độ đường: tổng chiều dài cạnh (vô hướng, bỏ trùng u-v) trong vòng 1 km, km/km²
    e["cap"] = [tuple(sorted((a, b))) for a, b in zip(e.u, e.v)]
    vh = e.drop_duplicates("cap")
    cay2 = STRtree(vh.geometry.to_numpy())
    vong = pts.buffer(BAN_KINH_MAT_DO_M)
    md = np.zeros(len(pts))
    for i, c in enumerate(vong):
        idx = cay2.query(c, predicate="intersects")
        md[i] = sum(vh.geometry.iloc[j].intersection(c).length for j in idx) / 1000
    out["mat_do_duong_1km"] = md / (np.pi * (BAN_KINH_MAT_DO_M / 1000) ** 2)
    out.loc[xa, "mat_do_duong_1km"] = np.nan
    return out, {"n_may": int(len(out)), "pct_khop_osmid": round(100 * khop.mean(), 2),
                 "n_may_thieu_mang_duong": int(xa.sum()),
                 "kc_canh_gan_nhat_m_p95_khi_khong_khop": round(float(np.percentile(kc[~khop], 95)), 1) if (~khop).any() else None}


def chay_thanh_pho(city: str, may: pd.DataFrame, country: str, ep_tai: bool = False) -> tuple[pd.DataFrame, dict]:
    _chan_de_thi(city)
    t0 = time.perf_counter()
    pts = gpd.GeoSeries([Point(xy) for xy in zip(may.lon, may.lat)], crs=4326).to_crs(3035)
    poly, vf = vung_fua(city, country, pts)
    goc = vf.pop("_goc_3035")
    vf["pct_may_trong_fua"] = round(100 * float(pts.within(goc).mean()), 2)
    vf["pct_may_trong_fua_dem"] = round(100 * float(pts.within(goc.buffer(DEM_M)).mean()), 2)
    G, ti = tai_do_thi(city, poly, ep_tai)
    bc, bi = betweenness(G)
    out, gi = gan_cho_may(may, G, bc)
    out.insert(0, "city", city)
    meta = {"city": city, "fua": vf, "do_thi": {**ti, "n_nut": G.number_of_nodes(), "n_canh": G.number_of_edges()},
            "betweenness": bi, "gan_may": gi, "giay_tong": round(time.perf_counter() - t0, 1)}
    return out, meta
