"""LO-3.1, LO-3.2, LO-3.3 (F11): Traffic volume (AADT) vs roadside NO2.

Matches roadside ('traffic') air-quality stations from ``outputs/air_quality/``
to the nearest stable traffic counter series within 200 m in EPSG:3035, applies
Team 3 series rules and F5 'khong_nen_dung' filtering, and estimates the
two-way fixed-effects log-log elasticity defined in ``outputs/air_quality/PREREG_F11.md``.

Usage (from the repository root)::

    python -m assets.air_quality_f11 \
      --input harmonized_traffic_data/traffic_clean.parquet \
      --air-stations outputs/air_quality/air_quality_stations.parquet \
      --station-review outputs/quality/station_review.parquet \
      --output outputs/air_quality
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

from assets.city_traffic_index import _drop_unreliable_f5
from assets.temporal import (
    EXIT_ERROR,
    EXIT_OK,
    EXIT_SKIP,
    METRIC_PRIORITY,
    audit_and_filter,
    file_fingerprint,
    load_traffic_input,
)

SEED = 42
MAX_DISTANCE_M = 200.0
MIN_PAIRS_FOR_INFERENCE = 30
COVID_YEARS: tuple[int, ...] = (2020, 2021)
VALID_STATION_TYPES: tuple[str, ...] = ("traffic", "urban_background")

CAP_TRAM_COLUMNS: tuple[str, ...] = (
    "pair_id",
    "city",
    "station_id",
    "station_type",
    "aq_lon",
    "aq_lat",
    "location_id",
    "direction",
    "metric_type",
    "flow_scope",
    "traffic_lon",
    "traffic_lat",
    "distance_m",
    "n_years_overlap",
    "n_years_excl_covid",
    "year_min",
    "year_max",
    "eligible_main_fe",
    "mean_no2_ugm3",
    "mean_aadt",
    "source",
    "data_version",
)

KET_QUA_COLUMNS: tuple[str, ...] = (
    "mo_hinh",
    "vai_tro",
    "bien_phu_thuoc",
    "loai_tram_khi",
    "bo_2020_2021",
    "hieu_ung_co_dinh",
    "so_thanh_pho",
    "so_cap",
    "so_cap_hieu_luc",
    "so_quan_sat",
    "beta",
    "se_cluster",
    "ci95_low",
    "ci95_high",
    "p_value",
    "r2_within",
    "xu_huong_nam_pct",
    "ket_luan",
    "ghi_chu",
    "data_version",
)

HIEU_UNG_NAM_COLUMNS: tuple[str, ...] = (
    "year",
    "nam_goc",
    "lambda_hat",
    "se_cluster",
    "ci95_low",
    "ci95_high",
    "pct_change_vs_base",
    "n_pairs",
    "n_obs",
    "data_version",
)

DANH_GIA_COLUMNS: tuple[str, ...] = (
    "chuc_nang",
    "thanh_pho",
    "phuong_phap",
    "thuoc_do",
    "gia_tri",
    "ci95_low",
    "ci95_high",
    "p_value",
    "so_cap",
    "so_quan_sat",
    "ket_luan",
    "ghi_chu",
    "data_version",
)


def project_to_epsg3035(lon: np.ndarray | Sequence[float], lat: np.ndarray | Sequence[float]) -> tuple[np.ndarray, np.ndarray]:
    """Project WGS84 (lon, lat) coordinates in degrees into ETRS89-LAEA (EPSG:3035) meters."""
    lon_arr = np.asarray(lon, dtype=float)
    lat_arr = np.asarray(lat, dtype=float)
    if lon_arr.size == 0:
        return np.empty(0, dtype=float), np.empty(0, dtype=float)

    try:
        from pyproj import Transformer

        transformer = Transformer.from_crs(4326, 3035, always_xy=True)
        e, n = transformer.transform(lon_arr, lat_arr)
        return np.asarray(e, dtype=float), np.asarray(n, dtype=float)
    except ImportError:
        pass

    # Closed-form GRS80 Lambert Azimuthal Equal Area (EPSG:3035, Snyder ch. 24)
    a = 6378137.0
    f = 1.0 / 298.257222101
    e2 = 2.0 * f - f * f
    ecc = float(np.sqrt(e2))
    phi0 = np.deg2rad(52.0)
    lam0 = np.deg2rad(10.0)
    e0 = 4321000.0
    n0 = 3210000.0

    def _authalic_q(phi: np.ndarray | float) -> np.ndarray | float:
        sin_p = np.sin(phi)
        return (1.0 - e2) * (
            sin_p / (1.0 - e2 * sin_p * sin_p)
            - (1.0 / (2.0 * ecc)) * np.log((1.0 - ecc * sin_p) / (1.0 + ecc * sin_p))
        )

    qp = float(_authalic_q(np.pi / 2.0))
    phi = np.deg2rad(lat_arr)
    lam = np.deg2rad(lon_arr)

    q = _authalic_q(phi)
    beta = np.arcsin(np.clip(q / qp, -1.0, 1.0))
    beta0 = float(np.arcsin(np.clip(float(_authalic_q(phi0)) / qp, -1.0, 1.0)))
    rq = a * np.sqrt(qp / 2.0)
    m0 = float(np.cos(phi0) / np.sqrt(1.0 - e2 * np.sin(phi0) ** 2))
    d_scale = a * m0 / (rq * np.cos(beta0))

    denom = 1.0 + np.sin(beta0) * np.sin(beta) + np.cos(beta0) * np.cos(beta) * np.cos(lam - lam0)
    b_factor = rq * np.sqrt(2.0 / np.maximum(denom, 1e-12))
    easting = e0 + b_factor * d_scale * np.cos(beta) * np.sin(lam - lam0)
    northing = n0 + (b_factor / d_scale) * (
        np.cos(beta0) * np.sin(beta) - np.sin(beta0) * np.cos(beta) * np.cos(lam - lam0)
    )
    return easting, northing


def prepare_traffic_series(
    input_path: Path,
    station_review_path: Path | None = None,
) -> tuple[pd.DataFrame, str]:
    """Load traffic_clean.parquet and apply PREREG_F11 Team 3 + F5 filters."""
    data_version = file_fingerprint(input_path)
    traffic = load_traffic_input(input_path)
    if traffic.empty:
        return pd.DataFrame(), data_version

    primary, _ = audit_and_filter(traffic)
    if primary.empty or "audit_status" not in primary.columns:
        return pd.DataFrame(), data_version

    valid = primary.loc[primary["audit_status"] == "valid_candidate"].copy()
    valid["direction"] = valid["direction"].fillna("both")
    valid["value"] = pd.to_numeric(valid["value"], errors="coerce")
    valid["lon"] = pd.to_numeric(valid["lon"], errors="coerce")
    valid["lat"] = pd.to_numeric(valid["lat"], errors="coerce")
    valid = valid.loc[
        (valid["value"] > 0)
        & np.isfinite(valid["lon"])
        & np.isfinite(valid["lat"])
    ].copy()
    if valid.empty:
        return pd.DataFrame(), data_version

    if station_review_path is not None and station_review_path.is_file():
        valid = _drop_unreliable_f5(valid, station_review_path)
    if valid.empty:
        return pd.DataFrame(), data_version

    city_primary: dict[str, str] = {}
    for city, grp in valid.groupby("city"):
        avail = sorted(grp["metric_type"].unique(), key=lambda m: METRIC_PRIORITY.get(str(m), 99))
        city_primary[str(city)] = str(avail[0])

    valid = valid.loc[valid["metric_type"] == valid["city"].map(city_primary)].copy()
    valid["year"] = pd.to_numeric(valid["year"], errors="coerce").astype(int)
    valid["series_id"] = valid["location_id"].astype(str) + "|" + valid["direction"].astype(str)
    valid["flow_scope"] = valid["flow_scope"].fillna("unknown").astype(str)
    return valid.reset_index(drop=True), data_version


def load_air_stations(air_path: Path) -> pd.DataFrame:
    """Load and validate station-year NO2 (and optional PM2.5) observations."""
    air = pd.read_parquet(air_path)
    required = {"station_id", "city", "year", "no2_mean_ugm3", "station_type", "lon", "lat"}
    missing = sorted(required - set(air.columns))
    if missing:
        raise ValueError(f"air_quality_stations is missing required columns: {missing}")

    work = air.copy()
    if "pm25_mean_ugm3" not in work.columns:
        work["pm25_mean_ugm3"] = np.nan
    if "source" not in work.columns:
        work["source"] = "unknown"

    work["year"] = pd.to_numeric(work["year"], errors="coerce")
    work["no2_mean_ugm3"] = pd.to_numeric(work["no2_mean_ugm3"], errors="coerce")
    work["pm25_mean_ugm3"] = pd.to_numeric(work["pm25_mean_ugm3"], errors="coerce")
    work["lon"] = pd.to_numeric(work["lon"], errors="coerce")
    work["lat"] = pd.to_numeric(work["lat"], errors="coerce")
    work = work.loc[
        work["station_type"].isin(VALID_STATION_TYPES)
        & work["year"].notna()
        & (work["no2_mean_ugm3"] > 0)
        & np.isfinite(work["no2_mean_ugm3"])
        & np.isfinite(work["lon"])
        & np.isfinite(work["lat"])
    ].copy()
    work["year"] = work["year"].astype(int)
    work["station_id"] = work["station_id"].astype(str)
    work["city"] = work["city"].astype(str)
    return work.drop_duplicates(subset=["city", "station_id", "year"], keep="first").reset_index(drop=True)


def match_air_traffic_pairs(
    air_df: pd.DataFrame,
    traffic_df: pd.DataFrame,
    *,
    station_types: tuple[str, ...] = ("traffic",),
    max_distance_m: float = MAX_DISTANCE_M,
    data_version: str = "",
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Match each eligible air station to its unique nearest counter series within ``max_distance_m``."""
    empty_pairs = pd.DataFrame(columns=list(CAP_TRAM_COLUMNS))
    if air_df.empty or traffic_df.empty:
        return empty_pairs, pd.DataFrame()

    air_sub = air_df.loc[air_df["station_type"].isin(station_types)].copy()
    if air_sub.empty:
        return empty_pairs, pd.DataFrame()

    aq_meta = (
        air_sub.groupby(["city", "station_id", "station_type"], as_index=False)
        .agg(
            aq_lon=("lon", "median"),
            aq_lat=("lat", "median"),
            source=("source", "first"),
        )
    )
    aq_e, aq_n = project_to_epsg3035(aq_meta["aq_lon"].to_numpy(), aq_meta["aq_lat"].to_numpy())
    aq_meta["aq_e"] = aq_e
    aq_meta["aq_n"] = aq_n

    tr_meta = (
        traffic_df.groupby(["city", "series_id", "location_id", "direction", "metric_type"], as_index=False)
        .agg(
            traffic_lon=("lon", "median"),
            traffic_lat=("lat", "median"),
            flow_scope=("flow_scope", lambda s: str(s.mode().iloc[0]) if not s.mode().empty else "unknown"),
        )
    )
    tr_e, tr_n = project_to_epsg3035(tr_meta["traffic_lon"].to_numpy(), tr_meta["traffic_lat"].to_numpy())
    tr_meta["tr_e"] = tr_e
    tr_meta["tr_n"] = tr_n

    aq_years = {
        (str(c), str(sid)): set(int(y) for y in grp["year"])
        for (c, sid), grp in air_sub.groupby(["city", "station_id"])
    }
    tr_years = {
        (str(c), str(ser)): set(int(y) for y in grp["year"])
        for (c, ser), grp in traffic_df.groupby(["city", "series_id"])
    }

    pair_rows: list[dict[str, Any]] = []
    panel_parts: list[pd.DataFrame] = []

    for city, aq_city in aq_meta.groupby("city", sort=True):
        tr_city = tr_meta.loc[tr_meta["city"] == city].reset_index(drop=True)
        if tr_city.empty:
            continue

        tr_coords = tr_city[["tr_e", "tr_n"]].to_numpy(dtype=float)
        air_city_obs = air_sub.loc[air_sub["city"] == city]
        tr_city_obs = traffic_df.loc[traffic_df["city"] == city]

        for _, aq_row in aq_city.sort_values("station_id").iterrows():
            sid = str(aq_row["station_id"])
            st_years = aq_years.get((str(city), sid), set())
            if not st_years:
                continue

            dists = np.hypot(
                tr_coords[:, 0] - float(aq_row["aq_e"]),
                tr_coords[:, 1] - float(aq_row["aq_n"]),
            )
            within_idx = np.where(dists <= max_distance_m)[0]
            if within_idx.size == 0:
                continue

            candidates: list[tuple[float, int, int, str, dict[str, Any], set[int]]] = []
            for idx in within_idx:
                tr_row = tr_city.iloc[int(idx)]
                ser_id = str(tr_row["series_id"])
                overlap = st_years & tr_years.get((str(city), ser_id), set())
                if not overlap:
                    continue
                n_excl_covid = sum(1 for y in overlap if y not in COVID_YEARS)
                dist_m = float(dists[int(idx)])
                candidates.append(
                    (
                        round(dist_m, 3),
                        -n_excl_covid,
                        -len(overlap),
                        ser_id,
                        {**tr_row.to_dict(), "distance_m": dist_m},
                        overlap,
                    )
                )
            if not candidates:
                continue

            candidates.sort(key=lambda item: (item[0], item[1], item[2], item[3]))
            best = candidates[0]
            best_tr = best[4]
            overlap = sorted(best[5])
            n_excl_covid = -best[1]
            pair_id = f"{city}::{sid}::{best_tr['series_id']}"

            aq_obs = air_city_obs.loc[
                (air_city_obs["station_id"] == sid) & (air_city_obs["year"].isin(overlap)),
                ["city", "station_id", "station_type", "year", "no2_mean_ugm3", "pm25_mean_ugm3", "source"],
            ]
            tr_obs = tr_city_obs.loc[
                (tr_city_obs["series_id"] == best_tr["series_id"]) & (tr_city_obs["year"].isin(overlap)),
                ["year", "value", "metric_type", "flow_scope", "location_id", "direction"],
            ]
            joined = aq_obs.merge(tr_obs, on="year", how="inner")
            if joined.empty:
                continue

            joined["pair_id"] = pair_id
            joined["series_id"] = str(best_tr["series_id"])
            joined["distance_m"] = round(float(best_tr["distance_m"]), 2)
            joined["log_no2"] = np.log(joined["no2_mean_ugm3"].to_numpy(dtype=float))
            joined["log_aadt"] = np.log(joined["value"].to_numpy(dtype=float))
            panel_parts.append(joined)

            pair_rows.append(
                {
                    "pair_id": pair_id,
                    "city": str(city),
                    "station_id": sid,
                    "station_type": str(aq_row["station_type"]),
                    "aq_lon": round(float(aq_row["aq_lon"]), 6),
                    "aq_lat": round(float(aq_row["aq_lat"]), 6),
                    "location_id": str(best_tr["location_id"]),
                    "direction": str(best_tr["direction"]),
                    "metric_type": str(best_tr["metric_type"]),
                    "flow_scope": str(best_tr["flow_scope"]),
                    "traffic_lon": round(float(best_tr["traffic_lon"]), 6),
                    "traffic_lat": round(float(best_tr["traffic_lat"]), 6),
                    "distance_m": round(float(best_tr["distance_m"]), 2),
                    "n_years_overlap": int(len(joined)),
                    "n_years_excl_covid": int(n_excl_covid),
                    "year_min": int(joined["year"].min()),
                    "year_max": int(joined["year"].max()),
                    "eligible_main_fe": bool(n_excl_covid >= 2),
                    "mean_no2_ugm3": round(float(joined["no2_mean_ugm3"].mean()), 2),
                    "mean_aadt": round(float(joined["value"].mean()), 1),
                    "source": str(aq_row["source"]),
                    "data_version": data_version,
                }
            )

    if not pair_rows:
        return empty_pairs, pd.DataFrame()

    cap_df = (
        pd.DataFrame(pair_rows)
        .loc[:, list(CAP_TRAM_COLUMNS)]
        .sort_values(["city", "distance_m", "station_id"], kind="mergesort")
        .reset_index(drop=True)
    )
    panel_df = (
        pd.concat(panel_parts, ignore_index=True)
        .sort_values(["city", "pair_id", "year"], kind="mergesort")
        .reset_index(drop=True)
    )
    return cap_df, panel_df


