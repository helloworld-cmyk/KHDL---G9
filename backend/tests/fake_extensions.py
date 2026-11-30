"""DỮ LIỆU GIẢ (FAKE DATA) cho test các artifact giai đoạn 3 (F5, F1, bối cảnh thành phố, F8, F2).

Không phải dữ liệu thật: thành phố FakeCityA/FakeCityB, giá trị bịa, cột theo kế hoạch 7.1, 7.2, 7.3,
7.8 và 3B.9. Chỉ dùng trong backend/tests, ghi vào thư mục tạm của pytest.
"""
from __future__ import annotations

import math
from pathlib import Path

import pandas as pd
import shapely
from shapely.geometry import LineString, Point

from backend.config import EXTENSION_ARTIFACTS

A, B = "FakeCityA", "FakeCityB"
NAN = math.nan


def _wkb(geometry) -> bytes:
    return shapely.to_wkb(geometry)


def station_review(version: str) -> pd.DataFrame:
    base = {"metric_type": "AADT", "osm_type": "primary", "months_covered": 12, "coverage_ratio": 1.0,
            "yoy_log_change": 0.01, "city_median_log_change": 0.0, "yoy_robust_z": 0.5, "ly_do": None,
            "signals": [], "signals_checked": ["thieu_do_phu", "lech_nam_truoc"], "data_version": version}
    rows = [
        {**base, "city": A, "location_id": "L1", "year": 2023, "lon": 10.0, "lat": 50.0, "months_covered": 6,
         "coverage_ratio": 0.5, "signals": ["thieu_do_phu"], "muc_tin_cay": "khong_nen_dung", "can_kiem_tra": False,
         "ly_do": "Chỉ đo được 6 tháng."},
        {**base, "city": A, "location_id": "L1", "year": 2024, "lon": 10.0, "lat": 50.0, "yoy_robust_z": 4.2,
         "signals": ["lech_nam_truoc"], "muc_tin_cay": "dung_duoc_co_ghi_chu", "can_kiem_tra": True,
         "ly_do": "Lệch hẳn so với năm trước."},
        {**base, "city": A, "location_id": "L2", "year": 2024, "lon": 10.01, "lat": 50.01, "muc_tin_cay": "tin_cay",
         "can_kiem_tra": False},
        {**base, "city": A, "location_id": "L3", "year": 2024, "lon": NAN, "lat": NAN, "osm_type": None,
         "months_covered": None, "coverage_ratio": NAN, "yoy_log_change": NAN, "city_median_log_change": NAN,
         "yoy_robust_z": NAN, "signals_checked": [], "muc_tin_cay": "chua_du_thong_tin", "can_kiem_tra": False},
        {**base, "city": B, "location_id": "B1", "year": 2024, "lon": 20.0, "lat": 55.0, "muc_tin_cay": "tin_cay",
         "can_kiem_tra": False},
    ]
    frame = pd.DataFrame(rows)
    frame["months_covered"] = frame["months_covered"].astype("Int64")
    return frame


def city_review(version: str) -> pd.DataFrame:
    return pd.DataFrame([
        {"city": A, "year": 2023, "n_tram": 1, "n_tin_cay": 0, "n_can_kiem_tra": 0,
         "dau_hieu_kiem_tra_duoc": "thieu_do_phu", "data_version": version},
        {"city": A, "year": 2024, "n_tram": 3, "n_tin_cay": 1, "n_can_kiem_tra": 1,
         "dau_hieu_kiem_tra_duoc": "thieu_do_phu;lech_nam_truoc", "data_version": version},
        {"city": B, "year": 2024, "n_tram": 1, "n_tin_cay": 1, "n_can_kiem_tra": 0,
         "dau_hieu_kiem_tra_duoc": None, "data_version": version},
    ])


def network_aadt(version: str) -> pd.DataFrame:
    return pd.DataFrame({
        "edge_id": [3, 1, 2], "osm_type": ["residential", "primary", "primary_link"],
        "trong_pham_vi": [False, True, True], "predicted_aadt": [NAN, 12000.0, 5000.0],
        "q10": [NAN, 8000.0, 3000.0], "q90": [NAN, 20000.0, 9000.0], "model_version": "hgb-FAKE",
        "data_version": version,
        "geometry": [_wkb(LineString([(11.0, 51.0), (11.01, 51.01)])),
                     _wkb(LineString([(10.0, 50.0), (10.01, 50.01)])),
                     _wkb(LineString([(10.02, 50.02), (10.03, 50.03)]))],
    })


