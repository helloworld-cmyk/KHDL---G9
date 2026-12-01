"""Readers and validators for the artifacts declared in config.py, and the in-memory store.

All format knowledge (file layout, column names, dtypes) lives here and in services/.

Startup rules (Team 7 spec 3.3):
- the three Team 1 files must exist and pass every check below, otherwise load_store raises
  RequiredDataError and the server does not start;
- an optional artifact that is missing, unreadable or invalid only switches its capability off
  and is listed in missing_artifacts (/health status "degraded").
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import numbers
import time
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import geopandas as gpd
import pandas as pd
from fastapi import Request

from .config import (CAPABILITIES, DATA_KINDS, FLOW_SCOPES, LOGICAL_KEY, OSM_MATCH_STATUSES, YEAR_MAX,
                     YEAR_MIN, Artifact, Settings)
from .errors import ApiError, ErrorCode
from .filters import add_logical_order
from .schemas import EdaStat, MissingArtifact
from .storage import ReleaseError, ReleasePointer, resolve_release

logger = logging.getLogger("backend")

# Columns of traffic_clean.parquet (DATA_DICTIONARY.md, layer 2) and their kinds:
# string -> object, int -> int64, float -> float64, bool -> nullable boolean,
# count -> nullable Int64, flag -> non-null bool.
TRAFFIC_SCHEMA = {
    "city": "string", "country": "string", "year": "int", "location_id": "string",
    "location_id_kind": "string", "direction": "string", "metric_type": "string", "value": "float",
    "data_kind": "string", "flow_scope": "string", "flow_scope_source": "string", "osmid": "string",
    "osm_name": "string", "osm_type": "string", "osm_lanes": "float", "osm_oneway": "bool",
    "osm_oneway_implied": "bool", "osm_maxspeed": "float", "osm_distance": "float",
    "osm_nearest_distance": "float", "osm_n_candidates": "count", "importance_override": "bool",
    "osm_download_date": "string", "osm_match_status": "string", "n_valid_days": "count",
    "n_expected_days": "count", "months_covered": "count", "coverage_known": "bool", "s85": "float",
    "savg": "float", "tr_pct": "float", "tr_savg": "float", "tr_s85": "float", "lon": "float",
    "lat": "float", "quality_flags": "string", "ml_label_ok": "flag",
}
PANDAS_DTYPES = {"string": "object", "int": "int64", "float": "float64", "bool": "boolean",
                 "count": "Int64", "flag": "bool"}
NON_NULL_COLUMNS = ("city", "country", "year", "location_id", "location_id_kind", "direction", "metric_type",
                    "data_kind", "flow_scope", "osm_match_status", "coverage_known", "ml_label_ok")
VOCABULARY = {"data_kind": DATA_KINDS, "flow_scope": FLOW_SCOPES, "osm_match_status": OSM_MATCH_STATUSES,
              "location_id_kind": ("source_id", "geometry_derived")}
GEOMETRY_TYPES = {"Point", "LineString", "MultiLineString"}
QUALITY_COLUMNS = ("city", "country", "years", "locations", "metric_types", "data_kinds", "ml_label_ok")
METADATA_COLUMNS = ("city_name", "country", "lat", "lon")
# quality_by_city.csv rounds ml_label_ok to 4 decimals
ML_RATE_TOLERANCE = 5e-5 + 1e-9

# ---------------------------------------------------------------- optional artifacts

# Properties of a Team 5 spatial_layers.geojson feature, as written by run() in
# assets/spatial_analysis.py (format taken from that code; no delivered file yet).
SPATIAL_LAYER_PROPERTIES = ("city", "year", "location_id", "metric_type", "value", "flow_scope", "data_kind",
                            "quality_flags", "imputed_any", "cluster_method", "cluster_id", "lisa_quadrant",
                            "lisa_p_value", "lisa_q_value", "lisa_significant")
LISA_QUADRANTS = ("HH", "LL", "HL", "LH", "Not Significant")
# Names a GeoJSON "crs" member may carry for lon/lat WGS84 (RFC 7946 default when absent)
WGS84_CRS_NAMES = {"urn:ogc:def:crs:OGC:1.3:CRS84", "urn:ogc:def:crs:EPSG::4326", "EPSG:4326"}


def read_spatial_layers(path: Path) -> dict[tuple[str, int], list[dict]]:
    """Team 5 spatial_layers.geojson -> features by (city, year), each as properties + lon/lat.

    Parsed with json, not gpd.read_file, so booleans and nulls keep their JSON types.
    Raises ValueError for any schema problem (the capability is then off: invalid_schema).
    """
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"not valid JSON ({exc})") from None
    if not isinstance(document, dict) or document.get("type") != "FeatureCollection":
        raise ValueError("not a GeoJSON FeatureCollection")
    crs = (document.get("crs") or {}).get("properties", {}).get("name")
    if crs is not None and crs not in WGS84_CRS_NAMES:
        raise ValueError(f"CRS must be EPSG:4326 / CRS84, found {crs}")
    layers: dict[tuple[str, int], list[dict]] = {}
    seen: set[tuple] = set()
    for index, feature in enumerate(document.get("features") or []):
        properties = feature.get("properties") or {}
        missing = [p for p in SPATIAL_LAYER_PROPERTIES if p not in properties]
        if missing:
            raise ValueError(f"feature {index}: missing properties {missing}")
        geometry = feature.get("geometry") or {}
        coordinates = geometry.get("coordinates") or []
        if geometry.get("type") != "Point" or len(coordinates) < 2:
            raise ValueError(f"feature {index}: geometry must be a Point")
        lon, lat = float(coordinates[0]), float(coordinates[1])
        if not (math.isfinite(lon) and math.isfinite(lat) and -180 <= lon <= 180 and -90 <= lat <= 90):
            raise ValueError(f"feature {index}: coordinates ({lon}, {lat}) outside EPSG:4326 degrees")
        checks = {
            "year": isinstance(properties["year"], int) and YEAR_MIN <= properties["year"] <= YEAR_MAX,
            "cluster_id": isinstance(properties["cluster_id"], int),
            "lisa_quadrant": properties["lisa_quadrant"] in LISA_QUADRANTS,
            "data_kind": properties["data_kind"] in DATA_KINDS,
            "flow_scope": properties["flow_scope"] in FLOW_SCOPES,
            "lisa_significant": isinstance(properties["lisa_significant"], bool),
        }
        wrong = [name for name, ok in checks.items() if not ok]
        if wrong:
            raise ValueError(f"feature {index}: invalid {wrong}")
        key = (properties["city"], properties["year"], str(properties["location_id"]))
        if key in seen:
            raise ValueError(f"duplicated (city, year, location_id) {key}")
        seen.add(key)
        layers.setdefault(key[:2], []).append({**properties, "location_id": key[2], "lon": lon, "lat": lat})
    if not layers:
        raise ValueError("no features")
    return layers


@dataclass(frozen=True)
class ReaderContext:
    """What a reader may check an artifact against."""

    data_fingerprint: str  # data_version of traffic_clean.parquet (first 12 hex chars of its SHA-256)
    # casefolded city names of traffic_clean; None when unknown (a reader tested on its own)
    cities: frozenset[str] | None = None


class DataVersionMismatch(ValueError):
    """The artifact was computed from another traffic_clean.parquet than the one loaded."""


class ArtifactNotFound(ValueError):
    """The artifact folder holds files, but none the reader serves (reason not_found)."""


EDA_FIELDS = ("city", "metric_type", "flow_scope", "osm_type", "year_window", "n_locations", "n_observations",
              "mean", "median", "iqr", "p10", "p90", "missing_lanes_rate", "missing_maxspeed_rate")


def read_eda_summary(path: Path, context: ReaderContext) -> dict[str, list[EdaStat]]:
    """Team 2 outputs/eda/eda_summary.json -> `by_city_road_type` rows by city, in file order.

    Each row is validated with the contract model EdaStat. The `tests` block is not served by v1.
    """
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"not valid JSON ({exc})") from None
    if not isinstance(document, dict) or not isinstance(document.get("by_city_road_type"), list):
        raise ValueError("expected an object with a 'by_city_road_type' list")
    version = document.get("data_version")
    if version != context.data_fingerprint:
        raise DataVersionMismatch(f"data_version {version!r} differs from traffic_clean.parquet "
                                  f"{context.data_fingerprint!r}")
    by_city: dict[str, list[EdaStat]] = {}
    seen: set[tuple] = set()
    for index, row in enumerate(document["by_city_road_type"]):
        missing = [f for f in EDA_FIELDS if f not in (row if isinstance(row, dict) else {})]
        if missing:
            raise ValueError(f"by_city_road_type[{index}]: missing fields {missing}")
        try:
            stat = EdaStat.model_validate({f: row[f] for f in EDA_FIELDS})
        except ValueError as exc:  # pydantic.ValidationError is a ValueError
            raise ValueError(f"by_city_road_type[{index}]: {exc}") from None
        key = (stat.city, stat.metric_type, stat.flow_scope, stat.osm_type)
        if key in seen:
            raise ValueError(f"duplicated (city, metric_type, flow_scope, osm_type) {key}")
        seen.add(key)
        by_city.setdefault(stat.city, []).append(stat)
    if not by_city:
        raise ValueError("by_city_road_type is empty")
    return by_city


# Properties of the Team 4 graph_features.parquet, as written by gd2.ipynb (format read from
# the artifact delivered on feature/team4-graph-features). The artifact also carries osm_type,
# flow_scope, direction, n_edges_matched, matched_osmids and data_version; only the columns
# below plus data_version are validated and served by contract v1. The artifact has no year:
# one row per (city, location_id) describes the road segment of the location, so it serves
# every year of the API.
GRAPH_PROPERTIES = ("city", "location_id", "betweenness_length", "betweenness_time",
                    "betweenness_local_2km", "betweenness_local_5km", "degree_avg", "closeness_avg",
                    "intersection_density_300m", "graph_match_status", "direction_mode")
GRAPH_FEATURE_COLUMNS = GRAPH_PROPERTIES[2:9]
GRAPH_MATCH_STATUSES = ("matched", "no_osmid", "osmid_not_in_graph")


def _text(value: Any, column: str, index: int) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"row {index}: {column} must be a non-empty string")
    return value


def _number(value: Any, column: str, index: int) -> float:
    if pd.isna(value) or isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f"row {index}: {column} must be a number")
    return float(value)


def _optional_float(value: Any, column: str, index: int) -> float | None:
    """NaN/NA -> None (null in responses); a real number keeps its value, 0 stays 0."""
    return None if pd.isna(value) else _number(value, column, index)


def read_graph_features(path: Path, context: ReaderContext) -> dict[str, list[dict]]:
    """Team 4 outputs/graph/graph_features.parquet -> graph feature rows by city.

    One row per (city, location_id), never multiplied: the features come from the road network,
    not from a year. Unmatched locations keep their row with null features and their sensor
    coordinates. Raises ValueError for any schema problem and DataVersionMismatch when the file
    was computed from another traffic_clean.parquet.
    """
    frame = pd.read_parquet(path)
    required = GRAPH_PROPERTIES + ("lon", "lat", "data_version")
    missing = [c for c in required if c not in frame.columns]
    if missing:
        raise ValueError(f"missing columns {missing}")
    if frame.empty:
        raise ValueError("no rows")
    versions = sorted({str(v) for v in frame["data_version"].dropna().unique()})
    if len(versions) != 1:
        raise ValueError(f"data_version must be one value, found {versions or 'none'}")
    if versions[0] != context.data_fingerprint:
        raise DataVersionMismatch(f"data_version {versions[0]!r} differs from traffic_clean.parquet "
                                  f"{context.data_fingerprint!r}")
    by_city: dict[str, list[dict]] = {}
    seen: set[tuple[str, str]] = set()
    for index, row in enumerate(frame.itertuples(index=False)):
        city = _text(row.city, "city", index)
        location_id = _text(row.location_id, "location_id", index)
        if (city, location_id) in seen:
            raise ValueError(f"duplicated (city, location_id) {(city, location_id)}")
        seen.add((city, location_id))
        status = _text(row.graph_match_status, "graph_match_status", index)
        if status not in GRAPH_MATCH_STATUSES:
            raise ValueError(f"row {index}: unknown graph_match_status {status!r}")
        lon, lat = _number(row.lon, "lon", index), _number(row.lat, "lat", index)
        if not (math.isfinite(lon) and -180 <= lon <= 180):
            raise ValueError(f"row {index}: lon {lon} outside EPSG:4326 degrees")
        if not (math.isfinite(lat) and -90 <= lat <= 90):
            raise ValueError(f"row {index}: lat {lat} outside EPSG:4326 degrees")
        direction_mode = None if pd.isna(row.direction_mode) else _text(row.direction_mode, "direction_mode", index)
        features = {column: _optional_float(getattr(row, column), column, index)
                    for column in GRAPH_FEATURE_COLUMNS}
        by_city.setdefault(city, []).append({**features, "city": city, "location_id": location_id,
                                             "graph_match_status": status, "direction_mode": direction_mode,
                                             "lon": lon, "lat": lat})
    if not by_city:
        raise ValueError("no rows")
    return by_city


# ---------------------------------------------------------------- Team 3 temporal

TEMPORAL_UNIT = "vehicles/day"
# Columns of temporal_panel.parquet (Team 3) that the API validates and needs. The artifact also
# carries the balanced-panel flags (is_strict_balanced, panel_tier, selection_reason, ...); only
# the columns below plus data_version are used by contract v1.
TEMPORAL_PANEL_PROPERTIES = ("city", "year", "location_id", "direction", "metric_type", "value",
                             "data_kind", "flow_scope", "quality_flags", "unit", "selection_status",
                             "data_version")
TEMPORAL_PANEL_COLUMNS = ("city", "year", "location_id", "direction", "metric_type", "value",
                          "data_kind", "flow_scope", "quality_flags")
# One row of temporal_summary.json `by_city_year`. `median` (not `mean`) is served because the
# file's base-2019 index and the Mann-Kendall/Theil-Sen tests are also median-based.
TEMPORAL_SUMMARY_FIELDS = ("city", "metric_type", "dominant_flow_scope", "year", "n_locations",
                           "median", "base_2019_index_median")
# station_mann_kendall_theil_sen.parquet has no data_version column: it is checked against the
# panel only by its (city, metric_type, location_id, direction) keys and value types.
TEMPORAL_STATION_FIELDS = ("city", "metric_type", "location_id", "direction",
                           "theil_sen_slope_veh_yr", "p_adj_bh", "trend_class_fdr")


def _integer(value: Any, column: str, index: int) -> int:
    if isinstance(value, bool) or not isinstance(value, numbers.Integral):
        raise ValueError(f"row {index}: {column} must be an integer")
    return int(value)


def read_temporal_panel(path: Path, context: ReaderContext) -> dict[str, pd.DataFrame]:
    """Team 3 temporal_panel.parquet -> panel rows by city, one row per (station, year, series).

    The panel is a station-year table: one row per (city, year, location_id, direction, metric_type).
    Raises ValueError for any schema problem and DataVersionMismatch when the file was computed from
    another traffic_clean.parquet.
    """
    frame = pd.read_parquet(path)
    missing = [c for c in TEMPORAL_PANEL_PROPERTIES if c not in frame.columns]
    if missing:
        raise ValueError(f"missing columns {missing}")
    if frame.empty:
        raise ValueError("no rows")
    versions = sorted({str(v) for v in frame["data_version"].dropna().unique()})
    if len(versions) != 1:
        raise ValueError(f"data_version must be one value, found {versions or 'none'}")
    if versions[0] != context.data_fingerprint:
        raise DataVersionMismatch(f"data_version {versions[0]!r} differs from traffic_clean.parquet "
                                  f"{context.data_fingerprint!r}")
    seen: set[tuple] = set()
    for index, row in enumerate(frame.itertuples(index=False)):
        city = _text(row.city, "city", index)
        location_id = _text(row.location_id, "location_id", index)
        direction = _text(row.direction, "direction", index)
        metric_type = _text(row.metric_type, "metric_type", index)
        _text(row.data_kind, "data_kind", index)
        _text(row.selection_status, "selection_status", index)
        if row.data_kind not in DATA_KINDS:
            raise ValueError(f"row {index}: unknown data_kind {row.data_kind!r}")
        if row.flow_scope not in FLOW_SCOPES:
            raise ValueError(f"row {index}: unknown flow_scope {row.flow_scope!r}")
        if row.unit != TEMPORAL_UNIT:
            raise ValueError(f"row {index}: unit must be {TEMPORAL_UNIT!r}, found {row.unit!r}")
        year = _integer(row.year, "year", index)
        if not YEAR_MIN <= year <= YEAR_MAX:
            raise ValueError(f"row {index}: year {year} outside {YEAR_MIN}-{YEAR_MAX}")
        value = _number(row.value, "value", index)
        if value < 0:
            raise ValueError(f"row {index}: negative value {value}")
        key = (city, year, location_id, direction, metric_type)
        if key in seen:
            raise ValueError(f"duplicated (city, year, location_id, direction, metric_type) {key}")
        seen.add(key)
    out = frame.loc[:, list(TEMPORAL_PANEL_COLUMNS)].copy()
    return {city: group.reset_index(drop=True) for city, group in out.groupby("city", sort=True)}


def read_temporal_summary(path: Path, context: ReaderContext) -> dict[str, Any]:
    """Team 3 temporal_summary.json -> base_year, by_city_year rows by city and city-level tests.

    Each `by_city_year` row is a city-level yearly aggregate; `tests` holds the
    mann_kendall_theil_sen_station_panel result per (city, metric_type, flow_scope). Raises
    ValueError for a schema problem and DataVersionMismatch for another traffic_clean.parquet.
    """
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"not valid JSON ({exc})") from None
    if not isinstance(document, dict):
        raise ValueError("expected a JSON object")
    version = document.get("data_version")
    if version != context.data_fingerprint:
        raise DataVersionMismatch(f"data_version {version!r} differs from traffic_clean.parquet "
                                  f"{context.data_fingerprint!r}")
    if document.get("unit") != TEMPORAL_UNIT:
        raise ValueError(f"unit must be {TEMPORAL_UNIT!r}, found {document.get('unit')!r}")
    base_year = _integer(document.get("base_year"), "base_year", -1)
    if not YEAR_MIN <= base_year <= YEAR_MAX:
        raise ValueError(f"base_year {base_year} outside {YEAR_MIN}-{YEAR_MAX}")
    rows = document.get("by_city_year")
    if not isinstance(rows, list) or not rows:
        raise ValueError("expected a non-empty 'by_city_year' list")
    by_city: dict[str, list[dict]] = {}
    seen: set[tuple] = set()
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"by_city_year[{index}]: must be an object")
        missing = [f for f in TEMPORAL_SUMMARY_FIELDS if f not in row]
        if missing:
            raise ValueError(f"by_city_year[{index}]: missing fields {missing}")
        city = _text(row["city"], "city", index)
        metric_type = _text(row["metric_type"], "metric_type", index)
        flow_scope = row["dominant_flow_scope"]
        if flow_scope not in FLOW_SCOPES:
            raise ValueError(f"by_city_year[{index}]: unknown dominant_flow_scope {flow_scope!r}")
        year = _integer(row["year"], "year", index)
        if not YEAR_MIN <= year <= YEAR_MAX:
            raise ValueError(f"by_city_year[{index}]: year {year} outside {YEAR_MIN}-{YEAR_MAX}")
        n_locations = _integer(row["n_locations"], "n_locations", index)
        if n_locations < 0:
            raise ValueError(f"by_city_year[{index}]: negative n_locations")
        median = _optional_float(row["median"], "median", index)
        base_index = _optional_float(row["base_2019_index_median"], "base_2019_index_median", index)
        if row.get("data_version", version) != version:
            raise ValueError(f"by_city_year[{index}]: data_version {row.get('data_version')!r} differs "
                             f"from the document version {version!r}")
        key = (city, metric_type, flow_scope, year)
        if key in seen:
            raise ValueError(f"duplicated (city, metric_type, dominant_flow_scope, year) {key}")
        seen.add(key)
        by_city.setdefault(city, []).append({"city": city, "metric_type": metric_type,
                                            "flow_scope": flow_scope, "year": year,
                                            "n_locations": n_locations, "median": median,
                                            "base_year_index": base_index})
    if not by_city:
        raise ValueError("by_city_year is empty")
    tests: dict[tuple[str, str, str], dict] = {}
    raw_tests = document.get("tests") or []
    if not isinstance(raw_tests, list):
        raise ValueError("'tests' must be a list")
    for index, row in enumerate(raw_tests):
        if not isinstance(row, dict):
            raise ValueError(f"tests[{index}]: must be an object")
        missing = [f for f in ("city", "metric_type", "flow_scope") if f not in row]
        if missing:
            raise ValueError(f"tests[{index}]: missing fields {missing}")
        city = _text(row["city"], "city", index)
        metric_type = _text(row["metric_type"], "metric_type", index)
        flow_scope = row["flow_scope"]
        if flow_scope not in FLOW_SCOPES:
            raise ValueError(f"tests[{index}]: unknown flow_scope {flow_scope!r}")
        key = (city, metric_type, flow_scope)
        if key in tests:
            raise ValueError(f"duplicated (city, metric_type, flow_scope) {key}")
        tests[key] = {
            "theil_sen_slope": _optional_float(row.get("median_theil_sen_veh_per_yr"),
                                               "median_theil_sen_veh_per_yr", index),
            "p_value": _optional_float(row.get("p_adj"), "p_adj", index),
        }
    return {"base_year": base_year, "by_city": by_city, "tests": tests}


def read_temporal_station_trends(path: Path, context: ReaderContext) -> dict[str, dict[tuple, dict]]:
    """Team 3 station_mann_kendall_theil_sen.parquet -> station trend rows by city.

    One row per station series (city, metric_type, location_id, direction). The file has no
    data_version column, so the caller can only check its keys and types. Raises ValueError for
    any schema problem.
    """
    frame = pd.read_parquet(path)
    missing = [c for c in TEMPORAL_STATION_FIELDS if c not in frame.columns]
    if missing:
        raise ValueError(f"missing columns {missing}")
    if frame.empty:
        raise ValueError("no rows")
    by_city: dict[str, dict[tuple, dict]] = {}
    seen: set[tuple] = set()
    for index, row in enumerate(frame.itertuples(index=False)):
        city = _text(row.city, "city", index)
        location_id = _text(row.location_id, "location_id", index)
        direction = _text(row.direction, "direction", index)
        metric_type = _text(row.metric_type, "metric_type", index)
        trend = None if pd.isna(row.trend_class_fdr) else _text(row.trend_class_fdr, "trend_class_fdr", index)
        key = (city, location_id, metric_type, direction)
        if key in seen:
            raise ValueError(f"duplicated (city, location_id, metric_type, direction) {key}")
        seen.add(key)
        by_city.setdefault(city, {})[(metric_type, location_id, direction)] = {
            "theil_sen_slope": _optional_float(row.theil_sen_slope_veh_yr, "theil_sen_slope_veh_yr", index),
            "p_value": _optional_float(row.p_adj_bh, "p_adj_bh", index),
            "trend": trend,
        }
    if not by_city:
        raise ValueError("no rows")
    return by_city


# ---------------------------------------------------------------- Team 6 model

# The ten model inputs of plan 3B.5 and their type in model_schema.json: the FEATURES of
# assets/train_traffic_model.py. Adding or removing one is a contract change.
MODEL_FIELD_TYPES = {"city": "str", "year": "int", "direction": "str", "flow_scope": "str", "osm_type": "str",
                     "osm_lanes": "float", "osm_maxspeed": "float", "osm_oneway_implied": "bool",
                     "lon": "float", "lat": "float"}
MODEL_TARGET = "AADT"
MODEL_TARGET_UNIT = "vehicles_per_day"
MODEL_TARGET_TRANSFORM = "log10"
MODEL_BUNDLE_KEYS = ("pipeline", "features", "target_transform", "smearing_factor")


@dataclass(frozen=True)
class ModelField:
    """One entry of model_schema.json `fields`: the training domain of one model input."""

    type: str  # str | int | float | bool, as in MODEL_FIELD_TYPES
    required: bool
    allowed: tuple[str, ...] | None = None  # str fields only
    min: float | None = None  # int and float fields only
    max: float | None = None
    unit: str | None = None


@dataclass(frozen=True)
class ModelSchema:
    model_version: str
    data_version: str  # fingerprint of the traffic_clean.parquet the model was trained on
    trained_at: str
    fields: dict[str, ModelField]
    document: dict[str, Any] = field(default_factory=dict, compare=False, repr=False)  # served by /model/schema


@dataclass(frozen=True)
class ModelBundle:
    """model_pipeline.joblib: a fitted scikit-learn pipeline predicting log10(AADT)."""

    pipeline: Any
    features: tuple[str, ...]  # column order of the pipeline input
    smearing_factor: float  # Duan factor applied after 10 ** prediction


def _model_field(name: str, spec: Any) -> ModelField:
    where = f"fields.{name}"
    if not isinstance(spec, dict):
        raise ValueError(f"{where}: must be an object")
    kind = spec.get("type")
    if kind != MODEL_FIELD_TYPES[name]:
        raise ValueError(f"{where}: type must be {MODEL_FIELD_TYPES[name]!r}, found {kind!r}")
    if not isinstance(spec.get("required"), bool):
        raise ValueError(f"{where}: required must be true or false")
    allowed = spec.get("allowed")
    if allowed is not None:
        if kind != "str" or not isinstance(allowed, list) or not allowed \
                or not all(isinstance(value, str) and value for value in allowed):
            raise ValueError(f"{where}: allowed must be a non-empty list of strings, on a str field only")
        allowed = tuple(allowed)
    bounds: dict[str, float | None] = {}
    for key in ("min", "max"):
        value = spec.get(key)
        if value is not None and (kind not in ("int", "float") or isinstance(value, bool)
                                  or not isinstance(value, numbers.Real) or not math.isfinite(value)):
            raise ValueError(f"{where}: {key} must be a finite number, on an int or float field only")
        bounds[key] = None if value is None else float(value)
    if bounds["min"] is not None and bounds["max"] is not None and bounds["min"] > bounds["max"]:
        raise ValueError(f"{where}: min {bounds['min']} is above max {bounds['max']}")
    unit = spec.get("unit")
    if unit is not None and not isinstance(unit, str):
        raise ValueError(f"{where}: unit must be a string")
    return ModelField(kind, spec["required"], allowed, bounds["min"], bounds["max"], unit)


def read_model_schema(path: Path, context: ReaderContext) -> ModelSchema:
    """Team 6 outputs/ml/model_schema.json (plan 3B.5) -> ModelSchema.

    `fields` must hold exactly the ten MODEL_FIELD_TYPES. Unlike the other artifacts, a
    data_version other than the loaded parquet does not switch the capability off: Team 6 keeps
    the current model when a retrain is not better (3B.5), so an older data_version is expected.
    /predict reports it in `warnings`. Raises ValueError for any schema problem.
    """
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"not valid JSON ({exc})") from None
    if not isinstance(document, dict):
        raise ValueError("expected a JSON object")
    for key in ("model_version", "data_version", "trained_at"):
        if not isinstance(document.get(key), str) or not document[key]:
            raise ValueError(f"{key} must be a non-empty string")
    if document.get("target") != MODEL_TARGET:
        raise ValueError(f"target must be {MODEL_TARGET!r}, found {document.get('target')!r}")
    if document.get("target_unit") != MODEL_TARGET_UNIT:
        raise ValueError(f"target_unit must be {MODEL_TARGET_UNIT!r}, found {document.get('target_unit')!r}")
    fields = document.get("fields")
    if not isinstance(fields, dict):
        raise ValueError("expected a 'fields' object")
    if set(fields) != set(MODEL_FIELD_TYPES):
        raise ValueError(f"fields must be exactly {sorted(MODEL_FIELD_TYPES)}: missing "
                         f"{sorted(set(MODEL_FIELD_TYPES) - set(fields))}, unexpected {sorted(set(fields) - set(MODEL_FIELD_TYPES))}")
    if document["data_version"] != context.data_fingerprint:
        logger.warning("model_schema.json: model trained on data %s, traffic_clean.parquet is %s",
                       document["data_version"], context.data_fingerprint)
    return ModelSchema(model_version=document["model_version"], data_version=document["data_version"],
                       trained_at=document["trained_at"],
                       fields={name: _model_field(name, fields[name]) for name in MODEL_FIELD_TYPES},
                       document=document)


def read_model_pipeline(path: Path, context: ReaderContext) -> ModelBundle:
    """Team 6 outputs/ml/model_pipeline.joblib -> ModelBundle.

    The file is the dict that assets/train_traffic_model.py dumps: {"pipeline", "features",
    "target_transform": "log10", "smearing_factor"}. joblib unpickles it, which runs code from the
    file, so only the path declared in config.py is ever loaded. A file saved with another
    scikit-learn version is rejected: scikit-learn does not support that and may predict wrongly.
    Raises ValueError for any format problem.
    """
    import joblib  # imported here: unpickling pulls in scikit-learn, needed only when the file exists
    from sklearn.exceptions import InconsistentVersionWarning

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", InconsistentVersionWarning)
        try:
            bundle = joblib.load(path)
        except OSError:
            raise
        except Exception as exc:  # any unpickling failure: the file is not a model bundle
            raise ValueError(f"cannot unpickle ({type(exc).__name__}: {exc})") from None
    version_warnings = [str(w.message) for w in caught if issubclass(w.category, InconsistentVersionWarning)]
    if version_warnings:
        raise ValueError(f"saved with another scikit-learn version: {version_warnings[0]}")
    if not isinstance(bundle, dict):
        raise ValueError(f"expected the dict written by assets/train_traffic_model.py, found {type(bundle).__name__}")
    missing = [key for key in MODEL_BUNDLE_KEYS if key not in bundle]
    if missing:
        raise ValueError(f"missing keys {missing}")
    if not callable(getattr(bundle["pipeline"], "predict", None)):
        raise ValueError("pipeline has no predict()")
    features = bundle["features"]
    if not isinstance(features, (list, tuple)) or not all(isinstance(f, str) for f in features) \
            or sorted(features) != sorted(MODEL_FIELD_TYPES):
        raise ValueError(f"features must be the ten model inputs {sorted(MODEL_FIELD_TYPES)}, found {features!r}")
    if bundle["target_transform"] != MODEL_TARGET_TRANSFORM:
        raise ValueError(f"target_transform must be {MODEL_TARGET_TRANSFORM!r}, found {bundle['target_transform']!r}")
    smearing = bundle["smearing_factor"]
    if isinstance(smearing, bool) or not isinstance(smearing, numbers.Real) \
            or not math.isfinite(smearing) or smearing <= 0:
        raise ValueError(f"smearing_factor must be a positive number, found {smearing!r}")
    return ModelBundle(pipeline=bundle["pipeline"], features=tuple(features), smearing_factor=float(smearing))


def check_model_pair(bundle: ModelBundle, schema: ModelSchema) -> None:
    """Predict one row built from the schema, so a pipeline that cannot run here (missing column,
    unfitted, incompatible pickle) fails at startup instead of on the first request.
    Raises ValueError."""
    from .services.prediction import model_input, predict_aadt  # services import loaders' types

    values: dict[str, Any] = {}
    for name, spec in schema.fields.items():
        if spec.allowed:
            values[name] = spec.allowed[0]
        elif spec.min is not None and spec.max is not None:
            values[name] = (spec.min + spec.max) / 2
        else:
            values[name] = None
    try:
        value = predict_aadt(bundle, model_input(values, schema, bundle.features))
    except Exception as exc:  # whatever the pipeline raises, it cannot serve predictions
        raise ValueError(f"test prediction failed ({type(exc).__name__}: {exc})") from None
    if not math.isfinite(value):
        raise ValueError(f"test prediction is not finite ({value})")


# Readers of optional artifacts, by artifact name: reader(path, context) returns the parsed
# artifact or raises ValueError for a schema problem (DataVersionMismatch for another data
# version). An artifact that exists but has no reader is reported as "not_integrated".
OPTIONAL_READERS: dict[str, Callable[[Path, ReaderContext], Any]] = {
    "eda_summary": read_eda_summary,
    "graph_features": read_graph_features,
    "spatial_layers": lambda path, context: read_spatial_layers(path),
    "temporal_panel": read_temporal_panel,
    "temporal_summary": read_temporal_summary,
    "temporal_station_trends": read_temporal_station_trends,
    "model_pipeline": read_model_pipeline,
    "model_schema": read_model_schema,
}


def optional_readers() -> dict[str, Callable[[Path, ReaderContext], Any]]:
    """OPTIONAL_READERS plus the readers of the stage 3 artifacts (backend/extension_readers.py)."""
    from .extension_readers import EXTENSION_READERS  # imported here: that module imports this one

    return {**OPTIONAL_READERS, **EXTENSION_READERS}


class RequiredDataError(RuntimeError):
    """One of the three Team 1 files is missing or invalid: the server must not report ready."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("required Team 1 data is missing or invalid:\n- " + "\n- ".join(problems))