def _prune_singletons(df: pd.DataFrame, group_cols: Sequence[str]) -> pd.DataFrame:
    """Iteratively drop groups with fewer than 2 observations across all FE dimensions."""
    work = df.copy()
    while not work.empty:
        before = len(work)
        for col in group_cols:
            counts = work.groupby(col)[col].transform("size")
            work = work.loc[counts >= 2].copy()
            if work.empty:
                return work
        if len(work) == before:
            break
    return work


def _cluster_cr1_variance(
    X: np.ndarray,
    resid: np.ndarray,
    clusters: np.ndarray,
    n_non_nested_k: int,
) -> np.ndarray:
    """CR1 cluster-robust covariance matrix with small-sample DoF adjustment."""
    n_obs = X.shape[0]
    k = X.shape[1]
    uniq_clusters, inv = np.unique(clusters, return_inverse=True)
    n_clusters = len(uniq_clusters)
    if n_clusters < 2 or n_obs <= n_non_nested_k + 1:
        return np.full((k, k), np.nan, dtype=float)

    xtx_inv = np.linalg.pinv(X.T @ X)
    scores = X * resid[:, None]
    cluster_sums = np.zeros((n_clusters, k), dtype=float)
    np.add.at(cluster_sums, inv, scores)
    meat = cluster_sums.T @ cluster_sums

    adj = (n_clusters / (n_clusters - 1.0)) * ((n_obs - 1.0) / max(n_obs - n_non_nested_k, 1))
    return adj * (xtx_inv @ meat @ xtx_inv)


