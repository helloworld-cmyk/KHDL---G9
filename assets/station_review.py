"""F5 annual station quality review module (HU-2.2).

Generates station-year and city-year quality review artifacts from
``traffic_clean.parquet`` according to Section 7.1 of ``KE_HOACH_V4_0.md`` and
the locked rules in ``outputs/quality/PREREG_F5.md``.

Run from the repository root::

    python -m assets.station_review --input harmonized_traffic_data/traffic_clean.parquet --output outputs/quality
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

EXIT_OK = 0
EXIT_SKIP = 10
EXIT_ERROR = 1

DEFAULT_SEED = 42
DEFAULT_Z_THRESHOLD = 3.5
DEFAULT_SCALE_FLOOR = 0.013
DEFAULT_MIN_GROUP_N = 10
DEFAULT_RECENT_YEARS = 3
MAD_TO_SIGMA = 1.4826

VALUE_MIN = 2.0
VALUE_MAX = 200_000.0
MIN_MONTHS_COVERED = 9

METRIC_PRIORITY = (
    "AADT",
    "AAWT_as_AADT",
    "AADT_weekday_proxy",
    "AAWT",
    "AADT_modelled",
)

SIGNALS = (
    "thieu_do_phu",
    "khong_do_truc_tiep",
    "doi_vi_tri",
    "nhieu_vi_tri",
    "lech_nam_truoc",
    "xuat_hien_bien_mat",
    "gia_tri_bat_thuong",
)

SEVERE_SIGNALS = ("thieu_do_phu", "nhieu_vi_tri", "gia_tri_bat_thuong")
NOTE_SIGNALS = ("lech_nam_truoc", "khong_do_truc_tiep", "doi_vi_tri", "xuat_hien_bien_mat")
TRUST_LEVELS = ("tin_cay", "dung_duoc_co_ghi_chu", "khong_nen_dung", "chua_du_thong_tin")

SIGNAL_LABELS_VI = {
    "thieu_do_phu": "thiếu độ phủ",
    "khong_do_truc_tiep": "không đo trực tiếp",
    "doi_vi_tri": "dời vị trí",
    "nhieu_vi_tri": "nhiều vị trí",
    "lech_nam_truoc": "lệch năm trước",
    "xuat_hien_bien_mat": "xuất hiện/biến mất",
    "gia_tri_bat_thuong": "giá trị bất thường",
}

REQUIRED_COLUMNS = (
    "city",
    "location_id",
    "year",
    "direction",
    "metric_type",
    "value",
    "data_kind",
    "location_id_kind",
    "lon",
    "lat",
    "osm_type",
    "months_covered",
    "n_valid_days",
    "n_expected_days",
    "coverage_known",
    "quality_flags",
)

STATION_REVIEW_COLUMNS = [
    "city",
    "location_id",
    "year",
    "metric_type",
    "lon",
    "lat",
    "osm_type",
    "signals",
    "signals_checked",
    "months_covered",
    "coverage_ratio",
    "yoy_log_change",
    "city_median_log_change",
    "yoy_robust_z",
    "muc_tin_cay",
    "can_kiem_tra",
    "ly_do",
    "data_version",
]

CITY_REVIEW_COLUMNS = [
    "city",
    "year",
    "metric_type",
    "n_stations",
    "n_tin_cay",
    "n_dung_duoc_co_ghi_chu",
    "n_khong_nen_dung",
    "n_chua_du_thong_tin",
    "pct_tin_cay",
    "pct_dung_duoc_co_ghi_chu",
    "pct_khong_nen_dung",
    "pct_chua_du_thong_tin",
    "n_can_kiem_tra",
    "pct_can_kiem_tra",
    "signals_checked",
    "data_version",
]


def compute_data_version(path: Path) -> str:
    """Return the first 12 hex characters of the SHA-256 digest of ``path``."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()[:12]


def _has_flag_token(series: pd.Series, pattern: str) -> pd.Series:
    return series.fillna("").astype(str).str.contains(pattern, regex=True)