# ---------------------------------------------------------------- reading


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_fingerprint(path: Path) -> str:
    """First 12 hex characters of the file SHA-256 (the data_version used by Teams 2 and 4)."""
    return file_sha256(path)[:12]


def cast_traffic(frame: pd.DataFrame) -> pd.DataFrame:
    """Cast the layer 2 columns to their kinds; missing values stay missing (never 0)."""
    out = frame.copy()
    for column, kind in TRAFFIC_SCHEMA.items():
        dtype = PANDAS_DTYPES[kind]
        if kind == "string":
            out[column] = out[column].astype(object).where(out[column].notna(), None)
        elif str(out[column].dtype) != dtype:
            out[column] = out[column].astype(dtype)
    return out


def read_traffic_clean(path: Path) -> gpd.GeoDataFrame:
    return cast_traffic(gpd.read_parquet(path))


# pandas' default C float parser can be off by one ULP on 17-digit values
# (e.g. Manchester lat 53.479477115125746 -> 53.47947711512575), so API output
# would depend on the machine/pandas build. "round_trip" matches Python float().
def read_quality_by_city(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, encoding="utf-8", float_precision="round_trip")


def read_cities_metadata(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, encoding="utf-8", float_precision="round_trip")


# ---------------------------------------------------------------- validation


