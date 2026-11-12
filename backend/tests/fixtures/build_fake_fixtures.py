"""Write the FAKE fixtures of this folder (DỮ LIỆU GIẢ, chỉ dùng cho unit test).

    python -m backend.tests.fixtures.build_fake_fixtures

FAKE_spatial_layers.geojson mimics outputs/2025/spatial_layers.geojson of Team 5: same columns,
dtypes and writer call (GeoDataFrame.to_file(driver="GeoJSON")) as run() in
assets/spatial_analysis.py.
FAKE_eda_summary.json mimics outputs/eda/eda_summary.json of Team 2 (keys, order and value
types of the delivered file); its data_version is a placeholder that tests replace.
Cities FakeCityA/FakeCityB and every value are invented.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point

HERE = Path(__file__).resolve().parent

# Column order of the layer frame written by assets/spatial_analysis.py (run(), `layers`)
LAYER_COLUMNS = ["city", "year", "location_id", "metric_type", "value", "log_value", "flow_scope", "data_kind",
                 "quality_flags", "imputed_any", "osm_type", "osm_lanes", "osm_maxspeed", "osm_oneway_implied",
                 "dist_to_center_km", "knn_distance_km", "cluster_method", "cluster_id", "lisa_quadrant",
                 "lisa_p_value", "lisa_q_value", "lisa_significant", "geometry"]


def _row(city, year, location_id, value, cluster_id, quadrant, p_value, lon, lat, **extra):
    q_value = min(1.0, p_value * 2)
    row = {
        "city": city, "year": year, "location_id": location_id, "metric_type": "AADT", "value": value,
        "log_value": math.log10(value), "flow_scope": "whole_road", "data_kind": "observed", "quality_flags": None,
        "imputed_any": False, "osm_type": "primary", "osm_lanes": 2.0, "osm_maxspeed": 50.0,
        "osm_oneway_implied": False, "dist_to_center_km": 1.0, "knn_distance_km": 0.5, "cluster_method": "kmeans",
        "cluster_id": cluster_id, "lisa_quadrant": quadrant, "lisa_p_value": p_value, "lisa_q_value": q_value,
        "lisa_significant": q_value < 0.05, "geometry": Point(lon, lat),
    }
    row.update(extra)
    return row


def fake_layer_frame() -> gpd.GeoDataFrame:
    rows = [
        _row("FakeCityA", 2025, "L1", 1200.0, 0, "Not Significant", 0.40, 10.00, 50.00),
        _row("FakeCityA", 2025, "L2", 45000.0, 1, "HH", 0.001, 10.05, 50.02, data_kind="provider_estimated",
             quality_flags="carried_forward"),
        _row("FakeCityA", 2025, "L3", 800.0, 0, "LL", 0.002, 10.10, 50.05, osm_lanes=math.nan, imputed_any=True),
        _row("FakeCityA", 2025, "L4", 3000.0, 2, "LH", 0.010, 20.00, 55.00, flow_scope="one_direction"),
        _row("FakeCityA", 2024, "L1", 1100.0, 1, "HL", 0.004, 10.00, 50.00),
        _row("FakeCityB", 2025, "B1", 500.0, 0, "Not Significant", 0.90, 11.00, 51.00),
    ]
    frame = pd.DataFrame(rows)[LAYER_COLUMNS]
    frame["osm_oneway_implied"] = frame["osm_oneway_implied"].astype("boolean")
    frame["cluster_id"] = frame["cluster_id"].astype("int32")  # KMeans.fit_predict returns int32
    return gpd.GeoDataFrame(frame, geometry="geometry", crs="EPSG:4326")


def _eda(metric, flow, osm_type, window, n_loc, n_obs, mean, median, iqr, p10, p90, lanes, speed,
         city="FakeCityA"):
    return {"city": city, "metric_type": metric, "flow_scope": flow, "osm_type": osm_type, "year_window": window,
            "n_locations": n_loc, "n_observations": n_obs, "mean": mean, "median": median, "iqr": iqr,
            "p10": p10, "p90": p90, "missing_lanes_rate": lanes, "missing_maxspeed_rate": speed}


def fake_eda_summary() -> dict:
    """Same structure as the delivered eda_summary.json: data_version, by_city_road_type, tests.

    Only FakeCityA has rows (as Team 2 leaves some cities out). One row has a NaN statistic and
    one a NaN rate (written as the JSON token NaN) to test that they become null.
    """
    rows = [
        _eda("AADT", "one_direction", None, "2024-2025", 2, 3, 900.0, 850.0, 100.0, 800.0, 1000.0, 0.0, 0.5),
        _eda("AADT", "whole_road", "primary", "2023-2025", 3, 5, 12000.5, 11000.0, 3000.0, 8000.0, 16000.0, 0.2, 0.0),
        _eda("AADT", "whole_road", "residential", "2025", 1, 1, 1500.0, 1500.0, 0.0, 1500.0, 1500.0, 1.0, math.nan),
        _eda("AAWT", "whole_road", "primary", "2023-2024", 2, 2, 13000.0, 13000.0, math.nan, 12500.0, 13500.0, 0.0, 0.0),
    ]
    tests = [{"name": "kruskal_wallis_osm_type", "city": "FakeCityA", "metric_type": "AADT",
              "flow_scope": "whole_road", "statistic": 1.5, "effect_size": 0.1, "effect_size_name": "epsilon_squared",
              "ci_low": None, "ci_high": None, "p_adj": 0.5, "n": 6}]
    return {"data_version": "FAKEVERSION0", "by_city_road_type": rows, "tests": tests}


def main() -> int:
    path = HERE / "FAKE_spatial_layers.geojson"
    fake_layer_frame().to_file(path, driver="GeoJSON")
    print(f"wrote {path.name}")
    path = HERE / "FAKE_eda_summary.json"
    path.write_text(json.dumps(fake_eda_summary(), indent=2) + "\n", encoding="utf-8")
    print(f"wrote {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
