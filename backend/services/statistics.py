"""/stats/eda (Team 2) and /stats/temporal (Team 3).

Inputs are validated first (400/404), then the capability loaded at startup is required (503).
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from ..config import FLOW_SCOPES, Settings
from ..errors import ApiError, ErrorCode
from ..filters import check_choice
from ..schemas import EdaResponse, TemporalResponse
from . import envelope_fields, require_capability

if TYPE_CHECKING:
    from ..loaders import DataStore


def get_eda(store: DataStore, settings: Settings, city: str, metric_type: str | None,
            flow_scope: str | None) -> EdaResponse:
    """Team 2 rows of one city, in the order of eda_summary.json (metric_type, flow_scope, osm_type).

    A city absent from the Team 2 file (for example modelled or proxy cities, left out by Team 2)
    is 404 not_found with the cities that have statistics; valid filters matching no row of a
    present city give an empty list.
    """
    store.city_frame(city)
    check_choice("metric_type", metric_type, store.metric_types)
    check_choice("flow_scope", flow_scope, FLOW_SCOPES)
    require_capability(store, "eda")
    by_city = store.artifacts["eda_summary"]
    rows = by_city.get(city)
    if rows is None:
        raise ApiError(ErrorCode.NOT_FOUND, f"no EDA statistics for {city} in eda_summary.json (Team 2)",
                       {"city": city, "available": sorted(by_city)})
    data = [row for row in rows
            if (metric_type is None or row.metric_type == metric_type)
            and (flow_scope is None or row.flow_scope == flow_scope)]
    return EdaResponse(**envelope_fields(), data=data)


def get_temporal(store: DataStore, settings: Settings, city: str, location_id: str | None,
                 metric_type: str | None) -> TemporalResponse:
    store.city_frame(city)
    check_choice("metric_type", metric_type, store.metric_types)
    require_capability(store, "temporal")
    raise NotImplementedError("Team 3 mapping is integrated in stage 5")