def estimate_twoway_fe_clustered(
    panel_df: pd.DataFrame,
    *,
    y_col: str,
    x_col: str = "log_aadt",
    fe_time_col: str = "city_year",
    exclude_covid: bool = True,
) -> dict[str, Any]:
    """Estimate y = alpha_p + lambda_{fe_time} + beta * x + eps with pair-clustered CR1 SEs."""
    work = panel_df.copy()
    if exclude_covid:
        work = work.loc[~work["year"].isin(COVID_YEARS)].copy()
    work = work.loc[
        np.isfinite(pd.to_numeric(work[y_col], errors="coerce"))
        & np.isfinite(pd.to_numeric(work[x_col], errors="coerce"))
    ].copy()
    work[fe_time_col] = (
        work["city"].astype(str) + "::" + work["year"].astype(str)
        if fe_time_col == "city_year"
        else work["year"].astype(str)
    )

    # Pairs with >= 2 observations in the filtered sample (PREREG denominator)
    pair_ge2 = work.groupby("pair_id")["pair_id"].transform("size") >= 2
    work_ge2 = work.loc[pair_ge2].copy()
    n_pairs_ge2 = int(work_ge2["pair_id"].nunique()) if not work_ge2.empty else 0
    n_cities = int(work_ge2["city"].nunique()) if not work_ge2.empty else 0
    n_obs_ge2 = int(len(work_ge2))

    # Iteratively prune singleton pairs and singleton time-FE cells so remaining rows
    # actually identify the within-pair, within-time-FE slope.
    pruned = _prune_singletons(work_ge2, ("pair_id", fe_time_col))
    n_pairs_eff = int(pruned["pair_id"].nunique()) if not pruned.empty else 0
    n_obs_eff = int(len(pruned))

    empty_result: dict[str, Any] = {
        "n_cities": n_cities,
        "n_pairs": n_pairs_ge2,
        "n_pairs_eff": n_pairs_eff,
        "n_obs": n_obs_ge2,
        "n_obs_eff": n_obs_eff,
        "beta": np.nan,
        "se_cluster": np.nan,
        "ci95_low": np.nan,
        "ci95_high": np.nan,
        "p_value": np.nan,
        "r2_within": np.nan,
        "pruned_df": pruned,
        "x_tilde": np.empty(0, dtype=float),
        "y_tilde": np.empty(0, dtype=float),
    }
    if pruned.empty or n_pairs_eff < 2:
        return empty_result

    y_vals = pruned[y_col].to_numpy(dtype=float)
    x_vals = pruned[x_col].to_numpy(dtype=float)

    # Exact within-pair demeaning (M_pair)
    y_pair = y_vals - pruned.groupby("pair_id")[y_col].transform("mean").to_numpy(dtype=float)
    x_pair = x_vals - pruned.groupby("pair_id")[x_col].transform("mean").to_numpy(dtype=float)

    time_dummies = pd.get_dummies(pruned[fe_time_col], drop_first=False, dtype=float)
    time_pair = (time_dummies - time_dummies.groupby(pruned["pair_id"]).transform("mean")).to_numpy(dtype=float)

    # Orthonormal basis of column space of M_pair * D_time via SVD
    u, s, _ = np.linalg.svd(time_pair, full_matrices=False)
    rank = int(np.sum(s > 1e-10 * (s[0] if s.size > 0 else 1.0))) if s.size > 0 else 0
    u_r = u[:, :rank]

    y_tilde = y_pair - (u_r @ (u_r.T @ y_pair)) if rank > 0 else y_pair
    x_tilde = x_pair - (u_r @ (u_r.T @ x_pair)) if rank > 0 else x_pair

    denom = float(x_tilde @ x_tilde)
    if denom <= 1e-12:
        return empty_result

    beta = float((x_tilde @ y_tilde) / denom)
    resid = y_tilde - beta * x_tilde
    tss = float(y_tilde @ y_tilde)
    rss = float(resid @ resid)
    r2_within = float(1.0 - rss / tss) if tss > 1e-12 else np.nan

    clusters = pruned["pair_id"].to_numpy()
    cov = _cluster_cr1_variance(x_tilde[:, None], resid, clusters, n_non_nested_k=1 + rank)
    se = float(np.sqrt(cov[0, 0])) if np.isfinite(cov[0, 0]) and cov[0, 0] >= 0 else np.nan
    df_t = max(n_pairs_eff - 1, 1)
    if np.isfinite(se) and se > 0 and n_pairs_eff >= 2:
        t_crit = float(stats.t.ppf(0.975, df=df_t))
        ci_low = beta - t_crit * se
        ci_high = beta + t_crit * se
        t_stat = abs(beta / se)
        p_val = float(2.0 * (1.0 - stats.t.cdf(t_stat, df=df_t)))
    else:
        ci_low, ci_high, p_val = np.nan, np.nan, np.nan

    return {
        "n_cities": int(pruned["city"].nunique()),
        "n_pairs": n_pairs_ge2,
        "n_pairs_eff": n_pairs_eff,
        "n_obs": n_obs_ge2,
        "n_obs_eff": n_obs_eff,
        "beta": beta,
        "se_cluster": se,
        "ci95_low": ci_low,
        "ci95_high": ci_high,
        "p_value": p_val,
        "r2_within": r2_within,
        "pruned_df": pruned,
        "x_tilde": x_tilde,
        "y_tilde": y_tilde,
    }


