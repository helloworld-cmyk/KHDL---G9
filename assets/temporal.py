"""Team 3 temporal analysis module (single-command pipeline step).

Extracts the computation pipeline from Team 3 notebooks (03-06) into a
reproducible CLI module without hardcoded input paths, hardcoded data
fingerprints, or assumptions that the latest available year is 2025.

Usage (from the repository root)::

    python -m assets.temporal --input <traffic_clean.parquet> --output <output_dir>

Exit codes:
    0  -- success
    10 -- skipped with a one-line reason printed to stdout
    1  -- error (details printed to stderr)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any, Sequence

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy.stats import kendalltau, theilslopes, wilcoxon

SEED = 42
BASE_YEAR = 2019
UNIT = "vehicles/day"
EXIT_OK = 0
EXIT_SKIP = 10
EXIT_ERROR = 1

REQUIRED_COLUMNS: tuple[str, ...] = (
    "city",
    "country",
    "year",
    "location_id",
    "location_id_kind",
    "direction",
    "metric_type",
    "value",
    "data_kind",
    "flow_scope",
    "osm_type",
    "osm_lanes",
    "osm_maxspeed",
    "months_covered",
    "coverage_known",
    "quality_flags",
    "ml_label_ok",
    "lon",
    "lat",
)

SERIES_KEY: list[str] = ["city", "metric_type", "location_id", "direction"]

METRIC_PRIORITY: dict[str, int] = {
    "AADT": 1,
    "AAWT_as_AADT": 2,
    "AADT_weekday_proxy": 3,
    "AAWT": 4,
}

CORE_CITIES: frozenset[str] = frozenset(
    {
        "Zurich",
        "Vienna",
        "Hamburg",
        "Oslo",
        "London",
        "Stockholm",
        "Montpellier",
        "Luxembourg",
        "Rennes",
        "Bordeaux",
    }
)

DUAL_METRIC_CITIES: tuple[str, ...] = (
    "Zurich",
    "Vienna",
    "Hamburg",
    "Montpellier",
    "Luxembourg",
)

MK_COLUMNS: tuple[str, ...] = (
    "city",
    "metric_type",
    "location_id",
    "direction",
    "flow_scope",
    "osm_type",
    "n_years",
    "year_window",
    "median_value",
    "theil_sen_slope_veh_yr",
    "theil_sen_slope_pct_yr",
    "theil_sen_ci95_lo_pct_yr",
    "theil_sen_ci95_hi_pct_yr",
    "mk_tau",
    "p_raw",
    "p_adj_bh",
    "trend_class_raw",
    "trend_class_fdr",
)

COMP_COLUMNS: tuple[str, ...] = (
    "city",
    "dominant_flow_scope",
    "unit",
    "n_paired_stations",
    "drop_2020_AADT_pct",
    "drop_2020_AAWT_pct",
    "wilcoxon_stat_2020",
    "effect_size_rank_biserial",
    "wilcoxon_p_raw",
    "index_2025_AADT",
    "index_2025_AAWT",
    "sen_slope_AADT_pct_yr",
    "sen_slope_AAWT_pct_yr",
    "ratio_AAWT_AADT_2019",
    "ratio_AAWT_AADT_2020",
    "ratio_AAWT_AADT_2025",
    "wilcoxon_p_adj_holm",
)

COVID_COLUMNS: tuple[str, ...] = (
    "city",
    "metric_type",
    "dominant_flow_scope",
    "year_window",
    "unit",
    "n_balanced_series",
    "shock_2020_vs_2019_pct",
    "shock_2020_iqr",
    "change_2021_vs_2019_pct",
    "change_2022_vs_2019_pct",
    "latest_year",
    "latest_vs_2019_pct",
    "latest_iqr",
    "recovery_rebound_pts",
    "regime",
)

SUMMARY_COLUMNS: tuple[str, ...] = (
    "data_version",
    "city",
    "metric_type",
    "dominant_flow_scope",
    "panel_scope",
    "year_window",
    "year",
    "unit",
    "n_locations",
    "n_observations",
    "mean",
    "median",
    "iqr",
    "p10",
    "p90",
    "base_2019_index_median",
    "base_2019_index_iqr",
    "change_vs_2019_pct_median",
    "covid_2020_drop_pct_median",
    "recovery_from_2020_pts",
    "yoy_pct_median",
    "yoy_pct_iqr",
)

TEST_COLUMNS: tuple[str, ...] = (
    "name",
    "city",
    "metric_type",
    "flow_scope",
    "year_window",
    "statistic",
    "effect_size",
    "effect_size_name",
    "p_raw",
    "n",
    "median_theil_sen_veh_per_yr",
    "median_theil_sen_pct_per_yr",
    "iqr_theil_sen_pct_per_yr",
    "pct_decreasing_p05",
    "pct_increasing_p05",
    "pct_decreasing_fdr05",
    "pct_increasing_fdr05",
    "p_adj",
)


def file_fingerprint(path: Path, n: int = 12) -> str:
    """Return the first ``n`` hex characters of the file's SHA-256 digest."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()[:n]


def _json_clean(value: Any) -> Any:
    """Convert numpy/pandas scalars and non-finite floats into JSON-safe values."""
    if isinstance(value, dict):
        return {str(k): _json_clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_clean(v) for v in value]
    if value is None or value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, (np.floating, float)):
        as_float = float(value)
        return as_float if math.isfinite(as_float) else None
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    return value