def _names(values) -> str:
    values = sorted(str(v) for v in values)
    return ", ".join(values[:10]) + (f" ... ({len(values)} in total)" if len(values) > 10 else "")


def validate_traffic(raw: gpd.GeoDataFrame) -> tuple[gpd.GeoDataFrame | None, list[str]]:
    """Check columns, CRS, dtypes, vocabularies, years, geometry and the logical key rule."""
    problems: list[str] = []
    missing = [c for c in TRAFFIC_SCHEMA if c not in raw.columns]
    if missing:
        return None, [f"traffic_clean: missing columns {missing}"]
    if raw.crs is None or raw.crs.to_epsg() != 4326:
        problems.append(f"traffic_clean: CRS must be EPSG:4326, found {raw.crs}")
    try:
        frame = cast_traffic(raw)
    except (TypeError, ValueError) as exc:
        return None, problems + [f"traffic_clean: column types do not match the schema ({exc})"]

    for column in NON_NULL_COLUMNS:
        nulls = int(frame[column].isna().sum())
        if nulls:
            problems.append(f"traffic_clean: {nulls} null values in {column}")
    out_of_range = frame.loc[~frame["year"].between(YEAR_MIN, YEAR_MAX), "year"].unique()
    if len(out_of_range):
        problems.append(f"traffic_clean: years outside {YEAR_MIN}-{YEAR_MAX}: {_names(out_of_range)}")
    for column, allowed in VOCABULARY.items():
        unknown = set(frame[column].dropna()) - set(allowed)
        if unknown:
            problems.append(f"traffic_clean: unknown {column} values: {_names(unknown)}")
    negative = int((frame["value"] < 0).sum())
    if negative:
        problems.append(f"traffic_clean: {negative} negative values")

    geometry = frame.geometry
    if geometry.isna().any() or geometry.is_empty.any():
        problems.append("traffic_clean: missing or empty geometry")
    else:
        types = set(geometry.geom_type) - GEOMETRY_TYPES
        if types:
            problems.append(f"traffic_clean: unexpected geometry types {_names(types)}")
        if not geometry.is_valid.all():
            problems.append(f"traffic_clean: {int((~geometry.is_valid).sum())} invalid geometries")
    bad_points = ~(frame["lon"].between(-180, 180) & frame["lat"].between(-90, 90))
    bad_points &= frame["lon"].notna() & frame["lat"].notna()
    if bad_points.any():
        problems.append(f"traffic_clean: {int(bad_points.sum())} lon/lat outside EPSG:4326 degrees")

    # Logical key: rows may share a key only as flagged by the source (duplicate_key),
    # and training labels never share a key.
    duplicated = frame.duplicated(list(LOGICAL_KEY), keep=False)
    flagged = frame["quality_flags"].fillna("").str.contains(r"(?:^|;)duplicate_key(?:;|$)")
    if not (duplicated == flagged).all():
        problems.append(f"traffic_clean: {int((duplicated & ~flagged).sum())} rows share a logical key "
                        f"without duplicate_key, {int((flagged & ~duplicated).sum())} flagged rows are unique")
    labels = frame[frame["ml_label_ok"]]
    if labels.duplicated(list(LOGICAL_KEY)).any():
        problems.append("traffic_clean: ml_label_ok rows share a logical key")
    if not (frame["coverage_known"].fillna(False).astype(bool) == frame["months_covered"].notna()).all():
        problems.append("traffic_clean: coverage_known does not match months_covered being known")
    return (frame if not problems else None), problems