def select_primary_metric_rows(df: pd.DataFrame) -> pd.DataFrame:
    """Filter out component metrics (TR_*, 2W_*) and keep one primary metric per city."""
    metric_str = df["metric_type"].fillna("").astype(str)
    base = df[~metric_str.str.match(r"^(TR|2W)_")].copy()
    if base.empty:
        return pd.DataFrame(columns=df.columns)

    city_metric_map: dict[str, str] = {}
    for city, grp in base.groupby("city", sort=True):
        available = set(grp["metric_type"].dropna().astype(str).unique())
        chosen = next(
            (m for m in METRIC_PRIORITY if m in available),
            sorted(available)[0],
        )
        city_metric_map[str(city)] = chosen

    return base[base["metric_type"].astype(str) == base["city"].astype(str).map(city_metric_map)].copy()


def _compute_yoy_scores(
    pm: pd.DataFrame,
    z_threshold: float,
    scale_floor: float,
    min_group_n: int,
) -> pd.DataFrame:
    """Compute YoY log10 change and robust DIRECT_REF z-scores per (city, location_id, year)."""
    flags_pm = pm["quality_flags"].fillna("").astype(str)
    values = pd.to_numeric(pm["value"], errors="coerce")

    chain_mask = (
        (pm["location_id_kind"] == "source_id")
        & (pm["data_kind"] != "modelled")
        & ~flags_pm.str.contains(r"not_for_trend|id_not_stable_across_years", regex=True)
        & ~flags_pm.str.contains(r"duplicate_key", regex=True)
        & values.between(VALUE_MIN, VALUE_MAX)
    )
    chain_df = (
        pm[chain_mask]
        .assign(value=values[chain_mask])
        .drop_duplicates(subset=["city", "location_id", "direction", "year"])
        .sort_values(["city", "location_id", "direction", "year"])
        .copy()
    )
    if chain_df.empty:
        return pd.DataFrame(
            columns=[
                "city",
                "location_id",
                "year",
                "yoy_log_change",
                "city_median_log_change",
                "yoy_robust_z",
            ]
        )

    chain_df["prev_year"] = chain_df.groupby(["city", "location_id", "direction"])["year"].shift(1)
    chain_df["prev_value"] = chain_df.groupby(["city", "location_id", "direction"])["value"].shift(1)

    pairs = chain_df[chain_df["year"] - chain_df["prev_year"] == 1].copy()
    if pairs.empty:
        return pd.DataFrame(
            columns=[
                "city",
                "location_id",
                "year",
                "yoy_log_change",
                "city_median_log_change",
                "yoy_robust_z",
            ]
        )

    pairs["dlog10"] = np.log10(pairs["value"]) - np.log10(pairs["prev_value"])
    pairs["pair_label"] = (
        pairs["prev_year"].astype(int).astype(str) + "-" + pairs["year"].astype(int).astype(str)
    )
    pairs["is_direct"] = (pairs["data_kind"] == "observed") & ~_has_flag_token(
        pairs["quality_flags"],
        r"carried_forward|derived_from_neighbour|single_day_count_expanded",
    )

    ref_stats: dict[tuple[str, str], tuple[float, float]] = {}
    for (city, pair_label), grp in pairs.groupby(["city", "pair_label"]):
        if len(grp) < min_group_n:
            continue
        direct_grp = grp[grp["is_direct"]]
        ref = direct_grp if len(direct_grp) >= min_group_n else grp
        med = float(ref["dlog10"].median())
        mad = float(np.median(np.abs(ref["dlog10"] - med)))
        scale = max(MAD_TO_SIGMA * mad, scale_floor)
        ref_stats[(str(city), str(pair_label))] = (med, scale)

    if not ref_stats:
        return pd.DataFrame(
            columns=[
                "city",
                "location_id",
                "year",
                "yoy_log_change",
                "city_median_log_change",
                "yoy_robust_z",
            ]
        )

    keys = list(zip(pairs["city"].astype(str), pairs["pair_label"]))
    meds = np.array([ref_stats[k][0] if k in ref_stats else np.nan for k in keys], dtype=float)
    scales = np.array([ref_stats[k][1] if k in ref_stats else np.nan for k in keys], dtype=float)
    valid = np.isfinite(scales) & (scales > 0)

    pairs["city_median_log_change"] = meds
    pairs["yoy_robust_z"] = np.where(valid, (pairs["dlog10"] - meds) / scales, np.nan)
    pairs["yoy_log_change"] = np.where(valid, pairs["dlog10"], np.nan)

    scored = pairs[pairs["yoy_robust_z"].notna()].copy()
    if scored.empty:
        return pd.DataFrame(
            columns=[
                "city",
                "location_id",
                "year",
                "yoy_log_change",
                "city_median_log_change",
                "yoy_robust_z",
            ]
        )

    scored["abs_z"] = scored["yoy_robust_z"].abs()
    scored["dir_str"] = scored["direction"].fillna("").astype(str)
    scored = scored.sort_values(
        ["city", "location_id", "year", "abs_z", "dir_str"],
        ascending=[True, True, True, False, True],
    )
    collapsed = scored.drop_duplicates(subset=["city", "location_id", "year"], keep="first")
    return collapsed[
        [
            "city",
            "location_id",
            "year",
            "yoy_log_change",
            "city_median_log_change",
            "yoy_robust_z",
        ]
    ].copy()


