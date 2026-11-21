"""F8 potential bottlenecks (plan 7.3): /bottleneck/stations, /bottleneck/cuts, /bottleneck/nodes."""
from __future__ import annotations

from typing import TYPE_CHECKING

import pandas as pd

from ..filters import check_limit, check_year
from ..schemas import BottleneckCutsResponse, BottleneckNodesResponse, BottleneckStationsResponse
from . import envelope_fields, require_capability
from .tables import city_table, features, page

if TYPE_CHECKING:
    from ..loaders import DataStore

STATION_PROPERTIES = ("city", "location_id", "year", "metric_type", "direction", "flow_scope", "osm_type", "edge_id",
                      "lanes_used", "lanes_imputed", "capacity_vph", "k", "peak_vph", "vc_doan", "co_den",
                      "vc_co_den", "vc_rank_city", "lon", "lat")
CUT_PROPERTIES = ("city", "cut_id", "zone_pair", "bien_the", "edge_id", "node_id", "osm_type", "bridge", "tunnel",
                  "capacity_vph", "has_counter", "observed_peak_vph")
NODE_PROPERTIES = ("city", "node_id", "node_type", "n_pha", "y_critical", "y_critical_q10", "max_vc_doan_vao",
                   "nguon_luu_luong", "nut_co_chai_an", "lon", "lat")


def ranking_value(rows: pd.DataFrame) -> pd.Series:
    """Plan 7.3 ranking: vc_co_den on signalised segments, else vc_doan."""
    signalised = rows["co_den"].map(lambda v: v is True) & rows["vc_co_den"].notna()
    return rows["vc_co_den"].where(signalised, rows["vc_doan"])


def with_k(rows: pd.DataFrame, k: float) -> pd.DataFrame:
    """Recompute V/C with one K for every station. V/C = K x AADT / capacity is proportional to K,
    so each value is scaled by k / (K of the row); a row without K stays null. Ranks are redone
    within each city and year, 1 = highest V/C."""
    out = rows.copy()
    factor = (k / out["k"]).where(out["k"] > 0)
    for column in ("peak_vph", "vc_doan", "vc_co_den"):
        out[column] = out[column] * factor
    out["k"] = out["k"].where(factor.isna(), k)
    out["vc_rank_city"] = ranking_value(out).groupby(out["year"]).rank(ascending=False, method="min").astype("Int64")
    return out


def get_bottleneck_stations(store: DataStore, city: str, year: int | None, k: float | None,
                            limit: int) -> BottleneckStationsResponse:
    check_year(year)
    check_limit(limit)
    store.city_frame(city)
    require_capability(store, "bottleneck")
    table = city_table(store.artifacts["bottleneck_stations"], city, "V/C at stations")
    rows = table if year is None else table[(table["year"] == year).to_numpy(dtype=bool)]
    if k is not None:
        rows = with_k(rows, k)
    rows = rows.sort_values(["year", "vc_rank_city", "location_id", "metric_type", "direction"], kind="mergesort",
                            na_position="last")
    head, total, truncated = page(rows, limit)
    return BottleneckStationsResponse(**envelope_fields(), data={"features": features(head, STATION_PROPERTIES)},
                                      total=total, returned=len(head), truncated=truncated, k=k)


def get_bottleneck_cuts(store: DataStore, city: str, bien_the: str | None, limit: int) -> BottleneckCutsResponse:
    check_limit(limit)
    store.city_frame(city)
    require_capability(store, "bottleneck")
    table = city_table(store.artifacts["bottleneck_cuts"], city, "minimum cut")
    rows = table if bien_the is None else table[(table["bien_the"] == bien_the).to_numpy(dtype=bool)]
    head, total, truncated = page(rows, limit)
    return BottleneckCutsResponse(**envelope_fields(), data={"features": features(head, CUT_PROPERTIES)},
                                  total=total, returned=len(head), truncated=truncated)


def get_bottleneck_nodes(store: DataStore, city: str, limit: int) -> BottleneckNodesResponse:
    """Signalised nodes, highest Y first."""
    check_limit(limit)
    store.city_frame(city)
    require_capability(store, "bottleneck_nodes")
    table = city_table(store.artifacts["bottleneck_nodes"], city, "node analysis")
    head, total, truncated = page(table, limit)
    return BottleneckNodesResponse(**envelope_fields(), data={"features": features(head, NODE_PROPERTIES)},
                                   total=total, returned=len(head), truncated=truncated)