def _per_city(traffic: pd.DataFrame) -> pd.DataFrame:
    grouped = traffic.groupby("city")
    return pd.DataFrame({
        "year_min": grouped["year"].min(), "year_max": grouped["year"].max(),
        "locations": grouped["location_id"].nunique(),
        "metric_types": grouped["metric_type"].agg(lambda s: sorted(s.unique())),
        "data_kinds": grouped["data_kind"].agg(lambda s: sorted(s.unique())),
        "ml_label_ok": grouped["ml_label_ok"].mean(),
    })


def validate_quality(quality: pd.DataFrame, traffic: pd.DataFrame) -> list[str]:
    """quality_by_city.csv must describe exactly the cities and values of traffic_clean.parquet."""
    from .services.metadata import parse_year_range, split_list

    missing = [c for c in QUALITY_COLUMNS if c not in quality.columns]
    if missing:
        return [f"quality_by_city: missing columns {missing}"]
    problems = []
    if quality["city"].duplicated().any():
        problems.append(f"quality_by_city: duplicated cities {_names(quality.loc[quality.city.duplicated(), 'city'])}")
    expected = _per_city(traffic)
    cities, known = set(quality["city"]), set(expected.index)
    if cities != known:
        problems.append(f"quality_by_city: cities differ from traffic_clean "
                        f"(only in quality: {_names(cities - known) or '-'}; only in parquet: {_names(known - cities) or '-'})")
    for row in quality[quality["city"].isin(known)].itertuples(index=False):
        exp = expected.loc[row.city]
        try:
            years = parse_year_range(row.years)
        except ValueError:
            problems.append(f"quality_by_city: {row.city} years {row.years!r} is not YYYY-YYYY")
            continue
        mismatches = []
        if years != (exp.year_min, exp.year_max):
            mismatches.append(f"years {row.years} vs {exp.year_min}-{exp.year_max}")
        if int(row.locations) != exp.locations:
            mismatches.append(f"locations {row.locations} vs {exp.locations}")
        if sorted(split_list(row.metric_types)) != exp.metric_types:
            mismatches.append(f"metric_types {row.metric_types} vs {';'.join(exp.metric_types)}")
        if sorted(split_list(row.data_kinds)) != exp.data_kinds:
            mismatches.append(f"data_kinds {row.data_kinds} vs {';'.join(exp.data_kinds)}")
        if not abs(float(row.ml_label_ok) - exp.ml_label_ok) <= ML_RATE_TOLERANCE:
            mismatches.append(f"ml_label_ok {row.ml_label_ok} vs {exp.ml_label_ok:.4f}")
        if mismatches:
            problems.append(f"quality_by_city: {row.city} does not match traffic_clean ({'; '.join(mismatches)})")
    return problems