def _has_consecutive_true(years: list[int], flags: list[bool]) -> bool:
    flagged_years = sorted({y for y, flg in zip(years, flags) if flg})
    return any((flagged_years[i + 1] - flagged_years[i] == 1) for i in range(len(flagged_years) - 1))


def _format_signal_detail(
    sig: str,
    months_val: float | int | None,
    z_val: float | None,
) -> str:
    label = SIGNAL_LABELS_VI[sig]
    if sig == "thieu_do_phu" and months_val is not None and pd.notna(months_val):
        return f"{label} ({int(months_val)}/12 tháng)"
    if sig == "lech_nam_truoc" and z_val is not None and pd.notna(z_val):
        return f"{label} (z={float(z_val):.2f})"
    return label


def _build_reason_sentence(
    verdict: str,
    flagged_signals: list[str],
    months_val: float | int | None,
    z_val: float | None,
    thieu_do_phu_chk: bool,
    lech_nam_truoc_chk: bool,
    is_modelled: bool,
    inspect_triggers: list[str],
    recent_years: int,
) -> str:
    signal_notes = ", ".join(
        _format_signal_detail(s, months_val, z_val) for s in flagged_signals
    )

    if verdict == "khong_nen_dung":
        base = f"Không nên dùng do có dấu hiệu nghiêm trọng: {signal_notes}."
    elif verdict == "dung_duoc_co_ghi_chu":
        base = f"Dùng được có ghi chú do có dấu hiệu: {signal_notes}."
    elif verdict == "tin_cay":
        if thieu_do_phu_chk and lech_nam_truoc_chk:
            base = "Tin cậy: đạt đủ độ phủ và biến động năm-qua-năm bình thường."
        elif thieu_do_phu_chk:
            base = "Tin cậy: đạt đủ độ phủ năm và không có dấu hiệu bất thường."
        else:
            base = "Tin cậy: biến động năm-qua-năm bình thường và không có dấu hiệu bất thường."
    else:
        if is_modelled:
            base = "Chưa đủ thông tin: dữ liệu mô hình hóa (không đo trực tiếp tại trạm)."
        else:
            base = "Chưa đủ thông tin: thiếu cả thông tin độ phủ lẫn chuỗi năm liên tiếp để đối chiếu."

    if inspect_triggers:
        trig_text = "; ".join(inspect_triggers)
        return f"{base} Cần kiểm tra trong {recent_years} năm gần nhất ({trig_text})."
    return base


