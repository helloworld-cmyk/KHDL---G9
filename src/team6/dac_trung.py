"""Bước 6: đặc trưng.

- KHÔNG phụ thuộc nhãn → `dac_trung_co_ban`, `ghep_mang_duong` (lưu sẵn ở outputs/buoc_06/dac_trung.parquet).
- PHỤ THUỘC nhãn → chỉ hàm `tinh_do_tre_khong_gian(train, test, r)`; KHÔNG lưu sẵn giá trị,
  phải gọi lại trong từng fold với nhãn train của fold đó (luật 5).

Cố ý KHÔNG dùng: s85, savg, tr_pct, tr_savg, tr_s85 (đo bằng chính máy đếm) và osm_distance,
osm_n_candidates, osm_match_status (chất lượng khớp máy ↔ đường) — đường chưa có máy không có các số này.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from team6.du_lieu import ROOT

DUONG_NHO = {"tertiary", "residential", "unclassified", "living_street", "service"}  # Bước 0, đã duyệt
COT_KHONG_NHAN = ["osm_type", "nhom_duong", "osm_lanes", "osm_maxspeed", "osm_oneway_implied", "flow_scope",
                  "thieu_lan", "thieu_toc_do", "thieu_oneway", "thieu_osm_type", "kc_trung_tam_km", "country",
                  "betweenness", "betweenness_pct", "mat_do_duong_1km", "thieu_mang_duong"]


def _so(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s, errors="coerce")


def dac_trung_co_ban(may: pd.DataFrame) -> pd.DataFrame:
    """may: 1 dòng/máy (city, location_id, osm_*, flow_scope, country, lon, lat)."""
    out = may[["city", "location_id"]].copy()
    out["osm_type"] = may.osm_type
    out["nhom_duong"] = np.where(may.osm_type.isna(), pd.NA,
                                 np.where(may.osm_type.isin(DUONG_NHO), "nho", "lon"))
    out["osm_lanes"] = _so(may.osm_lanes)
    out["osm_maxspeed"] = _so(may.osm_maxspeed)
    ow = may.osm_oneway_implied
    out["thieu_oneway"] = ow.isna().astype(int)
    out["osm_oneway_implied"] = ow.astype("boolean").fillna(False).astype(int)  # ô rỗng → 0 (Bước 0)
    out["flow_scope"] = may.flow_scope
    out["thieu_lan"] = out.osm_lanes.isna().astype(int)
    out["thieu_toc_do"] = out.osm_maxspeed.isna().astype(int)
    out["thieu_osm_type"] = may.osm_type.isna().astype(int)
    out["country"] = may.country
    tam = pd.read_csv(ROOT / "assets" / "cities_metadata.csv").set_index("city_name")[["lat", "lon"]]
    t = tam.reindex(may.city)
    lat1, lon1 = np.radians(may.lat.to_numpy()), np.radians(may.lon.to_numpy())
    lat2, lon2 = np.radians(t.lat.to_numpy()), np.radians(t.lon.to_numpy())
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    out["kc_trung_tam_km"] = 2 * 6371.0088 * np.arcsin(np.sqrt(a))  # haversine
    return out


def ghep_mang_duong(df: pd.DataFrame, thu_muc: Path) -> pd.DataFrame:
    parts = [pd.read_parquet(p) for p in sorted(Path(thu_muc).glob("*.parquet"))]
    md = pd.concat(parts, ignore_index=True)[["city", "location_id", "betweenness", "betweenness_pct",
                                              "mat_do_duong_1km", "thieu_mang_duong", "nguon_betweenness"]]
    out = df.merge(md, on=["city", "location_id"], how="left")
    out["thieu_mang_duong"] = out.thieu_mang_duong.fillna(1).astype(int)  # TP chưa có mạng → thiếu
    return out


def tinh_do_tre_khong_gian(train: pd.DataFrame, test: pd.DataFrame, r_km: float,
                           cot_nhan: str = "log10_aadt", khoa=("city", "location_id"),
                           cot_nhom: str | None = None) -> pd.DataFrame:
    """Độ trễ không gian cho từng dòng `test`, CHỈ dùng nhãn của `train`.

    train: x, y (mét EPSG:3035), khóa máy, `cot_nhan` (nhãn train của fold).
    test:  x, y, khóa máy. Mọi cột nhãn trong `test` bị BỎ QUA.
    Khi tính cho chính máy train (test = train): máy không tự đếm mình (so khóa).
    cot_nhom: nếu có (vd "nhom" ô CV), bỏ hàng xóm train cùng nhóm với máy đang tính —
    để đặc trưng của máy train giống điều kiện của máy test (hàng xóm cùng ô luôn ở phía test).
    Trả: do_tre_tb (trung bình nhãn hàng xóm), do_tre_n (số hàng xóm), kc_train_gan_nhat_km.
    """
    k = list(khoa)
    xy_tr = train[["x", "y"]].to_numpy(float)
    y_tr = train[cot_nhan].to_numpy(float)
    ma_tr = train[k].astype(str).agg("\x1f".join, axis=1).to_numpy()  # có dấu ngăn: ("X","11") ≠ ("X1","1")
    nh_tr = train[cot_nhom].to_numpy() if cot_nhom else None
    xy_te = test[["x", "y"]].to_numpy(float)
    ma_te = test[k].astype(str).agg("\x1f".join, axis=1).to_numpy()
    nh_te = test[cot_nhom].to_numpy() if cot_nhom else None
    cay = cKDTree(xy_tr)
    ds = cay.query_ball_point(xy_te, r=r_km * 1000)
    tb, n, gan = np.full(len(test), np.nan), np.zeros(len(test), int), np.full(len(test), np.nan)
    for i, idx in enumerate(ds):
        idx = np.asarray(idx, int)
        if len(idx):
            giu = ma_tr[idx] != ma_te[i]
            if nh_tr is not None:
                giu &= nh_tr[idx] != nh_te[i]
            idx = idx[giu]
        if len(idx):
            tb[i] = y_tr[idx].mean(); n[i] = len(idx)
            gan[i] = np.min(np.hypot(*(xy_tr[idx] - xy_te[i]).T)) / 1000
    return pd.DataFrame({"do_tre_tb": tb, "do_tre_n": n, "kc_train_gan_nhat_km": gan}, index=test.index)