def validate_metadata(metadata: pd.DataFrame, quality: pd.DataFrame) -> list[str]:
    missing = [c for c in METADATA_COLUMNS if c not in metadata.columns]
    if missing:
        return [f"cities_metadata: missing columns {missing}"]
    problems = []
    meta = metadata.set_index("city_name")
    absent = set(quality["city"]) - set(meta.index)
    if absent:
        problems.append(f"cities_metadata: cities missing {_names(absent)}")
    for row in quality[quality["city"].isin(meta.index)].itertuples(index=False):
        if meta.at[row.city, "country"] != row.country:
            problems.append(f"cities_metadata: {row.city} country {meta.at[row.city, 'country']} "
                            f"vs {row.country} in quality_by_city")
    lon, lat = pd.to_numeric(meta["lon"], errors="coerce"), pd.to_numeric(meta["lat"], errors="coerce")
    outside = meta.index[(lon.notna() & ~lon.between(-180, 180)) | (lat.notna() & ~lat.between(-90, 90))]
    if len(outside):
        problems.append(f"cities_metadata: lon/lat outside EPSG:4326 degrees for {_names(outside)}")
    return problems


def load_required(settings: Settings) -> tuple[gpd.GeoDataFrame, pd.DataFrame, pd.DataFrame, str]:
    paths = {artifact.name: settings.path(artifact) for artifact in settings.required}
    absent = [f"{a.name}: file not found ({a.path.as_posix()})" for a in settings.required
              if not paths[a.name].is_file()]
    if absent:
        raise RequiredDataError(absent)
    readers = {"traffic_clean": gpd.read_parquet, "quality_by_city": read_quality_by_city,
               "cities_metadata": read_cities_metadata}
    raw, problems = {}, []
    for name, reader in readers.items():
        try:
            raw[name] = reader(paths[name])
        except Exception as exc:  # any read failure is reported, never ignored
            problems.append(f"{name}: unreadable ({type(exc).__name__}: {exc})")
    if problems:
        raise RequiredDataError(problems)
    traffic, problems = validate_traffic(raw["traffic_clean"])
    if traffic is None:
        raise RequiredDataError(problems)
    problems = validate_quality(raw["quality_by_city"], traffic)
    problems += validate_metadata(raw["cities_metadata"], raw["quality_by_city"])
    if problems:
        raise RequiredDataError(problems)
    return traffic, raw["quality_by_city"], raw["cities_metadata"], file_fingerprint(paths["traffic_clean"])