def review_stations(
    df: pd.DataFrame,
    data_version: str = "unknown",
    z_threshold: float = DEFAULT_Z_THRESHOLD,
    scale_floor: float = DEFAULT_SCALE_FLOOR,
    min_group_n: int = DEFAULT_MIN_GROUP_N,
    recent_years: int = DEFAULT_RECENT_YEARS,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute F5 ``station_review`` and ``city_review`` DataFrames from ``traffic_clean``."""
    pm = select_primary_metric_rows(df)
    if pm.empty:
        return (
            pd.DataFrame(columns=STATION_REVIEW_COLUMNS),
            pd.DataFrame(columns=CITY_REVIEW_COLUMNS),
        )

    pm["year"] = pd.to_numeric(pm["year"], errors="coerce").astype(int)
    pm["value_num"] = pd.to_numeric(pm["value"], errors="coerce")
    pm["months_covered_num"] = pd.to_numeric(pm["months_covered"], errors="coerce")
    n_valid = pd.to_numeric(pm["n_valid_days"], errors="coerce")
    n_expected = pd.to_numeric(pm["n_expected_days"], errors="coerce").replace(0, np.nan)
    cov_known = pm["coverage_known"].fillna(False).astype(bool)
    pm["coverage_ratio_row"] = np.where(cov_known, n_valid / n_expected, np.nan)

    pm["sig_thieu_do_phu_chk"] = cov_known
    pm["sig_thieu_do_phu_flg"] = cov_known & (
        (pm["months_covered_num"].notna() & (pm["months_covered_num"] < MIN_MONTHS_COVERED))
        | _has_flag_token(pm["quality_flags"], r"partial_year_jan_nov")
    )
    pm["sig_khong_do_truc_tiep_chk"] = True
    pm["sig_khong_do_truc_tiep_flg"] = (pm["data_kind"] != "observed") | _has_flag_token(
        pm["quality_flags"],
        r"single_day_count_expanded|carried_forward|derived_from_neighbour",
    )
    pm["sig_doi_vi_tri_flg"] = _has_flag_token(pm["quality_flags"], r"station_moved")
    pm["sig_nhieu_vi_tri_chk"] = pm["location_id_kind"] == "source_id"
    pm["sig_nhieu_vi_tri_flg"] = _has_flag_token(pm["quality_flags"], r"multi_geometry_id")
    pm["sig_gia_tri_bat_thuong_chk"] = True
    pm["sig_gia_tri_bat_thuong_flg"] = ~pm["value_num"].between(VALUE_MIN, VALUE_MAX) | _has_flag_token(
        pm["quality_flags"],
        r"duplicate_key",
    )
    pm["is_modelled_row"] = pm["data_kind"] == "modelled"
    pm["is_unstable_row"] = _has_flag_token(
        pm["quality_flags"],
        r"not_for_trend|id_not_stable_across_years",
    )

    sy = pm.groupby(["city", "location_id", "year"], as_index=False, dropna=False).agg(
        metric_type=("metric_type", "first"),
        lon=("lon", "first"),
        lat=("lat", "first"),
        osm_type=("osm_type", "first"),
        location_id_kind=("location_id_kind", "first"),
        is_modelled=("is_modelled_row", "any"),
        city_has_unstable=("is_unstable_row", "any"),
        months_covered=("months_covered_num", "min"),
        coverage_ratio=("coverage_ratio_row", "min"),
        thieu_do_phu_chk=("sig_thieu_do_phu_chk", "any"),
        thieu_do_phu_flg=("sig_thieu_do_phu_flg", "any"),
        khong_do_truc_tiep_chk=("sig_khong_do_truc_tiep_chk", "any"),
        khong_do_truc_tiep_flg=("sig_khong_do_truc_tiep_flg", "any"),
        doi_vi_tri_flg=("sig_doi_vi_tri_flg", "any"),
        nhieu_vi_tri_chk=("sig_nhieu_vi_tri_chk", "any"),
        nhieu_vi_tri_flg=("sig_nhieu_vi_tri_flg", "any"),
        gia_tri_bat_thuong_chk=("sig_gia_tri_bat_thuong_chk", "any"),
        gia_tri_bat_thuong_flg=("sig_gia_tri_bat_thuong_flg", "any"),
    )

    city_meta = sy.groupby("city").agg(
        city_n_years=("year", "nunique"),
        city_unstable=("city_has_unstable", "any"),
    ).to_dict("index")
    city_years_sorted: dict[str, list[int]] = {
        str(city): sorted(int(y) for y in grp["year"].unique())
        for city, grp in sy.groupby("city")
    }
    city_years_set = {city: set(yrs) for city, yrs in city_years_sorted.items()}
    station_years_set = set(zip(sy["city"].astype(str), sy["location_id"].astype(str), sy["year"].astype(int)))

    sy["doi_vi_tri_chk"] = [
        (
            (lk == "source_id")
            and (city_meta[c]["city_n_years"] >= 2)
            and (not city_meta[c]["city_unstable"])
            and (not mdl)
        )
        or bool(flg)
        for c, lk, mdl, flg in zip(
            sy["city"], sy["location_id_kind"], sy["is_modelled"], sy["doi_vi_tri_flg"]
        )
    ]

    yoy_df = _compute_yoy_scores(
        pm,
        z_threshold=z_threshold,
        scale_floor=scale_floor,
        min_group_n=min_group_n,
    )
    sy = sy.merge(yoy_df, on=["city", "location_id", "year"], how="left")
    sy["lech_nam_truoc_chk"] = sy["yoy_robust_z"].notna()
    sy["lech_nam_truoc_flg"] = sy["lech_nam_truoc_chk"] & (sy["yoy_robust_z"].abs() >= z_threshold)

    xuat_chk: list[bool] = []
    xuat_flg: list[bool] = []
    for c, lid, yr, lk, mdl in zip(
        sy["city"], sy["location_id"], sy["year"], sy["location_id_kind"], sy["is_modelled"]
    ):
        c_str = str(c)
        yr_int = int(yr)
        meta = city_meta[c]
        yrs = city_years_set[c_str]
        eligible = (
            (lk == "source_id")
            and (meta["city_n_years"] >= 2)
            and (not meta["city_unstable"])
            and (not mdl)
        )
        has_prev = (yr_int - 1) in yrs
        has_next = (yr_int + 1) in yrs
        if eligible and (has_prev or has_next):
            xuat_chk.append(True)
            miss_prev = has_prev and ((c_str, str(lid), yr_int - 1) not in station_years_set)
            miss_next = has_next and ((c_str, str(lid), yr_int + 1) not in station_years_set)
            xuat_flg.append(bool(miss_prev or miss_next))
        else:
            xuat_chk.append(False)
            xuat_flg.append(False)
    sy["xuat_hien_bien_mat_chk"] = xuat_chk
    sy["xuat_hien_bien_mat_flg"] = xuat_flg

    bad_mask = sy["thieu_do_phu_flg"] | sy["nhieu_vi_tri_flg"] | sy["gia_tri_bat_thuong_flg"]
    modelled_mask = (~bad_mask) & sy["is_modelled"]
    note_mask = (~bad_mask) & (~modelled_mask) & (
        sy["lech_nam_truoc_flg"]
        | sy["khong_do_truc_tiep_flg"]
        | sy["doi_vi_tri_flg"]
        | sy["xuat_hien_bien_mat_flg"]
    )
    trust_mask = (
        (~bad_mask)
        & (~modelled_mask)
        & (~note_mask)
        & (sy["thieu_do_phu_chk"] | sy["lech_nam_truoc_chk"])
    )
    sy["muc_tin_cay"] = np.select(
        [bad_mask, modelled_mask, note_mask, trust_mask],
        ["khong_nen_dung", "chua_du_thong_tin", "dung_duoc_co_ghi_chu", "tin_cay"],
        default="chua_du_thong_tin",
    )

    # Precompute causal city windows: last `recent_years` city years up to and including `yr`.
    city_year_window: dict[tuple[str, int], set[int]] = {}
    for c_str, yrs_sorted in city_years_sorted.items():
        for idx, yr_int in enumerate(yrs_sorted):
            start = max(0, idx - recent_years + 1)
            city_year_window[(c_str, yr_int)] = set(yrs_sorted[start : idx + 1])

    sy = sy.sort_values(["city", "location_id", "year"]).reset_index(drop=True)
    n_rows = len(sy)
    can_kt = np.zeros(n_rows, dtype=bool)
    triggers_by_idx: list[list[str]] = [[] for _ in range(n_rows)]

    yrs_arr = sy["year"].to_numpy(dtype=int)
    lech_arr = sy["lech_nam_truoc_flg"].to_numpy(dtype=bool)
    cov_arr = sy["thieu_do_phu_flg"].to_numpy(dtype=bool)
    bad_arr = bad_mask.reindex(sy.index).to_numpy(dtype=bool)

    for _, grp in sy.groupby(["city", "location_id"], sort=False):
        idxs = grp.index.to_numpy()
        c_str = str(grp["city"].iloc[0])
        st_years = yrs_arr[idxs]
        st_lech = lech_arr[idxs]
        st_cov = cov_arr[idxs]
        st_bad = bad_arr[idxs]

        for pos, row_idx in enumerate(idxs):
            win = city_year_window[(c_str, int(st_years[pos]))]
            in_win = [i for i in range(pos + 1) if int(st_years[i]) in win]
            if not in_win:
                continue
            w_years = [int(st_years[i]) for i in in_win]
            n_lech_win = sum(bool(st_lech[i]) for i in in_win)
            consec_cov = _has_consecutive_true(w_years, [bool(st_cov[i]) for i in in_win])
            consec_bad = _has_consecutive_true(w_years, [bool(st_bad[i]) for i in in_win])

            trig: list[str] = []
            if n_lech_win >= 2:
                trig.append(f"lech_nam_truoc {n_lech_win} năm")
            if consec_cov:
                trig.append("thieu_do_phu 2 năm liền")
            if consec_bad and not consec_cov:
                trig.append("khong_nen_dung 2 năm liền")
            if trig:
                can_kt[row_idx] = True
                triggers_by_idx[row_idx] = trig

    sy["can_kiem_tra"] = can_kt

    flg_cols = [sy[f"{s}_flg"].to_numpy(dtype=bool).tolist() for s in SIGNALS]
    chk_cols = [sy[f"{s}_chk"].to_numpy(dtype=bool).tolist() for s in SIGNALS]
    verdicts = sy["muc_tin_cay"].tolist()
    months_vals = sy["months_covered"].tolist()
    z_vals = sy["yoy_robust_z"].tolist()
    cov_chks = chk_cols[0]
    yoy_chks = chk_cols[4]
    mdl_flags = sy["is_modelled"].to_numpy(dtype=bool).tolist()

    signals_out: list[str] = []
    checked_out: list[str] = []
    reasons_out: list[str] = []
    for i in range(n_rows):
        flagged_list = [SIGNALS[k] for k in range(len(SIGNALS)) if flg_cols[k][i]]
        checked_list = [SIGNALS[k] for k in range(len(SIGNALS)) if chk_cols[k][i]]
        signals_out.append(";".join(flagged_list))
        checked_out.append(";".join(checked_list))
        reasons_out.append(
            _build_reason_sentence(
                verdict=verdicts[i],
                flagged_signals=flagged_list,
                months_val=months_vals[i],
                z_val=z_vals[i],
                thieu_do_phu_chk=cov_chks[i],
                lech_nam_truoc_chk=yoy_chks[i],
                is_modelled=mdl_flags[i],
                inspect_triggers=triggers_by_idx[i],
                recent_years=recent_years,
            )
        )

    sy["signals"] = signals_out
    sy["signals_checked"] = checked_out
    sy["ly_do"] = reasons_out

    sy["months_covered"] = sy["months_covered"].round().astype("Int64")
    sy["coverage_ratio"] = sy["coverage_ratio"].round(4)
    sy["yoy_log_change"] = sy["yoy_log_change"].round(6)
    sy["city_median_log_change"] = sy["city_median_log_change"].round(6)
    sy["yoy_robust_z"] = sy["yoy_robust_z"].round(4)
    sy["data_version"] = data_version

    station_review = (
        sy[STATION_REVIEW_COLUMNS]
        .sort_values(["city", "year", "location_id"])
        .reset_index(drop=True)
    )

    city_rows: list[dict[str, Any]] = []
    for (city, yr), grp in sy.groupby(["city", "year"], sort=True):
        n_st = int(len(grp))
        counts = grp["muc_tin_cay"].value_counts().to_dict()
        n_kt = int(grp["can_kiem_tra"].sum())
        checked_city = ";".join(s for s in SIGNALS if bool(grp[f"{s}_chk"].any()))
        row_dict: dict[str, Any] = {
            "city": str(city),
            "year": int(yr),
            "metric_type": str(grp["metric_type"].iloc[0]),
            "n_stations": n_st,
        }
        for lvl in TRUST_LEVELS:
            cnt = int(counts.get(lvl, 0))
            row_dict[f"n_{lvl}"] = cnt
        for lvl in TRUST_LEVELS:
            cnt = row_dict[f"n_{lvl}"]
            row_dict[f"pct_{lvl}"] = round(cnt / n_st * 100.0, 2) if n_st else 0.0
        row_dict["n_can_kiem_tra"] = n_kt
        row_dict["pct_can_kiem_tra"] = round(n_kt / n_st * 100.0, 2) if n_st else 0.0
        row_dict["signals_checked"] = checked_city
        row_dict["data_version"] = data_version
        city_rows.append(row_dict)

    city_review = pd.DataFrame(city_rows, columns=CITY_REVIEW_COLUMNS)
    return station_review, city_review


def build_thresholds_payload(
    data_version: str,
    z_threshold: float,
    scale_floor: float,
    min_group_n: int,
    recent_years: int,
) -> dict[str, Any]:
    """Build the locked ``thresholds.json`` payload."""
    return {
        "data_version": data_version,
        "z_threshold": float(z_threshold),
        "mad_to_sigma": MAD_TO_SIGMA,
        "scale_floor": float(scale_floor),
        "reference_mode": "DIRECT_REF",
        "min_group_n": int(min_group_n),
        "min_months_covered": MIN_MONTHS_COVERED,
        "value_range": [VALUE_MIN, VALUE_MAX],
        "recent_years_window": int(recent_years),
        "inspection_min_yoy_flags": 2,
        "inspection_consecutive_years": 2,
        "signals_delimiter": ";",
        "signals": list(SIGNALS),
        "rationale": {
            "z_threshold": "Ngưỡng chuẩn cho điểm z bền dựa trên MAD (Iglewicz & Hoaglin, 1993), chốt ở F5 M1.",
            "reference_mode": "Tính trung vị và MAD trên trạm đo trực tiếp (khi n >= 10) để tránh bị kéo lệch bởi dòng suy diễn.",
            "scale_floor": "Sàn mẫu số 0.013 trên log10 (~0.03 trên ln trong healthStats.ts) để chống sập MAD.",
            "min_months_covered": "Theo quy tắc độ phủ tối thiểu 9/12 tháng trong DATA_DICTIONARY.md.",
        },
    }


def run_station_review(
    input_path: Path,
    output_dir: Path,
    z_threshold: float = DEFAULT_Z_THRESHOLD,
    scale_floor: float = DEFAULT_SCALE_FLOOR,
    min_group_n: int = DEFAULT_MIN_GROUP_N,
    recent_years: int = DEFAULT_RECENT_YEARS,
) -> int:
    """Read ``input_path``, compute F5 review tables, and write outputs to ``output_dir``."""
    if not input_path.is_file():
        print(f"Input file not found: {input_path}", file=sys.stderr)
        return EXIT_ERROR

    clean = pd.read_parquet(input_path)
    missing_cols = [col for col in REQUIRED_COLUMNS if col not in clean.columns]
    if missing_cols:
        print(f"Missing required columns in {input_path}: {missing_cols}", file=sys.stderr)
        return EXIT_ERROR

    if clean.empty:
        print("Input parquet has 0 rows; skipping station_review")
        return EXIT_SKIP

    data_version = compute_data_version(input_path)
    station_review, city_review = review_stations(
        clean,
        data_version=data_version,
        z_threshold=z_threshold,
        scale_floor=scale_floor,
        min_group_n=min_group_n,
        recent_years=recent_years,
    )
    if station_review.empty:
        print("No primary-metric rows available for station_review; skipping")
        return EXIT_SKIP

    output_dir.mkdir(parents=True, exist_ok=True)
    station_path = output_dir / "station_review.parquet"
    city_path = output_dir / "city_review.csv"
    thresholds_path = output_dir / "thresholds.json"

    station_review.to_parquet(station_path, index=False)
    city_review.to_csv(city_path, index=False, encoding="utf-8")
    thresholds_payload = build_thresholds_payload(
        data_version=data_version,
        z_threshold=z_threshold,
        scale_floor=scale_floor,
        min_group_n=min_group_n,
        recent_years=recent_years,
    )
    with thresholds_path.open("w", encoding="utf-8") as fh:
        json.dump(thresholds_payload, fh, ensure_ascii=False, indent=2, allow_nan=False)

    print(
        f"Station review written to {output_dir} "
        f"(data_version={data_version}, stations={len(station_review)}, city_years={len(city_review)})"
    )
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for ``python -m assets.station_review``."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Path to traffic_clean.parquet")
    parser.add_argument("--output", type=Path, required=True, help="Output directory for F5 artifacts")
    parser.add_argument("--z-threshold", type=float, default=DEFAULT_Z_THRESHOLD, help="Robust z threshold (default: 3.5)")
    parser.add_argument("--scale-floor", type=float, default=DEFAULT_SCALE_FLOOR, help="MAD scale floor on log10 (default: 0.013)")
    parser.add_argument("--min-group-n", type=int, default=DEFAULT_MIN_GROUP_N, help="Minimum YoY pairs per city-year-pair (default: 10)")
    parser.add_argument("--recent-years", type=int, default=DEFAULT_RECENT_YEARS, help="Recent years window for can_kiem_tra (default: 3)")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="Reserved seed flag for pipeline consistency (default: 42)")
    args = parser.parse_args(argv)

    try:
        return run_station_review(
            input_path=args.input,
            output_dir=args.output,
            z_threshold=args.z_threshold,
            scale_floor=args.scale_floor,
            min_group_n=args.min_group_n,
            recent_years=args.recent_years,
        )
    except Exception as exc:
        print(f"station_review failed: {exc}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