def estimate_common_year_effects(
    panel_df: pd.DataFrame,
    *,
    y_col: str = "log_no2",
    x_col: str = "log_aadt",
    exclude_covid: bool = True,
    data_version: str = "",
) -> tuple[dict[str, Any], pd.DataFrame]:
    """Estimate alpha_p + lambda_t + beta * log_aadt to extract year fixed effects."""
    empty_years = pd.DataFrame(columns=list(HIEU_UNG_NAM_COLUMNS))
    work = panel_df.copy()
    if exclude_covid:
        work = work.loc[~work["year"].isin(COVID_YEARS)].copy()
    work = work.loc[
        np.isfinite(pd.to_numeric(work[y_col], errors="coerce"))
        & np.isfinite(pd.to_numeric(work[x_col], errors="coerce"))
    ].copy()
    pair_ge2 = work.groupby("pair_id")["pair_id"].transform("size") >= 2
    work = work.loc[pair_ge2].copy()
    pruned = _prune_singletons(work, ("pair_id", "year"))
    if pruned.empty or pruned["pair_id"].nunique() < 2 or pruned["year"].nunique() < 2:
        return (
            {
                "n_cities": 0,
                "n_pairs": int(work["pair_id"].nunique()) if not work.empty else 0,
                "n_pairs_eff": 0,
                "n_obs": int(len(work)),
                "n_obs_eff": 0,
                "beta": np.nan,
                "se_cluster": np.nan,
                "ci95_low": np.nan,
                "ci95_high": np.nan,
                "p_value": np.nan,
                "r2_within": np.nan,
                "xu_huong_nam_pct": np.nan,
            },
            empty_years,
        )

    years = sorted(int(y) for y in pruned["year"].unique())
    base_year = 2019 if 2019 in years else years[0]
    other_years = [y for y in years if y != base_year]

    y_vals = pruned[y_col].to_numpy(dtype=float)
    y_tilde = y_vals - pruned.groupby("pair_id")[y_col].transform("mean").to_numpy(dtype=float)
    x_vals = pruned[x_col].to_numpy(dtype=float)
    x_tilde = x_vals - pruned.groupby("pair_id")[x_col].transform("mean").to_numpy(dtype=float)

    cols = [x_tilde]
    for yr in other_years:
        d = pd.Series((pruned["year"] == yr).to_numpy(dtype=float), index=pruned.index)
        d_tilde = (d - d.groupby(pruned["pair_id"]).transform("mean")).to_numpy(dtype=float)
        cols.append(d_tilde)

    X = np.column_stack(cols)
    coef, *_ = np.linalg.lstsq(X, y_tilde, rcond=None)
    resid = y_tilde - X @ coef
    tss = float(y_tilde @ y_tilde)
    rss = float(resid @ resid)
    r2_within = float(1.0 - rss / tss) if tss > 1e-12 else np.nan

    clusters = pruned["pair_id"].to_numpy()
    cov = _cluster_cr1_variance(X, resid, clusters, n_non_nested_k=X.shape[1])
    n_pairs_eff = int(pruned["pair_id"].nunique())
    df_t = max(n_pairs_eff - 1, 1)
    t_crit = float(stats.t.ppf(0.975, df=df_t))

    year_obs_counts = pruned.groupby("year").agg(
        n_pairs=("pair_id", "nunique"),
        n_obs=("pair_id", "size"),
    )

    yr_rows: list[dict[str, Any]] = [
        {
            "year": base_year,
            "nam_goc": base_year,
            "lambda_hat": 0.0,
            "se_cluster": 0.0,
            "ci95_low": 0.0,
            "ci95_high": 0.0,
            "pct_change_vs_base": 0.0,
            "n_pairs": int(year_obs_counts.loc[base_year, "n_pairs"]),
            "n_obs": int(year_obs_counts.loc[base_year, "n_obs"]),
            "data_version": data_version,
        }
    ]
    for idx, yr in enumerate(other_years, start=1):
        lam = float(coef[idx])
        se_lam = float(np.sqrt(cov[idx, idx])) if np.isfinite(cov[idx, idx]) and cov[idx, idx] >= 0 else np.nan
        ci_l = lam - t_crit * se_lam if np.isfinite(se_lam) else np.nan
        ci_h = lam + t_crit * se_lam if np.isfinite(se_lam) else np.nan
        yr_rows.append(
            {
                "year": yr,
                "nam_goc": base_year,
                "lambda_hat": round(lam, 6),
                "se_cluster": round(se_lam, 6) if np.isfinite(se_lam) else np.nan,
                "ci95_low": round(ci_l, 6) if np.isfinite(ci_l) else np.nan,
                "ci95_high": round(ci_h, 6) if np.isfinite(ci_h) else np.nan,
                "pct_change_vs_base": round((np.exp(lam) - 1.0) * 100.0, 3),
                "n_pairs": int(year_obs_counts.loc[yr, "n_pairs"]),
                "n_obs": int(year_obs_counts.loc[yr, "n_obs"]),
                "data_version": data_version,
            }
        )

    yr_df = pd.DataFrame(yr_rows).sort_values("year").reset_index(drop=True)
    # Linear trend across estimated lambda_hat values (%/year holding traffic constant)
    slope_log, *_ = np.polyfit(yr_df["year"].to_numpy(dtype=float), yr_df["lambda_hat"].to_numpy(dtype=float), 1)
    annual_trend_pct = float((np.exp(slope_log) - 1.0) * 100.0)

    beta = float(coef[0])
    se_b = float(np.sqrt(cov[0, 0])) if np.isfinite(cov[0, 0]) and cov[0, 0] >= 0 else np.nan
    ci_b_l = beta - t_crit * se_b if np.isfinite(se_b) else np.nan
    ci_b_h = beta + t_crit * se_b if np.isfinite(se_b) else np.nan
    p_b = float(2.0 * (1.0 - stats.t.cdf(abs(beta / se_b), df=df_t))) if np.isfinite(se_b) and se_b > 0 else np.nan

    return (
        {
            "n_cities": int(pruned["city"].nunique()),
            "n_pairs": int(work["pair_id"].nunique()),
            "n_pairs_eff": n_pairs_eff,
            "n_obs": int(len(work)),
            "n_obs_eff": int(len(pruned)),
            "beta": beta,
            "se_cluster": se_b,
            "ci95_low": ci_b_l,
            "ci95_high": ci_b_h,
            "p_value": p_b,
            "r2_within": r2_within,
            "xu_huong_nam_pct": annual_trend_pct,
        },
        yr_df.loc[:, list(HIEU_UNG_NAM_COLUMNS)],
    )