def _missing(artifact: Artifact, reason: str, message: str) -> MissingArtifact:
    return MissingArtifact(name=artifact.name, team=artifact.team, path=artifact.path.as_posix(),
                           capability=artifact.capability, reason=reason, message=message)


def load_optional(settings: Settings, context: ReaderContext
                  ) -> tuple[dict[str, Any], list[MissingArtifact], dict[str, bool]]:
    """Load the optional artifacts; a capability is on only when all of its artifacts loaded."""
    loaded: dict[str, Any] = {}
    missing: list[MissingArtifact] = []
    readers = optional_readers()
    for artifact in settings.optional:
        path = settings.path(artifact)
        if artifact.per_city:
            if not (path.is_dir() and any(path.glob("*.parquet"))):
                missing.append(_missing(artifact, "not_found", "no <city>.parquet delivered in this folder"))
                continue
        elif not path.is_file():
            missing.append(_missing(artifact, "not_found", "file not delivered"))
            continue
        reader = readers.get(artifact.name)
        if reader is None:
            missing.append(_missing(artifact, "not_integrated", "file present, reader not integrated yet"))
            continue
        try:
            loaded[artifact.name] = reader(path, context)
        except DataVersionMismatch as exc:
            missing.append(_missing(artifact, "data_version_mismatch", str(exc)))
        except ArtifactNotFound as exc:
            missing.append(_missing(artifact, "not_found", str(exc)))
        except ValueError as exc:
            missing.append(_missing(artifact, "invalid_schema", str(exc)))
        except OSError as exc:
            missing.append(_missing(artifact, "unreadable", f"{type(exc).__name__}: {exc}"))
    if "model_pipeline" in loaded and "model_schema" in loaded:
        # The two Team 6 files are only usable together: the pipeline must run on schema inputs.
        try:
            check_model_pair(loaded["model_pipeline"], loaded["model_schema"])
        except ValueError as exc:
            del loaded["model_pipeline"]
            missing.append(_missing(settings.artifact("model_pipeline"), "invalid_schema",
                                    f"does not run on model_schema.json inputs: {exc}"))
    capabilities = {"traffic": True}
    for capability in CAPABILITIES:
        if capability != "traffic":
            needed = [a.name for a in settings.optional if a.capability == capability]
            capabilities[capability] = bool(needed) and all(name in loaded for name in needed)
    return loaded, missing, capabilities


