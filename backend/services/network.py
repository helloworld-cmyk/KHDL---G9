"""F1 network-wide AADT (plan 7.8): /layers/network-aadt."""
from __future__ import annotations

from typing import TYPE_CHECKING

from ..config import NETWORK_MAX_LIMIT
from ..errors import ApiError, ErrorCode
from ..filters import check_limit, parse_bbox
from ..schemas import NetworkAadtResponse
from . import envelope_fields, require_capability
from .tables import bbox_mask, features, page

if TYPE_CHECKING:
    from ..loaders import DataStore

EDGE_PROPERTIES = ("edge_id", "osm_type", "trong_pham_vi", "khoang_kem_tin_cay", "do_tin_cay_thap",
                   "predicted_aadt", "q10", "q90", "model_version")


def get_network_aadt(store: DataStore, city: str, bbox: str | None, limit: int) -> NetworkAadtResponse:
    """Edges of one city, highest predicted_aadt first, then edge_id; edges outside the model scope
    (trong_pham_vi=false, null predictions) come last, so a limit keeps the main roads."""
    check_limit(limit, NETWORK_MAX_LIMIT)
    box = parse_bbox(bbox)
    store.city_frame(city)
    require_capability(store, "network_aadt")
    tables = store.artifacts["network_aadt"]  # keyed by the lower-case file name
    table = tables.get(city.casefold())
    if table is None:
        available = sorted(c for c in store.traffic_by_city if c.casefold() in tables)
        raise ApiError(ErrorCode.NOT_FOUND, f"no network AADT layer for {city}",
                       {"city": city, "available": available})
    head, total, truncated = page(table[bbox_mask(table, box)], limit)
    return NetworkAadtResponse(**envelope_fields(), data={"features": features(head, EDGE_PROPERTIES)},
                               total=total, returned=len(head), truncated=truncated)
