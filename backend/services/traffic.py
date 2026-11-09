"""Traffic records (/traffic) from traffic_clean.parquet."""
from __future__ import annotations

import json
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
import shapely

from ..config import UNIT
from ..filters import TrafficFilters, apply_traffic_filters, truncate
from ..schemas import TrafficFullResponse, TrafficPointResponse
from . import envelope_fields

if TYPE_CHECKING:
    from ..loaders import DataStore

POINT_COLUMNS = (
    "city", "year", "location_id", "direction", "metric_type", "value", "data_kind", "flow_scope",
    "osm_type", "osm_lanes", "osm_maxspeed", "osm_oneway_implied", "osm_match_status",
    "osm_download_date", "months_covered", "coverage_known", "quality_flags", "ml_label_ok", "lon", "lat",
)
FULL_EXTRA_COLUMNS = (
    "country", "location_id_kind", "flow_scope_source", "osmid", "osm_name", "osm_oneway",
    "n_valid_days", "n_expected_days", "s85", "savg", "tr_pct", "tr_savg", "tr_s85",
)


def column_values(series: pd.Series) -> list:
    """One column as plain Python values. NaN, NA and +/-Inf become None; 0 stays 0."""
    dtype = str(series.dtype)
    if dtype == "float64":
        array = series.to_numpy()
        values = array.tolist()
        for index in np.flatnonzero(~np.isfinite(array)):
            values[index] = None
        return values
    if dtype in ("Int64", "boolean"):  # pandas boxes masked values as Python int/bool
        return series.astype(object).where(series.notna(), None).tolist()
    if dtype in ("int64", "bool"):
        return series.tolist()
    # object strings: missing values are None after loaders.cast_traffic; NaN is guarded anyway
    return [None if isinstance(v, float) and not np.isfinite(v) else v for v in series.tolist()]


def geometries_to_geojson(geometries) -> list[dict | None]:
    """Shapely geometries (EPSG:4326) to GeoJSON geometry dicts; missing or empty -> None."""
    array = np.asarray(geometries, dtype=object)
    valid = np.array([g is not None and not g.is_empty for g in array], dtype=bool)
    out: list[dict | None] = [None] * len(array)
    for index, text in zip(np.flatnonzero(valid), shapely.to_geojson(array[valid])):
        out[index] = json.loads(text)
    return out


def geometry_to_geojson(geometry) -> dict | None:
    return geometries_to_geojson([geometry])[0]


def frame_to_records(frame: pd.DataFrame, geometry_mode: str = "point") -> list[dict]:
    """Rows to plain-Python dicts, built column by column."""
    columns = list(POINT_COLUMNS) + (list(FULL_EXTRA_COLUMNS) if geometry_mode == "full" else [])
    lists = [column_values(frame[c]) for c in columns]
    records = [dict(zip(columns, row), unit=UNIT) for row in zip(*lists)]
    if geometry_mode == "full":
        for record, geometry in zip(records, geometries_to_geojson(frame.geometry.to_numpy())):
            record["geometry"] = geometry
    return records


def query_traffic(frame: pd.DataFrame, filters: TrafficFilters) -> tuple[list[dict], int, bool]:
    subset = apply_traffic_filters(frame, filters)
    head, total, truncated = truncate(subset, filters.limit)
    return frame_to_records(head, filters.geometry_mode), total, truncated


def get_traffic(store: DataStore, filters: TrafficFilters) -> TrafficPointResponse | TrafficFullResponse:
    records, total, truncated = query_traffic(store.city_frame(filters.city), filters)
    model = TrafficFullResponse if filters.geometry_mode == "full" else TrafficPointResponse
    return model(**envelope_fields(), data=records, total=total, returned=len(records), truncated=truncated)