def decide_prereg_conclusion(res: dict[str, Any]) -> str:
    """Apply PREREG_F11.md Section 6 & 2026-12-01 amendment (effective pairs) strictly."""
    n_pairs = int(res.get("n_pairs_eff", 0))
    beta = float(res.get("beta", np.nan))
    ci_low = float(res.get("ci95_low", np.nan))
    if n_pairs < MIN_PAIRS_FOR_INFERENCE or not np.isfinite(beta) or not np.isfinite(ci_low):
        return "chi_mo_ta"
    if beta > 0.0 and ci_low > 0.0:
        return "co_quan_he"
    return "khong_du_chac"


def decide_non_main_label(res: dict[str, Any], role: str) -> str:
    """Return non-main conclusion labels so sensitivity/auxiliary rows never emit 'co_quan_he'."""
    prefix = role if role in ("do_nhay", "bo_sung", "phu") else "do_nhay"
    base = decide_prereg_conclusion(res)
    if base == "co_quan_he":
        return f"{prefix}_cung_chieu"
    return f"{prefix}_{base}"


def _round_opt(val: float, digits: int = 6) -> float:
    return round(float(val), digits) if np.isfinite(val) else np.nan


def _plot_figures(
    fig_dir: Path,
    cap_df: pd.DataFrame,
    panel_traffic: pd.DataFrame,
    main_res: dict[str, Any],
    ket_qua_df: pd.DataFrame,
    year_df: pd.DataFrame,
) -> None:
    """Create the three diagnostic & result charts inside ``outputs/air_quality/fig/``."""
    fig_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": "#cccccc", "axes.grid": True, "grid.alpha": 0.25})

    # Figure 1: City coverage and matching distance distribution
    if not cap_df.empty:
        city_counts = (
            cap_df.groupby("city", as_index=False)
            .agg(
                tong_cap=("pair_id", "size"),
                du_chuan_fe=("eligible_main_fe", "sum"),
            )
            .sort_values(["tong_cap", "du_chuan_fe", "city"], ascending=[True, True, False])
        )
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, max(4.8, 0.32 * len(city_counts) + 1.5)), dpi=160)
        y_pos = np.arange(len(city_counts))
        ax1.barh(y_pos, city_counts["tong_cap"], color="#9ecae1", label="Tổng cặp <= 200 m")
        ax1.barh(y_pos, city_counts["du_chuan_fe"], color="#08519c", label="Đủ >= 2 năm (bỏ 2020–2021)")
        ax1.set_yticks(y_pos)
        ax1.set_yticklabels(city_counts["city"])
        ax1.set_xlabel("Số cặp trạm đo khí 'traffic' – máy đếm")
        ax1.set_title(
            f"Cặp trạm theo thành phố (Tổng={len(cap_df)} cặp ở {cap_df['city'].nunique()} TP; "
            f"đủ FE={int(cap_df['eligible_main_fe'].sum())})"
        )
        ax1.legend(loc="lower right", frameon=True)

        ax2.hist(cap_df["distance_m"], bins=np.linspace(0, MAX_DISTANCE_M, 21), color="#2b8cbe", edgecolor="white")
        med_d = float(cap_df["distance_m"].median())
        ax2.axvline(med_d, color="#d94801", linestyle="--", linewidth=1.8, label=f"Trung vị = {med_d:.1f} m")
        ax2.set_xlabel("Khoảng cách ghép EPSG:3035 (m)")
        ax2.set_ylabel("Số cặp trạm")
        ax2.set_title("Phân phối khoảng cách ghép cặp (<= 200 m)")
        ax2.legend(frameon=True)

        fig.suptitle(
            "F11 · Ghép trạm NO2 ('traffic') với máy đếm lưu lượng (2015–2025, đơn vị: m, xe/ngày, µg/m³)",
            fontsize=11.5,
            fontweight="bold",
            y=1.01,
        )
        fig.tight_layout()
        fig.savefig(fig_dir / "01_cap_tram_khoang_cach_va_thanh_pho.png", dpi=160, bbox_inches="tight")
        plt.close(fig)

    # Figure 2: Within-pair/city-year scatter + elasticity comparison across specs
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 5.4), dpi=160)
    x_t = main_res.get("x_tilde", np.empty(0))
    y_t = main_res.get("y_tilde", np.empty(0))
    n_eff = int(main_res.get("n_pairs_eff", 0))
    if n_eff >= MIN_PAIRS_FOR_INFERENCE and x_t.size > 0:
        ax1.scatter(x_t, y_t, s=16, alpha=0.45, color="#3182bd", edgecolors="none")
        xs = np.linspace(float(np.percentile(x_t, 1)), float(np.percentile(x_t, 99)), 100)
        beta = float(main_res["beta"])
        ax1.plot(xs, beta * xs, color="#cb181d", linewidth=2.0, label=f"Độ dốc β = {beta:+.4f} (p={main_res['p_value']:.4f})")
        ax1.set_xlabel("Phần dư ln(AADT) sau FE cặp trạm & TP×năm")
        ax1.set_ylabel("Phần dư ln(NO2) sau FE cặp trạm & TP×năm")
        ax1.set_title(f"Mô hình chính bỏ 2020–2021 (n={n_eff} cặp, {main_res['n_obs_eff']} obs)")
        ax1.legend(frameon=True)
    else:
        sub = panel_traffic.loc[~panel_traffic["year"].isin(COVID_YEARS)] if not panel_traffic.empty else panel_traffic
        if not sub.empty:
            ax1.scatter(sub["log_aadt"], sub["log_no2"], s=20, alpha=0.55, color="#3182bd")
        ax1.set_xlabel("ln(AADT) [xe/ngày]")
        ax1.set_ylabel("ln(NO2) [µg/m³]")
        ax1.set_title(f"Mô tả ln(NO2) vs ln(AADT) (chỉ {n_eff} cặp < ngưỡng {MIN_PAIRS_FOR_INFERENCE})")

    no2_specs = ket_qua_df.loc[
        (ket_qua_df["bien_phu_thuoc"] == "log_no2") & ket_qua_df["beta"].notna()
    ].copy()
    if not no2_specs.empty:
        labels = {
            "chinh_bo_2020_2021": "Chính: traffic, bỏ 20–21 (FE cặp + TP×năm)",
            "do_nhay_giu_2020_2021": "Độ nhạy 1: giữ 2020–2021",
            "hieu_ung_nam_chung_bo_2020_2021": "Độ nhạy 2: FE cặp + năm chung",
            "do_nhay_them_nen_do_thi": "Độ nhạy 3: thêm trạm nền đô thị",
        }
        no2_specs["label"] = no2_specs["mo_hinh"].map(lambda m: labels.get(m, m))
        no2_specs = no2_specs.iloc[::-1].reset_index(drop=True)
        yp = np.arange(len(no2_specs))
        err_low = no2_specs["beta"] - no2_specs["ci95_low"]
        err_high = no2_specs["ci95_high"] - no2_specs["beta"]
        colors = ["#08519c" if m == "chinh_bo_2020_2021" else "#6baed6" for m in no2_specs["mo_hinh"]]
        ax2.errorbar(
            no2_specs["beta"],
            yp,
            xerr=[err_low.fillna(0.0), err_high.fillna(0.0)],
            fmt="o",
            color="#08519c",
            ecolor="#4292c6",
            elinewidth=2.0,
            capsize=4,
        )
        for i, row in no2_specs.iterrows():
            ax2.scatter([row["beta"]], [i], color=colors[i], s=55, zorder=4)
            ax2.text(
                float(row["ci95_high"] if np.isfinite(row["ci95_high"]) else row["beta"]) + 0.005,
                i,
                f"β={row['beta']:+.3f} (n={int(row['so_cap_hieu_luc'])})",
                va="center",
                fontsize=8.8,
            )
        ax2.axvline(0.0, color="#555555", linestyle="--", linewidth=1.2)
        hi_x = float(no2_specs["ci95_high"].fillna(no2_specs["beta"]).max())
        lo_x = float(no2_specs["ci95_low"].fillna(no2_specs["beta"]).min())
        ax2.set_xlim(min(lo_x - 0.04, -0.15), hi_x + 0.16)
        ax2.set_yticks(yp)
        ax2.set_yticklabels(no2_specs["label"])
        ax2.set_xlabel("Độ co giãn β của ln(NO2) theo ln(AADT) & CI 95% (gom theo cặp trạm)")
        ax2.set_title("So sánh mô hình chính và các kiểm tra độ nhạy")

    fig.suptitle(
        "F11 · Liên hệ giữa lưu lượng giao thông (AADT, xe/ngày) và NO2 ven đường (µg/m³)",
        fontsize=11.5,
        fontweight="bold",
        y=1.01,
    )
    fig.tight_layout()
    fig.savefig(fig_dir / "02_tuong_quan_no2_aadt_trong_cap.png", dpi=160, bbox_inches="tight")
    plt.close(fig)

    # Figure 3: Common year fixed effects holding traffic constant
    if not year_df.empty:
        fig, ax = plt.subplots(figsize=(9.5, 4.8), dpi=160)
        z_95 = 1.96
        pct = year_df["pct_change_vs_base"].to_numpy(dtype=float)
        lam = year_df["lambda_hat"].to_numpy(dtype=float)
        se = year_df["se_cluster"].fillna(0.0).to_numpy(dtype=float)
        lo_pct = (np.exp(lam - z_95 * se) - 1.0) * 100.0
        hi_pct = (np.exp(lam + z_95 * se) - 1.0) * 100.0
        yrs = year_df["year"].to_numpy(dtype=int)

        ax.axvspan(2019.6, 2021.4, color="#fdd0a2", alpha=0.35, label="Bỏ 2020–2021 (COVID-19)")
        ax.fill_between(yrs, lo_pct, hi_pct, color="#9ecae1", alpha=0.4, label="Khoảng tin cậy 95%")
        ax.plot(yrs, pct, marker="o", color="#08519c", linewidth=2.2, label="Hiệu ứng năm chung (xe/ngày giữ cố định)")
        ax.axhline(0.0, color="#666666", linestyle="--", linewidth=1.1)
        for y_v, p_v in zip(yrs, pct):
            ax.annotate(f"{p_v:+.1f}%", (y_v, p_v), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=8.5)

        base_yr = int(year_df["nam_goc"].iloc[0])
        yr_spec = ket_qua_df.loc[ket_qua_df["mo_hinh"] == "hieu_ung_nam_chung_bo_2020_2021"]
        n_pairs_yr = int(yr_spec["so_cap_hieu_luc"].iloc[0]) if not yr_spec.empty else int(year_df["n_pairs"].max())
        n_obs_yr = int(yr_spec["so_quan_sat"].iloc[0]) if not yr_spec.empty else int(year_df["n_obs"].sum())
        ax.set_xticks(yrs)
        ax.set_xlabel("Năm quan sát")
        ax.set_ylabel(f"Thay đổi NO2 (%) so với năm gốc {base_yr} (= 0%)")
        ax.set_title(
            f"F11 · Thay đổi NO2 ven đường theo năm khi giữ nguyên lưu lượng (n={n_pairs_yr} cặp, {n_obs_yr} quan sát)"
        )
        ax.legend(frameon=True, loc="upper right")
        fig.tight_layout()
        fig.savefig(fig_dir / "03_hieu_ung_nam_no2_co_dinh_luu_luong.png", dpi=160, bbox_inches="tight")
        plt.close(fig)


