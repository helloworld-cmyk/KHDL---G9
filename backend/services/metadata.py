"""City summaries (/cities) and service status (/health)."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

import pandas as pd

from ..config import CAPABILITIES
from ..schemas import Capabilities, CitiesResponse, City, HealthResponse
from . import envelope_fields, now_utc

if TYPE_CHECKING:
    from ..loaders import DataStore

YEAR_RANGE = re.compile(r"^\s*(\d{4})\s*-\s*(\d{4})\s*$")


def parse_year_range(text: str) -> tuple[int, int]:
    """quality_by_city.csv `years` is "YYYY-YYYY" (the same year twice for a single year)."""
    match = YEAR_RANGE.match(str(text))
    if not match:
        raise ValueError(f"unexpected years value {text!r}")
    return int(match.group(1)), int(match.group(2))


def split_list(value) -> list[str]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return []
    return [part.strip() for part in str(value).split(";") if part.strip()]


def city_warning(data_kinds: list[str], metric_types: list[str]) -> str | None:
    """Caveat shown with a city. The rule is fixed and documented in CHANGELOG_CONTRACT.md."""
    notes = []
    if "modelled" in data_kinds:
        notes.append("Số liệu mô hình (modelled), không phải số đếm thực địa.")
    if "proxy" in data_kinds:
        notes.append("Chỉ tiêu proxy (AADT_weekday_proxy, đếm ngày đại diện), không phải AADT đo trực tiếp.")
    if "provider_estimated" in data_kinds:
        share = "Một phần" if len(data_kinds) > 1 else "Toàn bộ"
        notes.append(f"{share} dữ liệu là provider_estimated (ước tính của nhà cung cấp).")
    if any(m.endswith("AAWT_as_AADT") for m in metric_types):
        notes.append("AAWT dùng làm AADT (AAWT_as_AADT), không phải AADT thật.")
    return " ".join(notes) or None


def build_city_summaries(quality: pd.DataFrame, metadata: pd.DataFrame, traffic: pd.DataFrame) -> list[dict]:
    """One summary per city of quality_by_city.csv, with the center of cities_metadata.csv.

    year_min/year_max come from quality_by_city.csv (the `years` column of cities_metadata.csv
    is out of date for 30 cities); `years` lists the years present in traffic_clean.parquet.
    """
    meta = metadata.set_index("city_name")
    years = traffic.groupby("city")["year"].unique()
    summaries = []
    for row in quality.itertuples(index=False):
        year_min, year_max = parse_year_range(row.years)
        data_kinds = split_list(row.data_kinds)
        metric_types = split_list(row.metric_types)
        center = None
        if row.city in meta.index:
            lon, lat = meta.at[row.city, "lon"], meta.at[row.city, "lat"]
            if pd.notna(lon) and pd.notna(lat):
                center = (float(lon), float(lat))
        summaries.append({
            "city": row.city,
            "country": row.country,
            "year_min": year_min,
            "year_max": year_max,
            "years": sorted(int(y) for y in years.get(row.city, [])),
            "n_locations": int(row.locations),
            "metric_types": metric_types,
            "data_kinds": data_kinds,
            "ml_label_ok_rate": float(row.ml_label_ok),
            "center": center,
            "warning": city_warning(data_kinds, metric_types),
        })
    return sorted(summaries, key=lambda s: s["city"])


def list_cities(store: DataStore) -> CitiesResponse:
    return CitiesResponse(**envelope_fields(), data=[City(**c) for c in store.cities])


def build_health(store: DataStore, pipeline: dict | None = None) -> HealthResponse:
    """`pipeline`: the four pipeline fields of services/pipeline.health_fields (null when absent)."""
    capabilities = {name: bool(store.capabilities.get(name, False)) for name in CAPABILITIES}
    return HealthResponse(
        **(pipeline or {}),
        status="degraded" if store.missing_artifacts else "ok",
        data_fingerprint=store.data_fingerprint,
        generated_at=now_utc(),
        rows_loaded=store.rows_loaded,
        cities_loaded=len(store.traffic_by_city),
        model_loaded=store.model_loaded,
        capabilities=Capabilities(**capabilities),
        missing_artifacts=list(store.missing_artifacts),
    )
