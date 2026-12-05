"""Shared query validation and filtering for city/year/metric/flow/ml/coverage/bbox/limit.

Attribute filters run before the bbox filter, and both run before serialization. Frames keep
the order given by add_logical_order, so cutting at `limit` is always the same records.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable

import numpy as np
import pandas as pd

from .config import (COVERAGE_MIN_MONTHS, DEFAULT_LIMIT, FLOW_SCOPES, GEOMETRY_MODES, LOGICAL_KEY,
                     MAX_LIMIT, YEAR_MAX, YEAR_MIN)
from .errors import ApiError, ErrorCode

ORDER_COLUMN = "_order"


@dataclass(frozen=True)
class BBox:
    min_lon: float
    min_lat: float
    max_lon: float
    max_lat: float


@dataclass(frozen=True)
class TrafficFilters:
    city: str
    year: int | None = None
    metric_type: str | None = None
    flow_scope: str | None = None
    ml_only: bool = False
    coverage_ok: bool = False
    bbox: BBox | None = None
    geometry_mode: str = "point"
    limit: int = DEFAULT_LIMIT


def _invalid(message: str, **details) -> ApiError:
    return ApiError(ErrorCode.INVALID_FILTER, message, details)


def parse_bbox(raw: str | None) -> BBox | None:
    """Parse "min_lon,min_lat,max_lon,max_lat" in EPSG:4326."""
    if raw is None or raw == "":
        return None
    parts = raw.split(",")
    if len(parts) != 4:
        raise _invalid("bbox must be min_lon,min_lat,max_lon,max_lat", bbox=raw)
    try:
        min_lon, min_lat, max_lon, max_lat = (float(p) for p in parts)
    except ValueError:
        raise _invalid("bbox values must be numbers", bbox=raw) from None
    values = (min_lon, min_lat, max_lon, max_lat)
    if not all(math.isfinite(v) for v in values):
        raise _invalid("bbox values must be finite", bbox=raw)
    if not (-180 <= min_lon <= 180 and -180 <= max_lon <= 180 and -90 <= min_lat <= 90 and -90 <= max_lat <= 90):
        raise _invalid("bbox must be in EPSG:4326 degrees (lon -180..180, lat -90..90)", bbox=raw)
    if min_lon > max_lon or min_lat > max_lat:
        raise _invalid("bbox minimum must not exceed maximum", bbox=raw)
    return BBox(min_lon, min_lat, max_lon, max_lat)


def check_year(year: int | None) -> None:
    if year is not None and not YEAR_MIN <= year <= YEAR_MAX:
        raise _invalid(f"year must be between {YEAR_MIN} and {YEAR_MAX}", year=year)


def check_limit(limit: int, max_limit: int = MAX_LIMIT) -> None:
    if limit < 1:
        raise _invalid("limit must be at least 1", limit=limit)
    if limit > max_limit:
        raise ApiError(ErrorCode.LIMIT_TOO_LARGE, f"limit must be <= {max_limit}",
                       {"limit": limit, "max_limit": max_limit})


def check_choice(name: str, value: str | None, allowed: Iterable[str]) -> None:
    allowed = sorted(allowed)
    if value is not None and value not in allowed:
        raise _invalid(f"{name} must be one of {allowed}", **{name: value, "allowed": allowed})


def build_traffic_filters(*, city: str, year: int | None, metric_type: str | None, flow_scope: str | None,
                          ml_only: bool, coverage_ok: bool, bbox: str | None, geometry_mode: str,
                          limit: int, known_metric_types: Iterable[str]) -> TrafficFilters:
    check_year(year)
    check_limit(limit)
    check_choice("metric_type", metric_type, known_metric_types)
    check_choice("flow_scope", flow_scope, FLOW_SCOPES)
    check_choice("geometry_mode", geometry_mode, GEOMETRY_MODES)
    # geometry_mode=full needs city, year or bbox; city is always required, so the condition
    # always holds. The MAX_LIMIT cap applies to both modes.
    return TrafficFilters(city=city, year=year, metric_type=metric_type, flow_scope=flow_scope,
                          ml_only=ml_only, coverage_ok=coverage_ok, bbox=parse_bbox(bbox),
                          geometry_mode=geometry_mode, limit=limit)


def add_logical_order(frame: pd.DataFrame) -> pd.DataFrame:
    """Sort by the layer 2 logical key and number the rows.

    The multi-column sort is stable, so rows sharing a key (duplicate_key) keep their order
    in the source file. Strings sort by code point ("10" < "9").
    """
    ordered = frame.sort_values(list(LOGICAL_KEY), kind="mergesort").copy()
    ordered[ORDER_COLUMN] = np.arange(len(ordered), dtype=np.int64)
    return ordered


def filter_attributes(frame: pd.DataFrame, filters: TrafficFilters) -> pd.DataFrame:
    mask = np.ones(len(frame), dtype=bool)
    if filters.year is not None:
        mask &= (frame["year"] == filters.year).to_numpy()
    if filters.metric_type is not None:
        mask &= (frame["metric_type"] == filters.metric_type).to_numpy()
    if filters.flow_scope is not None:
        mask &= (frame["flow_scope"] == filters.flow_scope).to_numpy()
    if filters.ml_only:
        mask &= frame["ml_label_ok"].to_numpy(dtype=bool)
    if filters.coverage_ok:
        months = frame["months_covered"]
        mask &= (months.isna() | (months >= COVERAGE_MIN_MONTHS)).to_numpy(dtype=bool)
    return frame[mask]


def filter_bbox(frame: pd.DataFrame, bbox: BBox | None) -> pd.DataFrame:
    """Keep rows whose representative point (lon, lat) is inside the bbox; null points are dropped."""
    if bbox is None:
        return frame
    lon, lat = frame["lon"], frame["lat"]
    mask = lon.between(bbox.min_lon, bbox.max_lon) & lat.between(bbox.min_lat, bbox.max_lat)
    return frame[mask.fillna(False).to_numpy(dtype=bool)]


def apply_traffic_filters(frame: pd.DataFrame, filters: TrafficFilters) -> pd.DataFrame:
    subset = filter_bbox(filter_attributes(frame, filters), filters.bbox)
    if ORDER_COLUMN in subset and not subset[ORDER_COLUMN].is_monotonic_increasing:
        subset = subset.sort_values(ORDER_COLUMN, kind="mergesort")
    return subset


def truncate(frame: pd.DataFrame, limit: int) -> tuple[pd.DataFrame, int, bool]:
    total = len(frame)
    head = frame.iloc[:limit]
    return head, total, total > len(head)
