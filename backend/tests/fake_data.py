"""DỮ LIỆU GIẢ (FAKE DATA) cho unit test.

Không phải dữ liệu thật: tên thành phố FakeCityA/FakeCityB, giá trị bịa. Chỉ dùng trong
backend/tests; không bao giờ dùng khi chạy server thật, demo hay sinh mock_samples.
"""
from __future__ import annotations

import math

import geopandas as gpd
import pandas as pd
from shapely.geometry import LineString, Point

from backend.loaders import TRAFFIC_SCHEMA, cast_traffic

FAKE_CITY = "FakeCityA"
FAKE_CITY_B = "FakeCityB"

_DEFAULTS = {
    "city": FAKE_CITY, "country": "Fakeland", "year": 2024, "location_id": "L1",
    "location_id_kind": "source_id", "direction": "both", "metric_type": "AADT", "value": 1000.0,
    "data_kind": "observed", "flow_scope": "whole_road", "flow_scope_source": "sensor", "osmid": "1",
    "osm_name": "Fake Street", "osm_type": "primary", "osm_lanes": 2.0, "osm_oneway": False,
    "osm_oneway_implied": False, "osm_maxspeed": 50.0, "osm_distance": 1.0, "osm_nearest_distance": 1.0,
    "osm_n_candidates": 1, "importance_override": False, "osm_download_date": "2026-01-01",
    "osm_match_status": "matched", "n_valid_days": 365, "n_expected_days": 365, "months_covered": 12,
    "coverage_known": True, "s85": 55.0, "savg": 40.0, "tr_pct": 5.0, "tr_savg": 35.0, "tr_s85": 45.0,
    "lon": 10.0, "lat": 50.0, "quality_flags": None, "ml_label_ok": True,
}
assert set(_DEFAULTS) == set(TRAFFIC_SCHEMA)


def fake_row(**overrides) -> dict:
    row = {**_DEFAULTS, **overrides}
    row.setdefault("geometry", Point(row["lon"], row["lat"]))
    return row


def fake_traffic(rows: list[dict]) -> gpd.GeoDataFrame:
    frame = pd.DataFrame(rows)
    geometry = frame.pop("geometry")
    return gpd.GeoDataFrame(cast_traffic(frame), geometry=list(geometry), crs="EPSG:4326")


def default_rows() -> list[dict]:
    nan, inf = math.nan, math.inf
    return [
        fake_row(location_id="L2"),
        fake_row(location_id="L1"),
        fake_row(location_id="L1", year=2023, months_covered=6),
        fake_row(location_id="L1", metric_type="TR_AADT", value=0.0),  # a real zero, must stay 0
        fake_row(location_id="L3", value=nan, osm_lanes=nan, osm_maxspeed=nan, osm_oneway_implied=None,
                 osm_type=None, months_covered=None, n_valid_days=None, n_expected_days=None,
                 coverage_known=False),  # missing values, must become null
        fake_row(location_id="L4", flow_scope="one_direction", data_kind="provider_estimated",
                 quality_flags="carried_forward", ml_label_ok=False, lon=20.0, lat=55.0),
        # two rows sharing one logical key, as in the source (duplicate_key)
        fake_row(location_id="D1", value=500.0, quality_flags="duplicate_key;same_value_copies", ml_label_ok=True),
        fake_row(location_id="D1", value=500.0, quality_flags="duplicate_key;same_value_copies", ml_label_ok=False,
                 osmid="2"),
        fake_row(location_id="LINE", lon=10.05, lat=50.05, s85=inf,
                 geometry=LineString([(10.0, 50.0), (10.1, 50.1)])),
        fake_row(city=FAKE_CITY_B, country="Fakeland", location_id="B1"),
    ]


def fake_quality() -> pd.DataFrame:
    return pd.DataFrame([
        {"city": FAKE_CITY, "country": "Fakeland", "years": "2023-2024", "locations": 6,
         "metric_types": "AADT;TR_AADT", "data_kinds": "observed;provider_estimated",
         "ml_label_ok": round(7 / 9, 4)},  # 7 of the 9 FakeCityA rows are labels
        {"city": FAKE_CITY_B, "country": "Fakeland", "years": "2024-2024", "locations": 1,
         "metric_types": "AADT", "data_kinds": "observed", "ml_label_ok": 1.0},
    ])


def fake_metadata() -> pd.DataFrame:
    return pd.DataFrame([
        {"city_name": FAKE_CITY, "country": "Fakeland", "lon": 10.0, "lat": 50.0},
        {"city_name": FAKE_CITY_B, "country": "Fakeland", "lon": math.nan, "lat": math.nan},
    ])


def write_fake_root(root, traffic=None, quality=None, metadata=None) -> None:
    """Write the three Team 1 files of a fake repository under `root` (a pytest tmp_path)."""
    from backend.config import REQUIRED_ARTIFACTS

    paths = {artifact.name: root / artifact.path for artifact in REQUIRED_ARTIFACTS}
    for path in paths.values():
        path.parent.mkdir(parents=True, exist_ok=True)
    (fake_traffic(default_rows()) if traffic is None else traffic).to_parquet(paths["traffic_clean"])
    (fake_quality() if quality is None else quality).to_csv(paths["quality_by_city"], index=False)
    (fake_metadata() if metadata is None else metadata).to_csv(paths["cities_metadata"], index=False)