def _df_to_json_records(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Serialize a DataFrame into JSON-clean list of dicts without NaN values."""
    if frame.empty:
        return []
    return [
        {col: _json_clean(val) for col, val in record.items()}
        for record in frame.to_dict(orient="records")
    ]


def bh_fdr(p_values: np.ndarray | pd.Series) -> np.ndarray:
    """Benjamini-Hochberg FDR adjustment."""
    p = np.asarray(p_values, dtype=float)
    n = len(p)
    if n == 0:
        return p
    order = np.argsort(p)
    ranked = p[order] * n / np.arange(1, n + 1)
    ranked = np.minimum.accumulate(ranked[::-1])[::-1]
    ranked = np.clip(ranked, 0.0, 1.0)
    out = np.empty_like(p)
    out[order] = ranked
    return out


def holm_adjust(p_values: np.ndarray) -> np.ndarray:
    """Holm-Bonferroni step-down p-value adjustment."""
    p = np.asarray(p_values, dtype=float)
    m = len(p)
    if m == 0:
        return p
    order = np.argsort(p)
    adjusted = np.empty_like(p)
    adjusted[order] = np.clip(
        np.maximum.accumulate(p[order] * (m - np.arange(m))),
        0.0,
        1.0,
    )
    return adjusted


def _dominant_value(series: pd.Series, fallback: str = "unknown") -> str:
    counts = series.dropna().value_counts()
    if counts.empty:
        return fallback
    return str(counts.index[0])


def load_traffic_input(input_path: Path) -> pd.DataFrame:
    """Validate required columns and read the input parquet."""
    if not input_path.is_file():
        raise FileNotFoundError(f"Input parquet not found: {input_path}")
    schema_names = set(pq.read_schema(input_path).names)
    missing = [col for col in REQUIRED_COLUMNS if col not in schema_names]
    if missing:
        raise ValueError(f"Input parquet is missing required columns: {missing}")
    return pd.read_parquet(input_path, columns=list(REQUIRED_COLUMNS))


def audit_and_filter(traffic: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Assign audit exclusion reasons and produce the city-level temporal audit table."""
    is_component = traffic["metric_type"].fillna("").astype(str).str.match(r"^(TR|2W)_")
    primary = traffic.loc[~is_component].copy()

    if primary.empty:
        empty_audit = pd.DataFrame(
            columns=[
                "city",
                "country",
                "primary_metric",
                "dominant_flow_scope",
                "years_span",
                "n_series",
                "series_ge_5y",
                "series_ge_8y",
                "covid_19_22_full",
                "tier",
                "reason",
            ]
        )
        return primary, empty_audit

    flags = primary["quality_flags"].fillna("").astype(str)
    cov_ok = (primary["months_covered"].isna() | (primary["months_covered"] >= 9)).fillna(False)
    ml_ok = primary["ml_label_ok"].fillna(False).astype(bool)

    reason = pd.Series("valid_candidate", index=primary.index, dtype=object)
    reason[primary["data_kind"] == "modelled"] = "1_exclude_modelled"
    reason[(reason == "valid_candidate") & (primary["data_kind"] == "provider_estimated")] = (
        "2_exclude_provider_estimated_uk"
    )
    reason[(reason == "valid_candidate") & (~ml_ok)] = "3_exclude_duplicate_or_component"
    reason[(reason == "valid_candidate") & (~cov_ok)] = "4_exclude_low_months_covered (<9)"
    reason[(reason == "valid_candidate") & (primary["location_id_kind"] != "source_id")] = (
        "5_exclude_no_source_id"
    )
    reason[(reason == "valid_candidate") & flags.str.contains("not_for_trend", regex=False)] = (
        "6_exclude_flag_not_for_trend"
    )
    reason[
        (reason == "valid_candidate")
        & flags.str.contains("id_not_stable_across_years", regex=False)
    ] = "7_exclude_flag_id_not_stable"
    reason[(reason == "valid_candidate") & flags.str.contains("station_moved", regex=False)] = (
        "8_exclude_flag_station_moved"
    )
    reason[
        (reason == "valid_candidate") & flags.str.contains("partial_year_jan_nov", regex=False)
    ] = "9_exclude_flag_partial_year"
    primary["audit_status"] = reason

    valid = primary.loc[primary["audit_status"] == "valid_candidate"].copy()
    valid["direction"] = valid["direction"].fillna("both")

    if valid.empty:
        series_stats = pd.DataFrame(
            columns=[
                "city",
                "country",
                "metric_type",
                "location_id",
                "direction",
                "n_years",
                "y_min",
                "y_max",
                "flow_scope_mode",
                "n_covid_19_22",
                "n_covid_19_24",
            ]
        )
    else:
        series_stats = (
            valid.groupby(
                ["city", "country", "metric_type", "location_id", "direction"],
                as_index=False,
                dropna=False,
            )
            .agg(
                n_years=("year", "nunique"),
                y_min=("year", "min"),
                y_max=("year", "max"),
                flow_scope_mode=("flow_scope", "first"),
                n_covid_19_22=("year", lambda s: int(s[s.isin([2019, 2020, 2021, 2022])].nunique())),
                n_covid_19_24=(
                    "year",
                    lambda s: int(s[s.isin([2019, 2020, 2021, 2022, 2023, 2024])].nunique()),
                ),
            )
        )

    city_audit_rows: list[dict[str, Any]] = []
    for city in sorted(traffic["city"].dropna().unique()):
        c_all = primary[primary["city"] == city]
        if c_all.empty:
            c_raw = traffic[traffic["city"] == city]
            city_audit_rows.append(
                {
                    "city": city,
                    "country": str(c_raw["country"].iloc[0]),
                    "primary_metric": str(c_raw["metric_type"].iloc[0]),
                    "dominant_flow_scope": _dominant_value(c_raw["flow_scope"]),
                    "years_span": f"{int(c_raw['year'].min())}–{int(c_raw['year'].max())} ({int(c_raw['year'].nunique())}y)",
                    "n_series": 0,
                    "series_ge_5y": 0,
                    "series_ge_8y": 0,
                    "covid_19_22_full": 0,
                    "tier": "Excluded",
                    "reason": "0_exclude_component_only",
                }
            )
            continue

        c_val = series_stats[series_stats["city"] == city]
        country = str(c_all["country"].iloc[0])
        raw_years = f"{int(c_all['year'].min())}–{int(c_all['year'].max())} ({int(c_all['year'].nunique())}y)"
        dom_scope = _dominant_value(c_all["flow_scope"])
        if c_val.empty:
            top_reason = _dominant_value(c_all["audit_status"])
            city_audit_rows.append(
                {
                    "city": city,
                    "country": country,
                    "primary_metric": str(c_all["metric_type"].iloc[0]),
                    "dominant_flow_scope": dom_scope,
                    "years_span": raw_years,
                    "n_series": 0,
                    "series_ge_5y": 0,
                    "series_ge_8y": 0,
                    "covid_19_22_full": 0,
                    "tier": "Excluded",
                    "reason": top_reason,
                }
            )
            continue

        avail_metrics = sorted(
            c_val["metric_type"].unique(),
            key=lambda m: METRIC_PRIORITY.get(str(m), 99),
        )
        pm = str(avail_metrics[0])
        sub = c_val[c_val["metric_type"] == pm]
        n_ser = int(len(sub))
        ge5 = int((sub["n_years"] >= 5).sum())
        ge8 = int((sub["n_years"] >= 8).sum())
        cov19_22 = int((sub["n_covid_19_22"] == 4).sum())
        dom_scope_val = _dominant_value(sub["flow_scope_mode"])

        if ge8 >= 50 and cov19_22 >= 50:
            tier = "Tier 1 (Core Long-Term)"
            note = "Chuỗi dài >=8–11 năm ổn định, đủ mẫu qua COVID-19"
        elif ge5 >= 1:
            tier = "Tier 2 (Supplementary >=5y)"
            note = "Có chuỗi >=5 năm (bổ trợ hoặc AAWT/proxy/UK)"
        elif int(c_all["year"].nunique()) >= 2 and ge5 == 0:
            tier = "Excluded (Short / Unstable ID)"
            max_y = int(sub["n_years"].max())
            note = f"Chuỗi trạm tối đa {max_y} năm (<5 năm)"
        else:
            tier = "Excluded (Single Year)"
            note = "Chỉ có 1 năm dữ liệu hợp lệ"

        pm_valid = valid[(valid["city"] == city) & (valid["metric_type"] == pm)]
        city_audit_rows.append(
            {
                "city": city,
                "country": country,
                "primary_metric": pm,
                "dominant_flow_scope": dom_scope_val,
                "years_span": f"{int(pm_valid['year'].min())}–{int(pm_valid['year'].max())}",
                "n_series": n_ser,
                "series_ge_5y": ge5,
                "series_ge_8y": ge8,
                "covid_19_22_full": cov19_22,
                "tier": tier,
                "reason": note,
            }
        )

    city_audit_df = (
        pd.DataFrame(city_audit_rows)
        .sort_values(["tier", "series_ge_5y"], ascending=[True, False], kind="mergesort")
        .reset_index(drop=True)
    )
    return primary, city_audit_df


def build_temporal_panel(primary: pd.DataFrame, data_version: str) -> pd.DataFrame:
    """Build the station-year temporal panel matching Notebook 04."""
    panel = primary.loc[
        primary["audit_status"] == "valid_candidate",
        list(REQUIRED_COLUMNS),
    ].copy()
    panel["direction"] = panel["direction"].fillna("both")

    if panel.empty:
        return panel

    city_total_years = (
        panel.groupby(["city", "metric_type"])["year"].nunique().rename("city_n_years")
    )
    panel = panel.join(city_total_years, on=["city", "metric_type"])

    grp = panel.groupby(SERIES_KEY)["year"]
    panel["station_n_years"] = grp.transform("nunique")
    panel["station_min_year"] = grp.transform("min")
    panel["station_max_year"] = grp.transform("max")
    panel["year_window"] = (
        panel["station_min_year"].astype(str) + "-" + panel["station_max_year"].astype(str)
    )

    key_cols = [panel[k] for k in SERIES_KEY]
    has_2019 = panel["year"].eq(BASE_YEAR).groupby(key_cols).transform("any")
    n_19_22 = panel["year"].isin([2019, 2020, 2021, 2022]).groupby(key_cols).transform("sum")
    n_19_24 = (
        panel["year"]
        .isin([2019, 2020, 2021, 2022, 2023, 2024])
        .groupby(key_cols)
        .transform("sum")
    )

    panel["has_base_2019"] = has_2019
    panel["is_strict_balanced"] = (panel["station_n_years"] == panel["city_n_years"]) & (
        panel["city_n_years"] >= 5
    )
    panel["is_covid_19_22_balanced"] = (n_19_22 == 4) & (panel["city_n_years"] >= 5)
    panel["is_covid_19_24_balanced"] = (n_19_24 == 6) & (panel["city_n_years"] >= 5)
    panel["is_ge_5y"] = panel["station_n_years"] >= 5
    panel["is_mk_eligible_8y"] = panel["station_n_years"] >= 8

    city_has_ge5 = panel.groupby("city")["is_ge_5y"].transform("any")
    panel["panel_tier"] = np.where(
        panel["city"].isin(CORE_CITIES),
        "Tier_1_Core",
        np.where(city_has_ge5, "Tier_2_Supplementary", "Tier_3_Excluded_Short_Window"),
    )

    panel["selection_status"] = np.where(
        panel["is_ge_5y"] | panel["is_covid_19_22_balanced"],
        "selected",
        "excluded_unbalanced_short",
    )
    panel["selection_reason"] = np.where(
        panel["is_strict_balanced"],
        "selected: strict_balanced_all_years_and_ge_8y",
        np.where(
            panel["is_mk_eligible_8y"] & panel["is_covid_19_22_balanced"],
            "selected: long_term_ge_8y_and_covid_19_22",
            np.where(
                panel["is_mk_eligible_8y"],
                "selected: long_term_ge_8y",
                np.where(
                    panel["is_covid_19_22_balanced"],
                    "selected: covid_balanced_2019_2022",
                    np.where(
                        panel["is_ge_5y"],
                        "selected: series_ge_5y_partial_window",
                        np.where(
                            panel["city_n_years"] < 5,
                            "excluded: city_window_lt_5y",
                            "excluded: station_series_lt_5y",
                        ),
                    ),
                ),
            ),
        ),
    )
    panel["unit"] = UNIT
    panel["data_version"] = data_version
    return panel.reset_index(drop=True)


def compute_station_mann_kendall(panel: pd.DataFrame) -> pd.DataFrame:
    """Compute station-level Mann-Kendall & Theil-Sen trends for series >= 8 years."""
    mk_sub = panel[panel["is_mk_eligible_8y"]].copy()
    if mk_sub.empty:
        return pd.DataFrame(columns=list(MK_COLUMNS))

    mk_records: list[dict[str, Any]] = []
    for (city, mt, loc, direction), grp in mk_sub.groupby(SERIES_KEY):
        grp = grp.sort_values("year")
        yrs = grp["year"].to_numpy(dtype=float)
        vals = grp["value"].to_numpy(dtype=float)
        med_v = float(np.median(vals))
        if not math.isfinite(med_v) or med_v <= 0:
            continue
        tau, p_val = kendalltau(yrs, vals)
        slope, _intercept, lo_slope, hi_slope = theilslopes(vals, yrs, alpha=0.95)
        if np.isnan(tau):
            tau, p_val = 0.0, 1.0
        osm_val = grp["osm_type"].iloc[0]
        mk_records.append(
            {
                "city": city,
                "metric_type": mt,
                "location_id": loc,
                "direction": direction,
                "flow_scope": str(grp["flow_scope"].iloc[0]),
                "osm_type": str(osm_val) if pd.notna(osm_val) else None,
                "n_years": int(len(grp)),
                "year_window": f"{int(yrs.min())}-{int(yrs.max())}",
                "median_value": med_v,
                "theil_sen_slope_veh_yr": float(slope),
                "theil_sen_slope_pct_yr": float(slope / med_v * 100.0),
                "theil_sen_ci95_lo_pct_yr": float(lo_slope / med_v * 100.0),
                "theil_sen_ci95_hi_pct_yr": float(hi_slope / med_v * 100.0),
                "mk_tau": float(tau),
                "p_raw": float(p_val),
            }
        )

    if not mk_records:
        return pd.DataFrame(columns=list(MK_COLUMNS))

    mk_df = pd.DataFrame(mk_records)
    mk_df["p_adj_bh"] = mk_df.groupby(["city", "metric_type"])["p_raw"].transform(bh_fdr)
    mk_df["trend_class_raw"] = np.where(
        (mk_df["p_raw"] < 0.05) & (mk_df["mk_tau"] < 0),
        "Decreasing (p<0.05)",
        np.where(
            (mk_df["p_raw"] < 0.05) & (mk_df["mk_tau"] > 0),
            "Increasing (p<0.05)",
            "No significant trend",
        ),
    )
    mk_df["trend_class_fdr"] = np.where(
        (mk_df["p_adj_bh"] < 0.05) & (mk_df["mk_tau"] < 0),
        "Decreasing (FDR<0.05)",
        np.where(
            (mk_df["p_adj_bh"] < 0.05) & (mk_df["mk_tau"] > 0),
            "Increasing (FDR<0.05)",
            "Stable / Inconclusive",
        ),
    )
    return mk_df.loc[:, list(MK_COLUMNS)]


def compute_aadt_vs_aawt(
    panel: pd.DataFrame,
    mk_stations_df: pd.DataFrame,
) -> pd.DataFrame:
    """Compare paired AADT and AAWT trajectories on covid_19_22_balanced stations.

    Does not assume year 2025 exists: when 2025 is absent for a city, the 2025
    index and ratio fields are recorded as None.
    """
    sub_panel = panel[panel["is_covid_19_22_balanced"]].copy()
    if sub_panel.empty:
        return pd.DataFrame(columns=list(COMP_COLUMNS))

    sub_panel = sub_panel.sort_values(SERIES_KEY + ["year"])
    base_2019 = (
        sub_panel[sub_panel["year"] == BASE_YEAR]
        .set_index(SERIES_KEY)["value"]
        .rename("value_2019")
    )
    sub_panel = sub_panel.join(base_2019, on=SERIES_KEY)
    valid_base = sub_panel["value_2019"].where(sub_panel["value_2019"] > 0)
    sub_panel["index_2019"] = (sub_panel["value"] / valid_base) * 100.0

    sub_panel["prev_year"] = sub_panel.groupby(SERIES_KEY)["year"].shift(1)
    sub_panel["prev_value"] = sub_panel.groupby(SERIES_KEY)["value"].shift(1)
    sub_panel["yoy_pct"] = np.where(
        (sub_panel["year"] - sub_panel["prev_year"] == 1) & (sub_panel["prev_value"] > 0),
        (sub_panel["value"] - sub_panel["prev_value"]) / sub_panel["prev_value"] * 100.0,
        np.nan,
    )

    dual_sub = sub_panel[
        sub_panel["city"].isin(DUAL_METRIC_CITIES)
        & sub_panel["metric_type"].isin(["AADT", "AAWT"])
    ].copy()
    if dual_sub.empty:
        return pd.DataFrame(columns=list(COMP_COLUMNS))

    piv_dual = dual_sub.pivot_table(
        index=["city", "location_id", "direction", "flow_scope", "year"],
        columns="metric_type",
        values=["value", "index_2019", "yoy_pct"],
    )
    if ("value", "AADT") not in piv_dual.columns or ("value", "AAWT") not in piv_dual.columns:
        return pd.DataFrame(columns=list(COMP_COLUMNS))

    piv_dual = piv_dual.dropna(subset=[("value", "AADT"), ("value", "AAWT")])
    if piv_dual.empty:
        return pd.DataFrame(columns=list(COMP_COLUMNS))

    piv_dual.columns = [f"{col[0]}_{col[1]}" for col in piv_dual.columns]
    valid_aadt = piv_dual["value_AADT"].where(piv_dual["value_AADT"] > 0)
    piv_dual["aawt_aadt_ratio"] = piv_dual["value_AAWT"] / valid_aadt

    available_cities = set(piv_dual.index.get_level_values("city").unique())
    comp_rows: list[dict[str, Any]] = []

    for city in DUAL_METRIC_CITIES:
        if city not in available_cities:
            continue
        c_df_all = piv_dual.loc[city]
        avail_years = set(c_df_all.index.get_level_values("year").unique())
        if BASE_YEAR not in avail_years or 2020 not in avail_years:
            continue

        dom_sc = str(c_df_all.index.get_level_values("flow_scope").value_counts().index[0])
        c_2019 = c_df_all.xs(BASE_YEAR, level="year")
        c_2020 = c_df_all.xs(2020, level="year")

        diff_2020 = (c_2020["yoy_pct_AADT"] - c_2020["yoy_pct_AAWT"]).dropna()
        n_w = int(len(diff_2020))
        if n_w == 0:
            continue
        if (diff_2020 == 0).all():
            stat_w, p_wilcox_2020, r_rb = 0.0, 1.0, 0.0
        else:
            stat_w, p_wilcox_2020 = wilcoxon(diff_2020)
            total_ranks = n_w * (n_w + 1) / 2.0
            r_rb = float(1.0 - (2.0 * stat_w) / total_ranks)

        if 2025 in avail_years:
            c_2025 = c_df_all.xs(2025, level="year")
            idx_2025_aadt: float | None = round(float(c_2025["index_2019_AADT"].median()), 2)
            idx_2025_aawt: float | None = round(float(c_2025["index_2019_AAWT"].median()), 2)
            ratio_2025: float | None = round(float(c_2025["aawt_aadt_ratio"].median()), 4)
        else:
            idx_2025_aadt = None
            idx_2025_aawt = None
            ratio_2025 = None

        mk_aadt_s = mk_stations_df.loc[
            (mk_stations_df["city"] == city) & (mk_stations_df["metric_type"] == "AADT"),
            "theil_sen_slope_pct_yr",
        ].dropna()
        mk_aawt_s = mk_stations_df.loc[
            (mk_stations_df["city"] == city) & (mk_stations_df["metric_type"] == "AAWT"),
            "theil_sen_slope_pct_yr",
        ].dropna()

        comp_rows.append(
            {
                "city": city,
                "dominant_flow_scope": dom_sc,
                "unit": UNIT,
                "n_paired_stations": n_w,
                "drop_2020_AADT_pct": round(float(c_2020["yoy_pct_AADT"].median()), 2),
                "drop_2020_AAWT_pct": round(float(c_2020["yoy_pct_AAWT"].median()), 2),
                "wilcoxon_stat_2020": round(float(stat_w), 1),
                "effect_size_rank_biserial": round(r_rb, 3),
                "wilcoxon_p_raw": float(p_wilcox_2020),
                "index_2025_AADT": idx_2025_aadt,
                "index_2025_AAWT": idx_2025_aawt,
                "sen_slope_AADT_pct_yr": (
                    round(float(mk_aadt_s.median()), 2) if len(mk_aadt_s) else None
                ),
                "sen_slope_AAWT_pct_yr": (
                    round(float(mk_aawt_s.median()), 2) if len(mk_aawt_s) else None
                ),
                "ratio_AAWT_AADT_2019": round(float(c_2019["aawt_aadt_ratio"].median()), 4),
                "ratio_AAWT_AADT_2020": round(float(c_2020["aawt_aadt_ratio"].median()), 4),
                "ratio_AAWT_AADT_2025": ratio_2025,
            }
        )

    if not comp_rows:
        return pd.DataFrame(columns=list(COMP_COLUMNS))

    comp_df = pd.DataFrame(comp_rows)
    p_holm = holm_adjust(comp_df["wilcoxon_p_raw"].to_numpy(dtype=float))
    comp_df["wilcoxon_p_adj_holm"] = [float(f"{v:.3e}") for v in p_holm]
    comp_df["wilcoxon_p_raw"] = [float(f"{v:.3e}") for v in comp_df["wilcoxon_p_raw"]]
    return comp_df.loc[:, list(COMP_COLUMNS)]


def compute_city_summaries(
    panel: pd.DataFrame,
    mk_stations_df: pd.DataFrame,
    data_version: str,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Compute by_city_year, covid_and_recovery_summary, and city-level tests."""
    ge5_panel = panel[panel["is_covid_19_22_balanced"]].copy()
    if ge5_panel.empty:
        return (
            pd.DataFrame(columns=list(SUMMARY_COLUMNS)),
            pd.DataFrame(columns=list(COVID_COLUMNS)),
            pd.DataFrame(columns=list(TEST_COLUMNS)),
        )

    ge5_panel = ge5_panel.sort_values(SERIES_KEY + ["year"])
    ge5_panel["prev_year"] = ge5_panel.groupby(SERIES_KEY)["year"].shift(1)
    ge5_panel["prev_val"] = ge5_panel.groupby(SERIES_KEY)["value"].shift(1)
    ge5_panel["yoy_pct"] = np.where(
        (ge5_panel["year"] - ge5_panel["prev_year"] == 1) & (ge5_panel["prev_val"] > 0),
        (ge5_panel["value"] - ge5_panel["prev_val"]) / ge5_panel["prev_val"] * 100.0,
        np.nan,
    )

    # 1. COVID-19 shock and post-COVID recovery summary (primary metric per city)
    city_primary: dict[str, str] = {}
    for city, grp in ge5_panel.groupby("city"):
        avail = sorted(
            grp["metric_type"].unique(),
            key=lambda m: METRIC_PRIORITY.get(str(m), 99),
        )
        city_primary[str(city)] = str(avail[0])

    primary_mask = ge5_panel["metric_type"] == ge5_panel["city"].map(city_primary)
    main_sub = ge5_panel.loc[primary_mask].copy()
    station_counts = main_sub.groupby("city")["location_id"].nunique()
    valid_shock_cities = station_counts[station_counts >= 15].index.tolist()
    main_sub = main_sub[main_sub["city"].isin(valid_shock_cities)].copy()

    covid_impact_rows: list[dict[str, Any]] = []
    if not main_sub.empty:
        dom_scopes = (
            main_sub.groupby("city")["flow_scope"].agg(_dominant_value).to_dict()
        )
        base19 = (
            main_sub[main_sub["year"] == BASE_YEAR]
            .set_index(SERIES_KEY)["value"]
            .rename("v2019")
        )
        main_sub = main_sub.join(base19, on=SERIES_KEY)
        valid_v19 = main_sub["v2019"].where(main_sub["v2019"] > 0)
        main_sub["rel_vs_2019_pct"] = (main_sub["value"] - valid_v19) / valid_v19 * 100.0

        for city in valid_shock_cities:
            c_df = main_sub[main_sub["city"] == city]
            mt = city_primary[city]
            sc = dom_scopes[city]
            n_st = int(c_df["location_id"].nunique())
            yw = f"{int(c_df['year'].min())}-{int(c_df['year'].max())}"

            def get_med_iqr(yr: int) -> tuple[float, float]:
                s = c_df.loc[c_df["year"] == yr, "rel_vs_2019_pct"].dropna()
                if len(s) < 5:
                    return np.nan, np.nan
                q25, med, q75 = np.percentile(s, [25, 50, 75])
                return round(float(med), 2), round(float(q75 - q25), 2)

            d20, iqr20 = get_med_iqr(2020)
            d21, _ = get_med_iqr(2021)
            d22, _ = get_med_iqr(2022)
            latest_yr = int(c_df["year"].max())
            d_lat, iqr_lat = get_med_iqr(latest_yr)

            if np.isnan(d20) or abs(d20) < 0.5:
                regime = "Step-wise Provider Data (Brno)"
            elif np.isnan(d_lat):
                regime = "Insufficient Latest Year Data"
            elif d_lat >= -1.5:
                regime = "Full Recovery / Growth (>= 98.5% of 2019)"
            elif d_lat >= -6.0:
                regime = "Moderate Post-COVID Reduction (-1.5% to -6%)"
            else:
                regime = "Structural Reduction (< -6% vs 2019)"

            covid_impact_rows.append(
                {
                    "city": city,
                    "metric_type": mt,
                    "dominant_flow_scope": sc,
                    "year_window": yw,
                    "unit": UNIT,
                    "n_balanced_series": n_st,
                    "shock_2020_vs_2019_pct": d20,
                    "shock_2020_iqr": iqr20,
                    "change_2021_vs_2019_pct": d21,
                    "change_2022_vs_2019_pct": d22,
                    "latest_year": latest_yr,
                    "latest_vs_2019_pct": d_lat,
                    "latest_iqr": iqr_lat,
                    "recovery_rebound_pts": (
                        round(float(d_lat - d20), 2)
                        if not np.isnan(d_lat) and not np.isnan(d20)
                        else None
                    ),
                    "regime": regime,
                }
            )

    if covid_impact_rows:
        covid_impact_df = (
            pd.DataFrame(covid_impact_rows)
            .sort_values("shock_2020_vs_2019_pct", kind="mergesort")
            .reset_index(drop=True)
            .loc[:, list(COVID_COLUMNS)]
        )
    else:
        covid_impact_df = pd.DataFrame(columns=list(COVID_COLUMNS))

    # 2. City-year aggregate table (by_city_year)
    summary_rows: list[dict[str, Any]] = []
    for (city, mt), grp in ge5_panel.groupby(["city", "metric_type"]):
        n_series_city = int(grp["location_id"].nunique())
        if n_series_city < 10:
            continue
        dom_sc = _dominant_value(grp["flow_scope"])
        yw = f"{int(grp['year'].min())}-{int(grp['year'].max())}"
        grp = grp.copy()
        base_map = grp[grp["year"] == BASE_YEAR].set_index(["location_id", "direction"])["value"]
        grp["val_2019"] = grp.set_index(["location_id", "direction"]).index.map(base_map)
        valid_base = grp["val_2019"].where(grp["val_2019"] > 0)
        grp["idx_2019"] = (grp["value"] / valid_base) * 100.0
        grp["rel_2019_pct"] = grp["idx_2019"] - 100.0

        s20 = grp.loc[grp["year"] == 2020, "rel_2019_pct"].dropna()
        covid_2020_drop = round(float(np.median(s20)), 2) if len(s20) else None

        for yr, yg in grp.groupby("year"):
            vals = yg["value"].dropna()
            if vals.empty:
                continue
            idx_v = yg["idx_2019"].dropna()
            rel_v = yg["rel_2019_pct"].dropna()
            yoy_v = yg["yoy_pct"].dropna()

            p10, p25, med, p75, p90 = np.percentile(vals, [10, 25, 50, 75, 90])
            idx_med = float(np.median(idx_v)) if len(idx_v) else None
            idx_iqr = (
                float(np.percentile(idx_v, 75) - np.percentile(idx_v, 25))
                if len(idx_v)
                else None
            )
            rel_med = float(np.median(rel_v)) if len(rel_v) else None
            yoy_med = float(np.median(yoy_v)) if len(yoy_v) else None
            yoy_iqr = (
                float(np.percentile(yoy_v, 75) - np.percentile(yoy_v, 25))
                if len(yoy_v)
                else None
            )

            summary_rows.append(
                {
                    "data_version": data_version,
                    "city": city,
                    "metric_type": mt,
                    "dominant_flow_scope": dom_sc,
                    "panel_scope": "covid_19_22_balanced",
                    "year_window": yw,
                    "year": int(yr),
                    "unit": UNIT,
                    "n_locations": int(yg["location_id"].nunique()),
                    "n_observations": int(len(vals)),
                    "mean": round(float(vals.mean()), 2),
                    "median": round(float(med), 2),
                    "iqr": round(float(p75 - p25), 2),
                    "p10": round(float(p10), 2),
                    "p90": round(float(p90), 2),
                    "base_2019_index_median": round(idx_med, 2) if idx_med is not None else None,
                    "base_2019_index_iqr": round(idx_iqr, 2) if idx_iqr is not None else None,
                    "change_vs_2019_pct_median": round(rel_med, 2) if rel_med is not None else None,
                    "covid_2020_drop_pct_median": covid_2020_drop,
                    "recovery_from_2020_pts": (
                        round(float(rel_med - covid_2020_drop), 2)
                        if (rel_med is not None and covid_2020_drop is not None and int(yr) >= 2021)
                        else None
                    ),
                    "yoy_pct_median": round(yoy_med, 2) if yoy_med is not None else None,
                    "yoy_pct_iqr": round(yoy_iqr, 2) if yoy_iqr is not None else None,
                }
            )

    if summary_rows:
        summary_df = (
            pd.DataFrame(summary_rows)
            .sort_values(["city", "metric_type", "year"], kind="mergesort")
            .reset_index(drop=True)
            .loc[:, list(SUMMARY_COLUMNS)]
        )
    else:
        summary_df = pd.DataFrame(columns=list(SUMMARY_COLUMNS))

    # 3. City-level Mann-Kendall & Theil-Sen Wilcoxon tests with BH-FDR adjustment
    raw_test_rows: list[dict[str, Any]] = []
    if not mk_stations_df.empty:
        for (city, mt), grp in mk_stations_df.groupby(["city", "metric_type"]):
            if len(grp) < 10:
                continue
            dom_sc = _dominant_value(grp["flow_scope"])
            slopes = grp["theil_sen_slope_pct_yr"].dropna()
            nonzero = slopes[slopes.abs() > 1e-9]
            if len(nonzero) >= 5:
                w_stat, p_val_city = wilcoxon(nonzero)
            else:
                w_stat, p_val_city = 0.0, 1.0
            raw_test_rows.append(
                {
                    "name": "mann_kendall_theil_sen_station_panel",
                    "city": city,
                    "metric_type": mt,
                    "flow_scope": dom_sc,
                    "year_window": str(grp["year_window"].iloc[0]),
                    "statistic": round(float(w_stat), 2),
                    "effect_size": round(float(grp["mk_tau"].median()), 4),
                    "effect_size_name": "median_kendall_tau",
                    "p_raw": float(p_val_city),
                    "n": int(len(grp)),
                    "median_theil_sen_veh_per_yr": round(
                        float(grp["theil_sen_slope_veh_yr"].median()), 2
                    ),
                    "median_theil_sen_pct_per_yr": round(
                        float(grp["theil_sen_slope_pct_yr"].median()), 3
                    ),
                    "iqr_theil_sen_pct_per_yr": round(
                        float(
                            np.percentile(grp["theil_sen_slope_pct_yr"], 75)
                            - np.percentile(grp["theil_sen_slope_pct_yr"], 25)
                        ),
                        3,
                    ),
                    "pct_decreasing_p05": round(
                        float((grp["trend_class_raw"] == "Decreasing (p<0.05)").mean() * 100), 2
                    ),
                    "pct_increasing_p05": round(
                        float((grp["trend_class_raw"] == "Increasing (p<0.05)").mean() * 100), 2
                    ),
                    "pct_decreasing_fdr05": round(
                        float((grp["trend_class_fdr"] == "Decreasing (FDR<0.05)").mean() * 100), 2
                    ),
                    "pct_increasing_fdr05": round(
                        float((grp["trend_class_fdr"] == "Increasing (FDR<0.05)").mean() * 100), 2
                    ),
                }
            )

    if raw_test_rows:
        tests_df = pd.DataFrame(raw_test_rows)
        p_adj_arr = bh_fdr(tests_df["p_raw"].to_numpy(dtype=float))
        tests_df["p_adj"] = [float(f"{v:.4e}") for v in p_adj_arr]
        tests_df["p_raw"] = [float(f"{v:.4e}") for v in tests_df["p_raw"]]
        tests_df = tests_df.loc[:, list(TEST_COLUMNS)]
    else:
        tests_df = pd.DataFrame(columns=list(TEST_COLUMNS))

    return summary_df, covid_impact_df, tests_df


def run_temporal(input_path: Path, output_dir: Path) -> tuple[int, str]:
    """Execute the temporal pipeline and write outputs to ``output_dir``.

    Returns ``(exit_code, message)``.
    """
    np.random.seed(SEED)
    traffic = load_traffic_input(input_path)
    data_version = file_fingerprint(input_path)

    if traffic.empty:
        return EXIT_SKIP, "skipped: input parquet has no rows"

    primary, city_audit_df = audit_and_filter(traffic)
    if primary.empty:
        return EXIT_SKIP, "skipped: no total-volume rows after excluding TR_/2W_ components"

    panel = build_temporal_panel(primary, data_version=data_version)
    if panel.empty:
        return EXIT_SKIP, "skipped: no valid temporal candidate rows after quality filtering"

    mk_stations_df = compute_station_mann_kendall(panel)
    comp_df = compute_aadt_vs_aawt(panel, mk_stations_df)
    summary_df, covid_impact_df, tests_df = compute_city_summaries(
        panel, mk_stations_df, data_version=data_version
    )

    if summary_df.empty:
        return (
            EXIT_SKIP,
            "skipped: no cities meet minimum temporal summary criteria "
            "(>= 5 years and >= 10 covid_19_22_balanced locations)",
        )

    output_dir.mkdir(parents=True, exist_ok=True)

    city_audit_df.to_csv(
        output_dir / "city_temporal_audit_35_cities.csv", index=False, encoding="utf-8"
    )
    panel.to_parquet(output_dir / "temporal_panel.parquet", index=False)
    mk_stations_df.to_parquet(
        output_dir / "station_mann_kendall_theil_sen.parquet", index=False
    )
    comp_df.to_parquet(output_dir / "aadt_vs_aawt_comparison.parquet", index=False)
    summary_df.to_csv(output_dir / "temporal_summary.csv", index=False, encoding="utf-8")

    json_payload = {
        "data_version": data_version,
        "base_year": BASE_YEAR,
        "unit": UNIT,
        "by_city_year": _df_to_json_records(summary_df),
        "covid_and_recovery_summary": _df_to_json_records(covid_impact_df),
        "aadt_vs_aawt_comparison": _df_to_json_records(comp_df),
        "tests": _df_to_json_records(tests_df),
    }
    json_text = json.dumps(json_payload, indent=2, ensure_ascii=False, allow_nan=False)
    (output_dir / "temporal_summary.json").write_text(json_text, encoding="utf-8")

    return (
        EXIT_OK,
        f"temporal ok: data_version={data_version}, panel_rows={len(panel)}, "
        f"by_city_year={len(summary_df)}, mk_stations={len(mk_stations_df)}, "
        f"tests={len(tests_df)}",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m assets.temporal",
        description="Build Team 3 temporal panel and yearly summary artifacts.",
    )
    parser.add_argument(
        "--input",
        required=True,
        type=Path,
        help="Path to traffic_clean.parquet.",
    )
    parser.add_argument(
        "--output",
        required=True,
        type=Path,
        help="Directory where temporal artifacts will be written.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        code, message = run_temporal(args.input, args.output)
    except Exception as exc:
        print(f"temporal error: {exc}", file=sys.stderr)
        return EXIT_ERROR

    if code == EXIT_SKIP:
        print(message)
    elif code == EXIT_OK:
        print(message)
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