def city_year_context(version: str) -> pd.DataFrame:
    base = {"country": "Fakeland", "nuts2": "FK01", "nuts3": "FK011", "uk_lad": None, "uk_itl3": None,
            "fuel_petrol_eur_l": 1.6, "fuel_diesel_eur_l": 1.5, "fuel_petrol_real": 1.4, "fuel_diesel_real": 1.3,
            "cars_stock": 500000.0, "cars_per_1000": 420.0, "vehicles_scope": "nuts2", "population": 1.2e6,
            "pop_scope": "city", "gdp_meur": 60000.0, "gdp_per_capita_real": 45000.0, "gdp_scope": "nuts3",
            "no2_mean_ugm3": 28.0, "no2_n_stations": 4, "rain_days_1mm": 110, "snow_days": 12, "temp_mean_c": -0.5,
            "snapshot_date": "2026-11-24", "data_version": version}
    return pd.DataFrame([
        {**base, "city": A, "year": 2024},
        {**base, "city": A, "year": 2023, "gdp_meur": None, "gdp_per_capita_real": None, "gdp_scope": None},
        {**base, "city": B, "year": 2024, "nuts2": "FK02", "nuts3": "FK021", "no2_mean_ugm3": None,
         "no2_n_stations": None},
    ])


def vc_stations(version: str) -> pd.DataFrame:
    base = {"metric_type": "AADT", "direction": "both", "flow_scope": "whole_road", "osm_type": "primary",
            "edge_id": "e1", "lanes_used": 2.0, "lanes_imputed": False, "co_den": False, "vc_co_den": NAN,
            "data_version": version}
    return pd.DataFrame([
        {**base, "city": A, "location_id": "L1", "year": 2024, "lon": 10.0, "lat": 50.0, "capacity_vph": 1000.0,
         "k": 0.1, "peak_vph": 100.0, "vc_doan": 0.1, "vc_rank_city": 2},
        {**base, "city": A, "location_id": "L2", "year": 2024, "lon": 10.01, "lat": 50.01, "capacity_vph": 800.0,
         "k": 0.08, "peak_vph": 160.0, "vc_doan": 0.2, "co_den": True, "vc_co_den": 0.4444, "vc_rank_city": 1},
        {**base, "city": A, "location_id": "L3", "year": 2024, "lon": 10.02, "lat": 50.02, "capacity_vph": 900.0,
         "k": NAN, "peak_vph": NAN, "vc_doan": NAN, "lanes_imputed": True, "vc_rank_city": None},
        {**base, "city": A, "location_id": "L1", "year": 2023, "lon": 10.0, "lat": 50.0, "capacity_vph": 1000.0,
         "k": 0.1, "peak_vph": 90.0, "vc_doan": 0.09, "vc_rank_city": 1},
        {**base, "city": B, "location_id": "B1", "year": 2024, "lon": 20.0, "lat": 55.0, "capacity_vph": 1000.0,
         "k": 0.1, "peak_vph": 50.0, "vc_doan": 0.05, "vc_rank_city": 1},
    ]).astype({"vc_rank_city": "Int64"})


def cuts(version: str) -> pd.DataFrame:
    base = {"zone_pair": "hai_bo_song", "osm_type": "primary", "tunnel": None, "has_counter": True,
            "observed_peak_vph": 900.0, "data_version": version}
    return pd.DataFrame([
        {**base, "city": A, "cut_id": "c1", "bien_the": "chi_doan", "edge_id": "e1", "node_id": None,
         "bridge": "yes", "capacity_vph": 1800.0, "geometry": _wkb(LineString([(10.0, 50.0), (10.0, 50.01)]))},
        {**base, "city": A, "cut_id": "c1", "bien_the": "co_nut", "edge_id": None, "node_id": "n1",
         "bridge": None, "capacity_vph": 1200.0, "has_counter": False, "observed_peak_vph": NAN,
         "geometry": _wkb(Point(10.0, 50.005))},
        {**base, "city": B, "cut_id": "c9", "bien_the": "chi_doan", "edge_id": "e9", "node_id": None,
         "bridge": "viaduct", "capacity_vph": 2000.0, "geometry": _wkb(LineString([(20.0, 55.0), (20.0, 55.01)]))},
    ])


def nodes(version: str) -> pd.DataFrame:
    base = {"node_type": "traffic_signals", "n_pha": 2, "max_vc_doan_vao": 0.5, "nguon_luu_luong": "f1",
            "data_version": version}
    return pd.DataFrame([
        {**base, "city": A, "node_id": "n2", "lon": 10.01, "lat": 50.01, "y_critical": 0.5, "y_critical_q10": 0.4,
         "nut_co_chai_an": None},
        {**base, "city": A, "node_id": "n1", "lon": 10.0, "lat": 50.0, "y_critical": 1.0, "y_critical_q10": 0.95,
         "nut_co_chai_an": "chac"},
        {**base, "city": A, "node_id": "n3", "lon": 10.02, "lat": 50.02, "y_critical": NAN, "y_critical_q10": NAN,
         "n_pha": None, "nut_co_chai_an": None},
    ]).astype({"n_pha": "Int64"})


