"""F5 station quality review (plan 7.1): /quality/stations and /quality/cities."""
from __future__ import annotations

from typing import TYPE_CHECKING

from ..filters import check_limit, check_year
from ..schemas import CityReview, QualityCitiesResponse, QualityStationsResponse
from . import envelope_fields, require_capability
from .tables import city_table, features, page

if TYPE_CHECKING:
    from ..loaders import DataStore

STATION_PROPERTIES = ("city", "location_id", "year", "metric_type", "osm_type", "signals", "signals_checked",
                      "months_covered", "coverage_ratio", "yoy_log_change", "city_median_log_change",
                      "yoy_robust_z", "muc_tin_cay", "can_kiem_tra", "ly_do", "lon", "lat")


def get_quality_stations(store: DataStore, city: str, year: int | None, muc_tin_cay: str | None,
                         can_kiem_tra: bool | None, limit: int) -> QualityStationsResponse:
    """Station-years of one city as GeoJSON points, sorted by year then location_id."""
    check_year(year)
    check_limit(limit)
    store.city_frame(city)
    require_capability(store, "quality")
    table = city_table(store.artifacts["station_review"], city, "station review")
    mask = table["year"].notna()
    if year is not None:
        mask &= table["year"] == year
    if muc_tin_cay is not None:
        mask &= table["muc_tin_cay"] == muc_tin_cay
    if can_kiem_tra is not None:
        mask &= table["can_kiem_tra"] == can_kiem_tra
    head, total, truncated = page(table[mask.to_numpy(dtype=bool)], limit)
    return QualityStationsResponse(**envelope_fields(), data={"features": features(head, STATION_PROPERTIES)},
                                   total=total, returned=len(head), truncated=truncated)


def get_quality_cities(store: DataStore, year: int | None) -> QualityCitiesResponse:
    """city_review.csv rows of every city, optionally one year; sorted by city then year."""
    check_year(year)
    require_capability(store, "quality")
    rows = [row for city in sorted(store.artifacts["city_review"]) for row in store.artifacts["city_review"][city]
            if year is None or row["year"] == year]
    return QualityCitiesResponse(**envelope_fields(), data=[CityReview(**row) for row in rows])
