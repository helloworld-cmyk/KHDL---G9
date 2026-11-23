"""Shared helpers of the stage 3 services: per-city tables of extension_readers -> GeoJSON features."""
from __future__ import annotations

from typing import Any, Iterable

import numpy as np
import pandas as pd
import shapely
from shapely.geometry import mapping

from ..errors import ApiError, ErrorCode
from ..extension_readers import GEOMETRY
from ..filters import BBox


def city_table(tables: dict[str, Any], city: str, what: str, key: str | None = None) -> Any:
    """The table of `city`; 404 not_found listing the cities the artifact has."""
    table = tables.get(city if key is None else key)
    if table is None:
        raise ApiError(ErrorCode.NOT_FOUND, f"no {what} for {city}", {"city": city, "available": sorted(tables)})
    return table


def bbox_mask(table: pd.DataFrame, bbox: BBox | None) -> np.ndarray:
    """Rows whose geometry overlaps the bbox; rows without geometry are left out."""
    if bbox is None:
        return np.ones(len(table), dtype=bool)
    bounds = shapely.bounds(table[GEOMETRY].to_numpy())
    with np.errstate(invalid="ignore"):
        return ((bounds[:, 0] <= bbox.max_lon) & (bounds[:, 2] >= bbox.min_lon)
                & (bounds[:, 1] <= bbox.max_lat) & (bounds[:, 3] >= bbox.min_lat))


def _plain(value: Any) -> Any:
    """JSON value: numpy scalars to Python, NaN/NA to None (null, never 0)."""
    if isinstance(value, (list, tuple, np.ndarray)):
        return [_plain(v) for v in value]
    if value is None or (isinstance(value, float) and np.isnan(value)) or value is pd.NA:
        return None
    return value.item() if isinstance(value, np.generic) else value


def records(rows: pd.DataFrame, columns: Iterable[str]) -> list[dict]:
    columns = list(columns)
    return [{k: _plain(v) for k, v in row.items()} for row in rows.loc[:, columns].to_dict("records")]


def features(rows: pd.DataFrame, columns: Iterable[str]) -> list[dict]:
    """GeoJSON features: geometry from the reader (EPSG:4326), properties from `columns`."""
    geometries = rows[GEOMETRY].to_numpy()
    return [{"type": "Feature", "geometry": None if geometry is None else mapping(geometry), "properties": props}
            for geometry, props in zip(geometries, records(rows, columns))]


def page(rows: pd.DataFrame, limit: int) -> tuple[pd.DataFrame, int, bool]:
    total = len(rows)
    head = rows.iloc[:limit]
    return head, total, total > len(head)