def nodes_as_f8_m3(version: str) -> pd.DataFrame:
    """nodes.parquet as assets/f8_m3.py writes it (master 30/11): integer node_id, the 12 columns of plan
    7.3 then the Paris measured-flow detail columns (empty on F1 rows), q10 empty on measured rows."""
    detail = {"co_den": None, "n_huong_vao": NAN, "n_gio_y": NAN, "Y": NAN, "nguong_Y": NAN, "qua_tai": None,
              "vc_doan_max": NAN, "co_chai_an": None, "n_gio_k": NAN, "ty_le_gio_tac": NAN}
    base = {"node_type": "traffic_signals", **detail, "data_version": version}
    return pd.DataFrame([
        {**base, "city": A, "node_id": 48, "lon": 10.0, "lat": 50.0, "n_pha": 2, "y_critical": 1.1,
         "y_critical_q10": NAN, "max_vc_doan_vao": 0.6, "nguon_luu_luong": "do_that", "nut_co_chai_an": "chac",
         "co_den": True, "n_huong_vao": 2.0, "n_gio_y": 4.0, "Y": 1.1, "nguong_Y": 0.9, "qua_tai": True,
         "vc_doan_max": 0.6, "co_chai_an": True, "n_gio_k": 4.0, "ty_le_gio_tac": 0.0},
        {**base, "city": B, "node_id": 8, "lon": 20.01, "lat": 55.01, "n_pha": 2, "y_critical": NAN,
         "y_critical_q10": NAN, "max_vc_doan_vao": NAN, "nguon_luu_luong": "f1", "nut_co_chai_an": None},
        {**base, "city": B, "node_id": 7, "lon": 20.0, "lat": 55.0, "n_pha": 2, "y_critical": 0.95,
         "y_critical_q10": 0.7, "max_vc_doan_vao": 0.5, "nguon_luu_luong": "f1", "nut_co_chai_an": "co_the"},
    ])


def allocation(version: str) -> pd.DataFrame:
    base = {"city": A, "nguon_sd": "thanh_pho", "phuong_sai_giam": NAN, "data_version": version}
    return pd.DataFrame([
        {**base, "tang": "primary", "km": 20.0, "ty_le_km": 0.2, "n_may_hien_co": 5, "sd_aadt": 8000.0,
         "n_nen_them": 1},
        {**base, "tang": "residential", "km": 50.0, "ty_le_km": 0.5, "n_may_hien_co": 1, "sd_aadt": 1000.0,
         "n_nen_them": 1, "nguon_sd": "gop"},
        {**base, "tang": "secondary", "km": 30.0, "ty_le_km": 0.3, "n_may_hien_co": 0, "sd_aadt": 3000.0,
         "n_nen_them": 2, "nguon_sd": "gop"},
        {**base, "tang": "motorway", "km": 0.0, "ty_le_km": 0.0, "n_may_hien_co": 0, "sd_aadt": 20000.0,
         "n_nen_them": 0, "nguon_sd": "gop"},
    ])


def candidates(version: str) -> pd.DataFrame:
    base = {"city": A, "tang": "secondary", "osm_type": "secondary", "length_m": 250.0, "diem": NAN, "hang": None,
            "ly_do": "Kiểu đường chưa có máy đại diện.", "data_version": version}
    return pd.DataFrame([
        {**base, "edge_id": "e1", "lon": 10.0, "lat": 50.0, "khoang_trong_dac_trung": 0.9,
         "khoang_trong_dia_ly": 0.9, "bat_dinh": 0.9},
        {**base, "edge_id": "e2", "lon": 10.001, "lat": 50.001, "khoang_trong_dac_trung": 0.8,
         "khoang_trong_dia_ly": 0.8, "bat_dinh": NAN},  # 0.13 km from e1
        {**base, "edge_id": "e3", "lon": 10.1, "lat": 50.0, "khoang_trong_dac_trung": 0.5,
         "khoang_trong_dia_ly": 0.1, "bat_dinh": 0.2},
        {**base, "edge_id": "e4", "lon": 10.0, "lat": 50.1, "khoang_trong_dac_trung": 0.1,
         "khoang_trong_dia_ly": 0.6, "bat_dinh": 0.3},
    ]).astype({"hang": "Int64"})


def write_extensions(root: Path, version: str, only: tuple[str, ...] | None = None) -> None:
    """Write the nine stage 3 artifacts (or `only` these names) under `root`."""
    builders = {"station_review": station_review, "city_review": city_review,
                "city_year_context": city_year_context, "bottleneck_stations": vc_stations,
                "bottleneck_cuts": cuts, "bottleneck_nodes": nodes, "placement_allocation": allocation,
                "placement_candidates": candidates}
    for artifact in EXTENSION_ARTIFACTS:
        if only is not None and artifact.name not in only:
            continue
        path = root / artifact.path
        if artifact.per_city:
            path.mkdir(parents=True, exist_ok=True)
            network_aadt(version).to_parquet(path / f"{A}.parquet", index=False)
            (path / "README.md").write_text("not a city file", encoding="utf-8")
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        frame = builders[artifact.name](version)
        if path.suffix == ".csv":
            frame.to_csv(path, index=False)
        else:
            frame.to_parquet(path, index=False)
