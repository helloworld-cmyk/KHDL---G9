"""/stats/eda (Team 2) and /stats/temporal (Team 3).

Inputs are validated first (400/404), then the capability loaded at startup is required (503).
"""
from __future__ import annotations

from typing import TYPE_CHECKING

import pandas as pd

from ..config import FLOW_SCOPES, Settings
from ..errors import ApiError, ErrorCode
from ..filters import check_choice
from ..schemas import EdaResponse, TemporalPoint, TemporalResponse, TemporalSeries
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


def _city_trend(test: dict | None) -> str | None:
    """Map a city-level MK test (Holm-adjusted p) to the same vocabulary as Team 3 trend classes."""
    if test is None or test["p_value"] is None or test["theil_sen_slope"] is None:
        return None
    if test["p_value"] >= 0.05:
        return "stable"
    if test["theil_sen_slope"] > 0:
        return "increasing"
    if test["theil_sen_slope"] < 0:
        return "decreasing"
    return "stable"


def _station_trend(label: str | None) -> str | None:
    """Team 3 trend_class_fdr ("Increasing (FDR<0.05)", "Stable / Inconclusive", ...) -> trend."""
    if label is None:
        return None
    if label.startswith("Increasing"):
        return "increasing"
    if label.startswith("Decreasing"):
        return "decreasing"
    return "stable"


def _quality_flags(rows: pd.DataFrame) -> str | None:
    flags = sorted({flag for flag in rows["quality_flags"] if isinstance(flag, str) and flag})
    return ";".join(flags) or None


def _city_test(city: str, metric_type: str, flow_scope: str, tests: dict) -> dict | None:
    """Exact (city, metric_type, flow_scope) test, else the city's single test for that metric.

    Team 3 writes `dominant_flow_scope` in by_city_year and `flow_scope` in tests with slightly
    different definitions (London: whole_road vs both_on_oneway_way), so the unique test for the
    city/metric is used when the scopes differ. Two tests for one city/metric stay ambiguous.
    """
    test = tests.get((city, metric_type, flow_scope))
    if test is not None:
        return test
    candidates = [value for (test_city, test_metric, _), value in tests.items()
                  if (test_city, test_metric) == (city, metric_type)]
    return candidates[0] if len(candidates) == 1 else None


def _city_series(city: str, rows: list[dict], tests: dict) -> list[TemporalSeries]:
    """One series per (metric_type, dominant_flow_scope), points in year order (Team 3 summary)."""
    groups: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        groups.setdefault((row["metric_type"], row["flow_scope"]), []).append(row)
    series = []
    for (metric_type, flow_scope), group in groups.items():
        group = sorted(group, key=lambda row: row["year"])
        test = _city_test(city, metric_type, flow_scope, tests)
        series.append(TemporalSeries(
            city=city, location_id=None, metric_type=metric_type, direction=None,
            points=[TemporalPoint(year=row["year"], value=row["median"],
                                  base_year_index=row["base_year_index"],
                                  n_locations=row["n_locations"]) for row in group],
            trend=_city_trend(test),
            theil_sen_slope=None if test is None else test["theil_sen_slope"],
            mann_kendall_p_value=None if test is None else test["p_value"],
            quality_flags=None))
    return series


def _station_series(city: str, rows: pd.DataFrame, trends: dict, base_year: int) -> list[TemporalSeries]:
    """One series per (metric_type, direction) of one station, points in year order (Team 3 panel)."""
    series = []
    for (metric_type, direction), group in rows.groupby(["metric_type", "direction"], sort=True):
        group = group.sort_values("year")
        base = group.loc[group["year"] == base_year, "value"]
        base_value = float(base.iloc[0]) if len(base) else 0.0
        points = [TemporalPoint(
            year=int(row.year), value=float(row.value),
            base_year_index=round(float(row.value) / base_value * 100, 2) if base_value > 0 else None,
            n_locations=1) for row in group.itertuples(index=False)]
        trend = trends.get((metric_type, str(group["location_id"].iloc[0]), str(direction)))
        series.append(TemporalSeries(
            city=city, location_id=str(group["location_id"].iloc[0]), metric_type=metric_type,
            direction=str(direction), points=points,
            trend=_station_trend(None if trend is None else trend["trend"]),
            theil_sen_slope=None if trend is None else trend["theil_sen_slope"],
            mann_kendall_p_value=None if trend is None else trend["p_value"],
            quality_flags=_quality_flags(group)))
    return series


def get_temporal(store: DataStore, settings: Settings, city: str, location_id: str | None,
                 metric_type: str | None) -> TemporalResponse:
    """Team 3 yearly series: city-level (temporal_summary.json) or one station (temporal_panel).

    Without `location_id`, one series per (metric_type, dominant_flow_scope) comes from the city-year
    aggregates; with it, one series per (metric_type, direction) comes from the station-year panel,
    with Theil-Sen/Mann-Kendall fields taken from station_mann_kendall_theil_sen.parquet. A valid
    metric filter matching no series gives an empty list; an unknown location is 404.
    """
    store.city_frame(city)
    check_choice("metric_type", metric_type, store.metric_types)
    require_capability(store, "temporal")
    panel = store.artifacts["temporal_panel"]
    summary = store.artifacts["temporal_summary"]
    trends = store.artifacts["temporal_station_trends"]
    if location_id is None:
        rows = summary["by_city"].get(city)
        if rows is None:
            raise ApiError(ErrorCode.NOT_FOUND,
                           f"no temporal series for {city} in temporal_summary.json (Team 3)",
                           {"city": city, "available": sorted(summary["by_city"])})
        data = _city_series(city, rows, summary["tests"])
    else:
        frame = panel.get(city)
        if frame is None:
            raise ApiError(ErrorCode.NOT_FOUND, f"no temporal panel for {city} (Team 3)",
                           {"city": city, "available": sorted(panel)})
        rows = frame[frame["location_id"] == location_id]
        if rows.empty:
            raise ApiError(ErrorCode.LOCATION_NOT_FOUND,
                           f"location '{location_id}' has no temporal series in {city} (Team 3)",
                           {"city": city, "location_id": location_id})
        data = _station_series(city, rows, trends.get(city, {}), summary["base_year"])
    if metric_type is not None:
        data = [series for series in data if series.metric_type == metric_type]
    return TemporalResponse(**envelope_fields(), data=data)