# ---------------------------------------------------------------- store


@dataclass
class DataStore:
    """Everything the API serves, loaded once at startup."""

    traffic_by_city: dict[str, gpd.GeoDataFrame]
    cities: list[dict]
    metric_types: frozenset[str]
    rows_loaded: int
    data_fingerprint: str
    capabilities: dict[str, bool] = field(default_factory=lambda: {"traffic": True})
    missing_artifacts: list[MissingArtifact] = field(default_factory=list)
    artifacts: dict[str, Any] = field(default_factory=dict)
    # Layer responses by (layer_type, city, year, bbox, limit, geometry_mode); see services/layers.py
    layer_cache: dict[tuple, Any] = field(default_factory=dict)
    release: ReleasePointer | None = None  # plan v3.2: the bucket release being served; None on disk

    @property
    def model_loaded(self) -> bool:
        return bool(self.capabilities.get("predict", False))

    def city_frame(self, city: str) -> gpd.GeoDataFrame:
        try:
            return self.traffic_by_city[city]
        except KeyError:
            raise ApiError(ErrorCode.CITY_NOT_FOUND, f"city '{city}' not found",
                           {"city": city}) from None

    def missing_for(self, capability: str) -> list[MissingArtifact]:
        return [m for m in self.missing_artifacts if m.capability == capability]