def run_f11(
    input_path: Path,
    air_stations_path: Path,
    output_dir: Path,
    station_review_path: Path | None = None,
) -> tuple[int, str]:
    """Execute F11 matching, econometric estimation, and file/figure generation."""
    if not input_path.is_file():
        return EXIT_ERROR, f"input file not found: {input_path}"
    if not air_stations_path.is_file():
        return EXIT_SKIP, f"skipped: missing air quality stations file ({air_stations_path})"

    np.random.seed(SEED)
    traffic_df, data_version = prepare_traffic_series(input_path, station_review_path)
    if traffic_df.empty:
        return EXIT_SKIP, "skipped: no valid traffic counter series remain after Team 3 + F5 filtering"

    air_df = load_air_stations(air_stations_path)
    if air_df.empty:
        return EXIT_SKIP, "skipped: air_quality_stations contains no valid NO2 station-year records"

    cap_df, panel_traffic = match_air_traffic_pairs(
        air_df,
        traffic_df,
        station_types=("traffic",),
        max_distance_m=MAX_DISTANCE_M,
        data_version=data_version,
    )

    _, panel_all = match_air_traffic_pairs(
        air_df,
        traffic_df,
        station_types=("traffic", "urban_background"),
        max_distance_m=MAX_DISTANCE_M,
        data_version=data_version,
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    cap_df.to_csv(output_dir / "cap_tram.csv", index=False, encoding="utf-8")

    # Run main + sensitivity + auxiliary regressions per PREREG_F11.md
    main_res = estimate_twoway_fe_clustered(
        panel_traffic, y_col="log_no2", x_col="log_aadt", fe_time_col="city_year", exclude_covid=True
    )
    main_conc = decide_prereg_conclusion(main_res)

    sens_covid = estimate_twoway_fe_clustered(
        panel_traffic, y_col="log_no2", x_col="log_aadt", fe_time_col="city_year", exclude_covid=False
    )
    year_summary, year_df = estimate_common_year_effects(
        panel_traffic, y_col="log_no2", x_col="log_aadt", exclude_covid=True, data_version=data_version
    )
    sens_bg = estimate_twoway_fe_clustered(
        panel_all, y_col="log_no2", x_col="log_aadt", fe_time_col="city_year", exclude_covid=True
    )

    # Auxiliary PM2.5 regression (secondary pollutant reported in PREREG_F11 Section 2)
    panel_pm = panel_traffic.loc[panel_traffic["pm25_mean_ugm3"] > 0].copy()
    if not panel_pm.empty:
        panel_pm["log_pm25"] = np.log(panel_pm["pm25_mean_ugm3"].to_numpy(dtype=float))
    pm_res = (
        estimate_twoway_fe_clustered(
            panel_pm, y_col="log_pm25", x_col="log_aadt", fe_time_col="city_year", exclude_covid=True
        )
        if not panel_pm.empty
        else {
            "n_cities": 0, "n_pairs": 0, "n_pairs_eff": 0, "n_obs": 0, "n_obs_eff": 0,
            "beta": np.nan, "se_cluster": np.nan, "ci95_low": np.nan, "ci95_high": np.nan,
            "p_value": np.nan, "r2_within": np.nan,
        }
    )

    def _row(
        name: str,
        role: str,
        dep: str,
        st_scope: str,
        excl_covid: bool,
        fe_desc: str,
        res: dict[str, Any],
        conc: str,
        note: str,
        annual_pct: float = np.nan,
    ) -> dict[str, Any]:
        return {
            "mo_hinh": name,
            "vai_tro": role,
            "bien_phu_thuoc": dep,
            "loai_tram_khi": st_scope,
            "bo_2020_2021": excl_covid,
            "hieu_ung_co_dinh": fe_desc,
            "so_thanh_pho": int(res["n_cities"]),
            "so_cap": int(res["n_pairs"]),
            "so_cap_hieu_luc": int(res["n_pairs_eff"]),
            "so_quan_sat": int(res["n_obs_eff"]),
            "beta": _round_opt(res["beta"]),
            "se_cluster": _round_opt(res["se_cluster"]),
            "ci95_low": _round_opt(res["ci95_low"]),
            "ci95_high": _round_opt(res["ci95_high"]),
            "p_value": _round_opt(res["p_value"]),
            "r2_within": _round_opt(res["r2_within"]),
            "xu_huong_nam_pct": _round_opt(annual_pct, 3),
            "ket_luan": conc,
            "ghi_chu": note,
            "data_version": data_version,
        }

    # For PREREG threshold < 30 effective pairs (Sửa đổi 2026-12-01), leave main descriptive note explicit
    main_note = (
        f"Bán kính <= {int(MAX_DISTANCE_M)} m (EPSG:3035); sai số chuẩn CR1 gom theo pair_id; "
        f"F5 lọc khong_nen_dung; ngưỡng PREREG >= {MIN_PAIRS_FOR_INFERENCE} cặp hiệu lực (Sửa đổi 2026-12-01)."
    )
    if main_res["n_pairs_eff"] < MIN_PAIRS_FOR_INFERENCE:
        main_note += f" Chỉ có {main_res['n_pairs_eff']} cặp hiệu lực (< {MIN_PAIRS_FOR_INFERENCE}), chỉ mô tả."

    ket_qua_rows = [
        _row(
            "chinh_bo_2020_2021", "chinh", "log_no2", "traffic", True, "pair_id + city_year",
            main_res, main_conc, main_note,
        ),
        _row(
            "do_nhay_giu_2020_2021", "do_nhay", "log_no2", "traffic", False, "pair_id + city_year",
            sens_covid, decide_non_main_label(sens_covid, "do_nhay"),
            "Kiểm tra độ nhạy giữ nguyên 2020–2021 (không thay kết luận chính).",
        ),
        _row(
            "hieu_ung_nam_chung_bo_2020_2021", "bo_sung", "log_no2", "traffic", True, "pair_id + year",
            year_summary, decide_non_main_label(year_summary, "bo_sung"),
            "Mô hình bổ sung (pair_id + year) ước lượng xu hướng NO2 theo năm chung khi giữ nguyên AADT.",
            annual_pct=float(year_summary.get("xu_huong_nam_pct", np.nan)),
        ),
        _row(
            "do_nhay_them_nen_do_thi", "do_nhay", "log_no2", "traffic+urban_background", True, "pair_id + city_year",
            sens_bg, decide_non_main_label(sens_bg, "do_nhay"),
            "Kiểm tra độ nhạy mở rộng thêm trạm urban_background gần máy đếm <= 200 m.",
        ),
        _row(
            "phu_pm25_bo_2020_2021", "phu", "log_pm25", "traffic", True, "pair_id + city_year",
            pm_res, decide_non_main_label(pm_res, "phu"),
            "Phân tích phụ PM2.5 trên các cặp trạm traffic có số đo PM2.5.",
        ),
    ]
    ket_qua_df = pd.DataFrame(ket_qua_rows).loc[:, list(KET_QUA_COLUMNS)]
    ket_qua_df.to_csv(output_dir / "ket_qua_f11.csv", index=False, encoding="utf-8")

    year_df.to_csv(output_dir / "hieu_ung_nam_f11.csv", index=False, encoding="utf-8")

    danh_gia_rows = []
    for r in ket_qua_rows:
        danh_gia_rows.append(
            {
                "chuc_nang": "F11",
                "thanh_pho": f"{r['so_thanh_pho']}_thanh_pho",
                "phuong_phap": r["mo_hinh"],
                "thuoc_do": f"elasticity_{r['bien_phu_thuoc']}_theo_log_aadt",
                "gia_tri": r["beta"],
                "ci95_low": r["ci95_low"],
                "ci95_high": r["ci95_high"],
                "p_value": r["p_value"],
                "so_cap": r["so_cap_hieu_luc"],
                "so_quan_sat": r["so_quan_sat"],
                "ket_luan": r["ket_luan"],
                "ghi_chu": r["ghi_chu"],
                "data_version": data_version,
            }
        )
    pd.DataFrame(danh_gia_rows).loc[:, list(DANH_GIA_COLUMNS)].to_csv(
        output_dir / "danh_gia.csv", index=False, encoding="utf-8"
    )

    _plot_figures(output_dir / "fig", cap_df, panel_traffic, main_res, ket_qua_df, year_df)

    msg = (
        f"air_quality_f11 ok: data_version={data_version}, matched_pairs={len(cap_df)}, "
        f"main_eff_pairs={main_res['n_pairs_eff']}, main_obs={main_res['n_obs_eff']}, "
        f"beta={main_res['beta']:.4f}, ket_luan={main_conc}"
        if np.isfinite(main_res["beta"])
        else f"air_quality_f11 ok: data_version={data_version}, matched_pairs={len(cap_df)}, "
        f"main_eff_pairs={main_res['n_pairs_eff']}, ket_luan={main_conc}"
    )
    return EXIT_OK, msg


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m assets.air_quality_f11",
        description="Estimate F11 roadside NO2 elasticity wrt traffic AADT.",
    )
    parser.add_argument("--input", required=True, type=Path, help="Path to traffic_clean.parquet.")
    parser.add_argument(
        "--air-stations",
        type=Path,
        default=None,
        help="Path to air_quality_stations.parquet (defaults to <output>/air_quality_stations.parquet).",
    )
    parser.add_argument(
        "--station-review",
        type=Path,
        default=None,
        help="Optional path to F5 station_review.parquet to drop 'khong_nen_dung' rows.",
    )
    parser.add_argument("--output", required=True, type=Path, help="Output directory (outputs/air_quality).")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    air_path = args.air_stations if args.air_stations is not None else args.output / "air_quality_stations.parquet"
    try:
        code, msg = run_f11(args.input, air_path, args.output, args.station_review)
    except Exception as exc:
        print(f"air_quality_f11 error: {exc}", file=sys.stderr)
        return EXIT_ERROR

    if code in (EXIT_OK, EXIT_SKIP):
        print(msg)
    else:
        print(msg, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
