"""Write the FAKE fixtures of this folder (DỮ LIỆU GIẢ, chỉ dùng cho unit test).

    python -m backend.tests.fixtures.build_fake_fixtures

FAKE_spatial_layers.geojson mimics outputs/2025/spatial_layers.geojson of Team 5: same columns,
dtypes and writer call (GeoDataFrame.to_file(driver="GeoJSON")) as run() in
assets/spatial_analysis.py.
FAKE_graph_features.parquet mimics outputs/graph/graph_features.parquet of Team 4: same columns,
column order and dtypes as the artifact delivered on feature/team4-graph-features; only
FakeCityA has rows (as Team 4 leaves most cities out) and its data_version is a placeholder
that tests replace.
FAKE_eda_summary.json mimics outputs/eda/eda_summary.json of Team 2 (keys, order and value
types of the delivered file); its data_version is a placeholder that tests replace.
fake_temporal_*() mimic the three Team 3 files (temporal_panel.parquet, temporal_summary.json,
station_mann_kendall_theil_sen.parquet); their data_version placeholders are replaced by tests.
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

# Column order of the graph frame written by gd2.ipynb (graph_features.parquet of Team 4)
GRAPH_COLUMNS = ["city", "location_id", "betweenness_length", "betweenness_time", "betweenness_local_2km",
                 "betweenness_local_5km", "degree_avg", "closeness_avg", "intersection_density_300m",
                 "graph_match_status", "data_version", "lon", "lat", "osm_type", "flow_scope", "direction",
                 "n_edges_matched", "matched_osmids", "direction_mode"]

# Column order of temporal_panel.parquet written by notebooks/04_tao_tap_tram_on_dinh.ipynb (Team 3)
TEMPORAL_PANEL_COLUMNS = ["city", "country", "year", "location_id", "location_id_kind", "direction", "metric_type",
                          "value", "data_kind", "flow_scope", "osm_type", "osm_lanes", "osm_maxspeed",
                          "months_covered", "coverage_known", "quality_flags", "ml_label_ok", "lon", "lat",
                          "city_n_years", "station_n_years", "station_min_year", "station_max_year", "year_window",
                          "has_base_2019", "is_strict_balanced", "is_covid_19_22_balanced",
                          "is_covid_19_24_balanced", "is_ge_5y", "is_mk_eligible_8y", "panel_tier",
                          "selection_status", "selection_reason", "unit", "data_version"]

# Column order of station_mann_kendall_theil_sen.parquet written by Team 3
TEMPORAL_STATION_COLUMNS = ["city", "metric_type", "location_id", "direction", "flow_scope", "osm_type", "n_years",
                            "year_window", "median_value", "theil_sen_slope_veh_yr", "theil_sen_slope_pct_yr",
                            "theil_sen_ci95_lo_pct_yr", "theil_sen_ci95_hi_pct_yr", "mk_tau", "p_raw", "p_adj_bh",
                            "trend_class_raw", "trend_class_fdr"]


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


def _graph_row(city, location_id, betweenness, closeness, status, lon, lat, direction_mode, **extra):
    row = {
        "city": city, "location_id": location_id, "betweenness_length": betweenness,
        "betweenness_time": betweenness / 50.0, "betweenness_local_2km": betweenness / 1e6,
        "betweenness_local_5km": betweenness / 1e5, "degree_avg": 3.0, "closeness_avg": closeness,
        "intersection_density_300m": 8.0, "graph_match_status": status, "data_version": "FAKEVERSION0",
        "lon": lon, "lat": lat, "osm_type": "primary", "flow_scope": "whole_road", "direction": "both",
        "n_edges_matched": 2, "matched_osmids": "474765605", "direction_mode": direction_mode,
    }
    row.update(extra)
    return row


def fake_graph_frame() -> pd.DataFrame:
    """Same columns, order and dtypes as the delivered graph_features.parquet.

    Only FakeCityA has rows (FakeCityB stays without graph data, as most cities do). L3 has a
    NaN statistic and L5 is unmatched (no_osmid): all seven features NaN, coordinates kept.
    """
    rows = [
        _graph_row("FakeCityA", "L1", 0.033, 0.00004, "matched", 10.00, 50.00, "resolved"),
        _graph_row("FakeCityA", "L2", 0.048, 0.00006, "matched", 10.05, 50.02, "resolved",
                   osm_type="secondary", flow_scope="one_direction", direction="auswärts"),
        _graph_row("FakeCityA", "L3", 0.014, math.nan, "matched", 10.10, 50.05, "fallback_both"),
        _graph_row("FakeCityA", "L4", 0.090, 0.00009, "matched", 20.00, 55.00, "resolved"),
        _graph_row("FakeCityA", "L5", math.nan, math.nan, "no_osmid", 10.20, 50.10, "no_match",
                   degree_avg=math.nan, intersection_density_300m=math.nan,
                   n_edges_matched=0, matched_osmids=None),
    ]
    frame = pd.DataFrame(rows)[GRAPH_COLUMNS]
    frame["n_edges_matched"] = frame["n_edges_matched"].astype("int64")
    return frame


def _panel_row(city, year, location_id, metric_type, direction, value, **extra):
    row = {
        "city": city, "country": "Fakeland", "year": year, "location_id": location_id,
        "location_id_kind": "source_id", "direction": direction, "metric_type": metric_type,
        "value": float(value), "data_kind": "observed", "flow_scope": "whole_road", "osm_type": "primary",
        "osm_lanes": 2.0, "osm_maxspeed": 50.0, "months_covered": None, "coverage_known": False,
        "quality_flags": None, "ml_label_ok": True, "lon": 10.0, "lat": 50.0, "city_n_years": 3,
        "station_n_years": 3, "station_min_year": 2019, "station_max_year": 2021, "year_window": "2019-2021",
        "has_base_2019": True, "is_strict_balanced": True, "is_covid_19_22_balanced": True,
        "is_covid_19_24_balanced": True, "is_ge_5y": False, "is_mk_eligible_8y": False,
        "panel_tier": "Tier_1_Core", "selection_status": "selected",
        "selection_reason": "selected: fake_balanced", "unit": "vehicles/day", "data_version": "FAKEVERSION0",
    }
    row.update(extra)
    return row


def fake_temporal_panel() -> pd.DataFrame:
    """Same columns and dtypes as outputs/temporal/temporal_panel.parquet (Team 3).

    FakeCityA has two stations: L1 (AADT and AAWT, both directions) and L2 (AADT, one flag).
    FakeCityB has no panel rows, as several cities are absent from the real panel.
    """
    rows = [
        _panel_row("FakeCityA", 2019, "L1", "AADT", "both", 1000.0),
        _panel_row("FakeCityA", 2020, "L1", "AADT", "both", 1100.0),
        _panel_row("FakeCityA", 2021, "L1", "AADT", "both", 1200.0, quality_flags="single_day_count_expanded"),
        _panel_row("FakeCityA", 2019, "L1", "AAWT", "both", 1300.0),
        _panel_row("FakeCityA", 2020, "L1", "AAWT", "both", 1350.0),
        _panel_row("FakeCityA", 2019, "L2", "AADT", "aller", 500.0, flow_scope="one_direction"),
        _panel_row("FakeCityA", 2020, "L2", "AADT", "aller", 400.0, flow_scope="one_direction",
                   selection_status="excluded_unbalanced_short", panel_tier="Tier_3_Excluded_Short_Window"),
    ]
    frame = pd.DataFrame(rows)[TEMPORAL_PANEL_COLUMNS]
    frame["months_covered"] = pd.array([None] * len(frame), dtype="Int64")
    frame["coverage_known"] = frame["coverage_known"].astype("boolean")
    frame["has_base_2019"] = frame["has_base_2019"].astype(bool)
    return frame


def _city_year(city, metric_type, flow_scope, year, n_locations, median, base_index, **extra):
    row = {"data_version": "FAKEVERSION0", "city": city, "metric_type": metric_type,
           "dominant_flow_scope": flow_scope, "panel_scope": "covid_19_22_balanced",
           "year_window": "2019-2021", "year": year, "unit": "vehicles/day",
           "n_locations": n_locations, "n_observations": n_locations, "mean": float(median),
           "median": float(median), "iqr": 50.0, "p10": float(median) * 0.8, "p90": float(median) * 1.2,
           "base_2019_index_median": base_index, "base_2019_index_iqr": 2.0,
           "change_vs_2019_pct_median": base_index - 100.0, "covid_2020_drop_pct_median": -10.0,
           "recovery_from_2020_pts": None, "yoy_pct_median": None, "yoy_pct_iqr": None}
    row.update(extra)
    return row


def fake_temporal_summary() -> dict:
    """Same keys and value types as outputs/temporal/temporal_summary.json (Team 3)."""
    rows = [
        _city_year("FakeCityA", "AADT", "whole_road", 2019, 2, 1000.0, 100.0),
        _city_year("FakeCityA", "AADT", "whole_road", 2020, 2, 900.0, 90.0),
        _city_year("FakeCityA", "AADT", "whole_road", 2021, 2, 1100.0, 110.0),
        _city_year("FakeCityA", "AAWT", "whole_road", 2019, 1, 1300.0, 100.0),
        _city_year("FakeCityA", "AAWT", "whole_road", 2020, 1, 1350.0, 103.85),
    ]
    tests = [{"name": "mann_kendall_theil_sen_station_panel", "city": "FakeCityA", "metric_type": "AADT",
              "flow_scope": "whole_road", "year_window": "2019-2021", "statistic": 1.0,
              "effect_size": 0.5, "effect_size_name": "median_kendall_tau", "p_raw": 0.01,
              "n": 2, "median_theil_sen_veh_per_yr": 50.0, "median_theil_sen_pct_per_yr": 5.0,
              "iqr_theil_sen_pct_per_yr": 1.0, "pct_decreasing_p05": 0.0, "pct_increasing_p05": 100.0,
              "pct_decreasing_fdr05": 0.0, "pct_increasing_fdr05": 100.0, "p_adj": 0.02}]
    return {"data_version": "FAKEVERSION0", "base_year": 2019, "unit": "vehicles/day",
            "by_city_year": rows, "tests": tests}


def _station_row(city, location_id, metric_type, direction, slope, p_adj, trend, **extra):
    row = {"city": city, "metric_type": metric_type, "location_id": location_id, "direction": direction,
           "flow_scope": "whole_road", "osm_type": "primary", "n_years": 3, "year_window": "2019-2021",
           "median_value": 1100.0, "theil_sen_slope_veh_yr": slope, "theil_sen_slope_pct_yr": 5.0,
           "theil_sen_ci95_lo_pct_yr": 1.0, "theil_sen_ci95_hi_pct_yr": 9.0, "mk_tau": 0.5,
           "p_raw": 0.01, "p_adj_bh": p_adj, "trend_class_raw": trend, "trend_class_fdr": trend}
    row.update(extra)
    return row


def fake_temporal_station_trends() -> pd.DataFrame:
    """Same columns and dtypes as station_mann_kendall_theil_sen.parquet (Team 3)."""
    rows = [
        _station_row("FakeCityA", "L1", "AADT", "both", 50.0, 0.02, "Increasing (FDR<0.05)"),
        _station_row("FakeCityA", "L1", "AAWT", "both", -20.0, 0.30, "Stable / Inconclusive"),
        _station_row("FakeCityA", "L2", "AADT", "aller", -10.0, 0.90, "Stable / Inconclusive",
                     flow_scope="one_direction"),
    ]
    return pd.DataFrame(rows)[TEMPORAL_STATION_COLUMNS]


def main() -> int:
    path = HERE / "FAKE_spatial_layers.geojson"
    fake_layer_frame().to_file(path, driver="GeoJSON")
    print(f"wrote {path.name}")
    path = HERE / "FAKE_graph_features.parquet"
    fake_graph_frame().to_parquet(path)
    print(f"wrote {path.name}")
    path = HERE / "FAKE_eda_summary.json"
    path.write_text(json.dumps(fake_eda_summary(), indent=2) + "\n", encoding="utf-8")
    print(f"wrote {path.name}")
    path = HERE / "FAKE_temporal_panel.parquet"
    fake_temporal_panel().to_parquet(path, index=False)
    print(f"wrote {path.name}")
    path = HERE / "FAKE_temporal_summary.json"
    path.write_text(json.dumps(fake_temporal_summary(), indent=2) + "\n", encoding="utf-8")
    print(f"wrote {path.name}")
    path = HERE / "FAKE_temporal_station_trends.parquet"
    fake_temporal_station_trends().to_parquet(path, index=False)
    print(f"wrote {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