def build_store(traffic: gpd.GeoDataFrame, quality: pd.DataFrame, metadata: pd.DataFrame,
                data_fingerprint: str) -> DataStore:
    from .services.metadata import build_city_summaries  # services import loaders' types

    ordered = add_logical_order(traffic)
    by_city = {city: frame for city, frame in ordered.groupby("city", sort=True)}
    return DataStore(
        traffic_by_city=by_city,
        cities=build_city_summaries(quality, metadata, traffic),
        metric_types=frozenset(traffic["metric_type"].unique()),
        rows_loaded=len(traffic),
        data_fingerprint=data_fingerprint,
    )


def load_store(settings: Settings) -> DataStore:
    """Load and validate everything at startup. Raises RequiredDataError when not ready.

    Under plan v3.2 (settings.s3) the release that current.json points to is downloaded first, and
    its traffic_clean.parquet must have the dataset_version (full SHA-256) of the pointer.
    """
    started = time.perf_counter()
    try:
        local, release = resolve_release(settings)
    except ReleaseError as exc:
        raise RequiredDataError([str(exc)]) from None
    traffic, quality, metadata, fingerprint = load_required(local)
    if release is not None:
        parquet = local.path(local.artifact("traffic_clean"))
        if file_sha256(parquet) != release.dataset_version:
            raise RequiredDataError([
                f"traffic_clean: {parquet} (data {fingerprint}) is not the file current.json names "
                f"(data {release.data_version}); delete {local.root} so that it is downloaded again"])
    store = build_store(traffic, quality, metadata, fingerprint)
    store.release = release
    store.artifacts, store.missing_artifacts, store.capabilities = load_optional(
        local, ReaderContext(data_fingerprint=fingerprint,
                             cities=frozenset(city.casefold() for city in store.traffic_by_city)))
    logger.info("loaded %d rows, %d cities (data %s%s) in %.2fs; capabilities %s; missing %s",
                store.rows_loaded, len(store.traffic_by_city), fingerprint,
                f", release {release.release_id}" if release else "", time.perf_counter() - started,
                store.capabilities, [f"{m.name}:{m.reason}" for m in store.missing_artifacts] or "none")
    return store


def get_settings(request: Request) -> Settings:
    """FastAPI dependency: the settings the app was created with."""
    return request.app.state.settings


def get_pipeline_status(request: Request) -> Any:
    """FastAPI dependency: the PipelineStatusReader created with the app (services/pipeline.py)."""
    return request.app.state.pipeline


def get_store(request: Request) -> DataStore:
    """FastAPI dependency: the store loaded at startup."""
    store = getattr(request.app.state, "store", None)
    if store is None:
        settings = request.app.state.settings
        raise ApiError(ErrorCode.ARTIFACT_UNAVAILABLE, "required Team 1 data is not loaded",
                       {"artifacts": [{"name": a.name, "team": a.team, "path": a.path.as_posix()}
                                      for a in settings.required]})
    return store
