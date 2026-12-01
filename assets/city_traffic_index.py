"""Build annual city-level traffic log-index from stable station series (LO-2.2).

Estimates the city-year log traffic index ``gamma_{ct}`` for F10 via two-way
fixed effects on the station-year panel::

    ln(value_{st}) = alpha_s + gamma_{ct} + eps_{st}

following Team 3 exclusion rules (assets/temporal.py) and dropping rows flagged
as ``khong_nen_dung`` by F5 when a station review table is provided.

Usage (from the repository root)::

    python -m assets.city_traffic_index \
      --input harmonized_traffic_data/traffic_clean.parquet \
      --station-review outputs/quality/station_review.parquet \
      --output outputs/drivers/chi_so_thanh_pho_nam.csv
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict, deque
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from assets.temporal import (
    BASE_YEAR,
    EXIT_ERROR,
    EXIT_OK,
    EXIT_SKIP,
    METRIC_PRIORITY,
    audit_and_filter,
    file_fingerprint,
    load_traffic_input,
)

# Minimum distinct stations per year and years per station so year fixed effects
# remain identified without single-station noise (excludes tiny 3-station samples like Lisbon).
MIN_STATIONS_PER_YEAR = 5
MIN_YEARS_PER_SERIES = 2
MIN_YEARS_PER_CITY = 2
OUTPUT_COLUMNS = ("city", "year", "log_index", "n_stations", "data_version")


def _largest_connected_component(df: pd.DataFrame) -> pd.DataFrame:
    """Keep the largest connected bipartite component of (series_id, year).

    Two-way fixed effects (station + year) only identify relative year effects
    within a single connected graph between stations and years.
    """
    adj_series: dict[str, set[int]] = defaultdict(set)
    adj_year: dict[int, set[str]] = defaultdict(set)
    for sid, yr in zip(df["series_id"], df["year"]):
        y_int = int(yr)
        adj_series[sid].add(y_int)
        adj_year[y_int].add(sid)

    visited_series: set[str] = set()
    visited_years: set[int] = set()
    best_series: set[str] = set()
    best_years: set[int] = set()
    best_edges = -1

    for start_sid in sorted(adj_series):
        if start_sid in visited_series:
            continue
        comp_series: set[str] = {start_sid}
        comp_years: set[int] = set()
        queue: deque[tuple[str, object]] = deque([("s", start_sid)])
        visited_series.add(start_sid)

        while queue:
            kind, node = queue.popleft()
            if kind == "s":
                for yr in adj_series[str(node)]:
                    if yr not in visited_years:
                        visited_years.add(yr)
                        comp_years.add(yr)
                        queue.append(("y", yr))
            else:
                for sid in adj_year[int(node)]:
                    if sid not in visited_series:
                        visited_series.add(sid)
                        comp_series.add(sid)
                        queue.append(("s", sid))

        edge_count = sum(len(adj_series[s]) for s in comp_series)
        if edge_count > best_edges:
            best_edges = edge_count
            best_series = comp_series
            best_years = comp_years

    mask = df["series_id"].isin(best_series) & df["year"].isin(best_years)
    return df.loc[mask].copy()


def _estimate_city_year_fe(city_df: pd.DataFrame) -> pd.DataFrame:
    """Estimate year fixed effects via within-station demeaning (alpha_s projected out)."""
    work = city_df.copy()
    while True:
        before = len(work)
        # Require >= 2 years per series and >= 5 stations per year, then keep connected component.
        ser_years = work.groupby("series_id")["year"].transform("nunique")
        work = work.loc[ser_years >= MIN_YEARS_PER_SERIES].copy()
        if work.empty:
            return pd.DataFrame()
        yr_stations = work.groupby("year")["location_id"].transform("nunique")
        work = work.loc[yr_stations >= MIN_STATIONS_PER_YEAR].copy()
        if work.empty:
            return pd.DataFrame()
        work = _largest_connected_component(work)
        if len(work) == before:
            break

    years = sorted(int(y) for y in work["year"].unique())
    if len(years) < MIN_YEARS_PER_CITY:
        return pd.DataFrame()

    # Anchor log_index = 0.0 at 2019 (pre-COVID baseline) when available, else earliest year.
    ref_year = BASE_YEAR if BASE_YEAR in years else years[0]
    other_years = [y for y in years if y != ref_year]

    log_val = np.log(work["value"].to_numpy(dtype=float))
    work["_log_v"] = log_val
    y_demeaned = (work["_log_v"] - work.groupby("series_id")["_log_v"].transform("mean")).to_numpy(
        dtype=float
    )

    # Build year dummies for non-reference years and demean each dummy within station series.
    dummy_cols: list[np.ndarray] = []
    for yr in other_years:
        col = pd.Series((work["year"] == yr).to_numpy(dtype=float), index=work.index)
        demeaned_col = col - col.groupby(work["series_id"]).transform("mean")
        dummy_cols.append(demeaned_col.to_numpy(dtype=float))

    design = np.column_stack(dummy_cols)
    gamma_hat, *_ = np.linalg.lstsq(design, y_demeaned, rcond=None)
    year_to_gamma = {ref_year: 0.0}
    for yr, coef in zip(other_years, gamma_hat):
        year_to_gamma[yr] = float(coef)

    n_stations_by_year = work.groupby("year")["location_id"].nunique().to_dict()
    rows = [
        {
            "city": str(work["city"].iloc[0]),
            "year": int(yr),
            "log_index": round(year_to_gamma[yr], 6),
            "n_stations": int(n_stations_by_year[yr]),
        }
        for yr in years
    ]
    return pd.DataFrame(rows)


def _drop_unreliable_f5(valid: pd.DataFrame, station_review_path: Path) -> pd.DataFrame:
    """Drop station-year rows rated 'khong_nen_dung' by F5."""
    sr_cols = ["city", "location_id", "year", "metric_type", "muc_tin_cay"]
    available = set(pq.read_schema(station_review_path).names)
    missing = [c for c in sr_cols if c not in available]
    if missing:
        raise ValueError(f"station_review is missing columns: {missing}")
    sr = pd.read_parquet(station_review_path, columns=sr_cols)
    bad = (
        sr.loc[sr["muc_tin_cay"] == "khong_nen_dung", ["city", "location_id", "year", "metric_type"]]
        .drop_duplicates()
        .assign(_drop_f5=True)
    )
    if bad.empty:
        return valid
    merged = valid.merge(bad, on=["city", "location_id", "year", "metric_type"], how="left")
    return merged.loc[merged["_drop_f5"].isna()].drop(columns=["_drop_f5"]).copy()


def build_city_traffic_index(
    input_path: Path,
    station_review_path: Path | None = None,
) -> tuple[pd.DataFrame, str]:
    """Compute the city-year log traffic index table from traffic_clean.parquet."""
    data_version = file_fingerprint(input_path)
    traffic = load_traffic_input(input_path)
    if traffic.empty:
        return pd.DataFrame(columns=list(OUTPUT_COLUMNS)), data_version

    primary, _ = audit_and_filter(traffic)
    if primary.empty or "audit_status" not in primary.columns:
        return pd.DataFrame(columns=list(OUTPUT_COLUMNS)), data_version

    valid = primary.loc[primary["audit_status"] == "valid_candidate"].copy()
    valid["direction"] = valid["direction"].fillna("both")
    valid = valid.loc[pd.to_numeric(valid["value"], errors="coerce") > 0].copy()
    if valid.empty:
        return pd.DataFrame(columns=list(OUTPUT_COLUMNS)), data_version

    if station_review_path is not None and station_review_path.is_file():
        valid = _drop_unreliable_f5(valid, station_review_path)

    if valid.empty:
        return pd.DataFrame(columns=list(OUTPUT_COLUMNS)), data_version

    city_primary: dict[str, str] = {}
    for city, grp in valid.groupby("city"):
        avail = sorted(grp["metric_type"].unique(), key=lambda m: METRIC_PRIORITY.get(str(m), 99))
        city_primary[str(city)] = str(avail[0])

    valid = valid.loc[valid["metric_type"] == valid["city"].map(city_primary)].copy()
    valid["series_id"] = valid["location_id"].astype(str) + "|" + valid["direction"].astype(str)

    parts: list[pd.DataFrame] = []
    for _city, grp in valid.groupby("city", sort=True):
        res = _estimate_city_year_fe(grp)
        if not res.empty:
            parts.append(res)

    if not parts:
        return pd.DataFrame(columns=list(OUTPUT_COLUMNS)), data_version

    out = pd.concat(parts, ignore_index=True)
    out["data_version"] = data_version
    out = (
        out.loc[:, list(OUTPUT_COLUMNS)]
        .sort_values(["city", "year"], kind="mergesort")
        .reset_index(drop=True)
    )
    return out, data_version


def run_index(
    input_path: Path,
    output_path: Path,
    station_review_path: Path | None = None,
) -> tuple[int, str]:
    """Run CLI pipeline and write CSV output."""
    out_df, data_version = build_city_traffic_index(input_path, station_review_path)
    if out_df.empty:
        return (
            EXIT_SKIP,
            "skipped: no cities with >= 2 years and >= 5 stations/year after Team 3 + F5 filtering",
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(output_path, index=False, encoding="utf-8")
    return (
        EXIT_OK,
        f"city_traffic_index ok: data_version={data_version}, "
        f"cities={out_df['city'].nunique()}, rows={len(out_df)}",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m assets.city_traffic_index",
        description="Build annual city-level log traffic index for F10.",
    )
    parser.add_argument("--input", required=True, type=Path, help="Path to traffic_clean.parquet.")
    parser.add_argument(
        "--station-review",
        type=Path,
        default=None,
        help="Optional path to F5 station_review.parquet to exclude 'khong_nen_dung' rows.",
    )
    parser.add_argument(
        "--output",
        required=True,
        type=Path,
        help="Destination CSV path (chi_so_thanh_pho_nam.csv).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        code, message = run_index(args.input, args.output, args.station_review)
    except Exception as exc:
        print(f"city_traffic_index error: {exc}", file=sys.stderr)
        return EXIT_ERROR

    if code in (EXIT_OK, EXIT_SKIP):
        print(message)
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
