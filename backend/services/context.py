"""City context (plan 3B.9, 7.6): /context/cities."""
from __future__ import annotations

from typing import TYPE_CHECKING

from ..extension_readers import CONTEXT_YEAR_FIELDS
from ..schemas import CityContextResponse
from . import envelope_fields, require_capability
from .tables import city_table, records

if TYPE_CHECKING:
    from ..loaders import DataStore


def traffic_index(summary: dict, city: str) -> list[dict]:
    """Series of temporal_summary.json `by_city_year` for the city, one per (metric_type, flow_scope)."""
    series: dict[tuple[str, str], list[dict]] = {}
    for row in summary["by_city"].get(city, []):
        series.setdefault((row["metric_type"], row["flow_scope"]), []).append(
            {"year": row["year"], "base_year_index": row["base_year_index"], "median": row["median"],
             "n_locations": row["n_locations"]})
    return [{"metric_type": metric, "flow_scope": scope, "points": sorted(points, key=lambda p: p["year"])}
            for (metric, scope), points in sorted(series.items())]


def get_city_context(store: DataStore, city: str | None) -> CityContextResponse:
    """Yearly context of one city (or of every city), next to its traffic index. The index comes
    from the temporal artifacts of the same release; null when that capability is off."""
    if city is not None:
        store.city_frame(city)
    require_capability(store, "context")
    contexts = store.artifacts["city_year_context"]
    cities = [city] if city is not None else sorted(contexts)
    summary = store.artifacts.get("temporal_summary") if store.capabilities.get("temporal") else None
    data = []
    for name in cities:
        entry = city_table(contexts, name, "city context")
        data.append({**{k: v for k, v in entry.items() if k != "years"},
                     "years": records(entry["years"], CONTEXT_YEAR_FIELDS),
                     "traffic_index": None if summary is None else traffic_index(summary, name)})
    return CityContextResponse(**envelope_fields(), data=data)
