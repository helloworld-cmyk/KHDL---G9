"""F5 M3 evaluation script (HU-2.3).

Evaluates ``assets.station_review`` strictly according to the locked
``outputs/quality/PREREG_F5.md`` protocol and writes:
- ``outputs/quality/danh_gia.csv``
- ``outputs/quality/mau_30_tham_dinh.csv`` (without fabricated human labels)
- ``outputs/quality/figures/04_danh_gia_m3.png``

Run from the repository root::

    python outputs/quality/evaluate_f5_m3.py --input harmonized_traffic_data/traffic_clean.parquet --output outputs/quality
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import cohen_kappa_score, mean_absolute_error
from sklearn.model_selection import GroupShuffleSplit
from threadpoolctl import threadpool_limits

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from assets.station_review import (
    compute_data_version,
    review_stations,
    select_primary_metric_rows,
)
from assets.train_traffic_model import (
    FEATURES,
    _location_keys,
    calculate_metrics,
    load_training_data,
    make_pipeline,
)

DEFAULT_SEED = 42
FAULT_MULTIPLIERS = (0.5, 0.7, 1.5, 2.0)
N_FAULT_SAMPLE = 500
MAX_GROUP_INJECT_SHARE = 0.05
COVID_PAIRS = ("2019-2020", "2020-2021")
N_BOOT = 1000
VALID_REVIEW_LABELS = ("hop_ly", "khong_hop_ly")

DANH_GIA_COLUMNS = [
    "nhom_danh_gia",
    "ten_chi_so",
    "tham_so",
    "n_mau",
    "gia_tri",
    "don_vi",
    "nguong_prereg",
    "dat_nguong",
    "ghi_chu",
    "data_version",
]

SAMPLE_COLUMNS = [
    "sample_id",
    "stratum",
    "city",
    "location_id",
    "year",
    "metric_type",
    "value_year",
    "prev_year",
    "value_prev_year",
    "value_history",
    "yoy_log_change",
    "city_median_log_change",
    "yoy_robust_z",
    "months_covered",
    "coverage_ratio",
    "quality_flags",
    "signals",
    "muc_tin_cay",
    "can_kiem_tra",
    "ly_do",
    "osm_map_url",
    "nguoi_xem_1",
    "ghi_chu_1",
    "nguoi_xem_2",
    "ghi_chu_2",
]


def _has_signal(st_df: pd.DataFrame, signal: str) -> pd.Series:
    return st_df["signals"].fillna("").str.contains(rf"(?:^|;){signal}(?:;|$)", regex=True)


def _sample_fault_targets(
    df: pd.DataFrame,
    base_st: pd.DataFrame,
    n_target: int,
    seed: int,
) -> pd.DataFrame:
    """Sample <=500 stratified candidate (city, location_id, year) keys for fault injection."""
    pm = select_primary_metric_rows(df)
    pm_vals = pm.groupby(["city", "location_id", "year"], as_index=False).agg(
        min_val=("value", "min"),
        max_val=("value", "max"),
    )

    scored = base_st[base_st["yoy_robust_z"].notna()].copy()
    scored["pair_label"] = (scored["year"] - 1).astype(str) + "-" + scored["year"].astype(str)
    group_counts = scored.groupby(["city", "pair_label"]).size().rename("group_n").reset_index()

    cand = scored.merge(pm_vals, on=["city", "location_id", "year"], how="inner")
    cand = cand.merge(group_counts, on=["city", "pair_label"], how="left")
    cand = cand[(cand["min_val"] >= 4.0) & (cand["max_val"] <= 100_000.0)].copy()

    rng = np.random.default_rng(seed)

    # Cap each (city, pair_label) to floor(5% * group_n) before city-level sampling
    capped_parts: list[pd.DataFrame] = []
    for (_, _), grp in cand.groupby(["city", "pair_label"], sort=True):
        cap = int(MAX_GROUP_INJECT_SHARE * int(grp["group_n"].iloc[0]))
        if cap <= 0:
            continue
        if len(grp) <= cap:
            capped_parts.append(grp)
        else:
            pick = rng.choice(len(grp), size=cap, replace=False)
            capped_parts.append(grp.iloc[sorted(pick)])

    capped = pd.concat(capped_parts, ignore_index=True)
    if len(capped) <= n_target:
        return capped[["city", "location_id", "year", "pair_label"]].reset_index(drop=True)

    # Stratified proportional allocation by city
    city_counts = capped["city"].value_counts().sort_index()
    total_avail = int(city_counts.sum())
    alloc: dict[str, int] = {}
    remainders: list[tuple[float, str]] = []
    for city, cnt in city_counts.items():
        exact = n_target * cnt / total_avail
        base_take = min(int(cnt), int(np.floor(exact)))
        alloc[city] = base_take
        remainders.append((exact - base_take, city))

    shortfall = n_target - sum(alloc.values())
    remainders.sort(key=lambda x: (-x[0], x[1]))
    for _, city in remainders:
        if shortfall <= 0:
            break
        if alloc[city] < int(city_counts[city]):
            alloc[city] += 1
            shortfall -= 1

    sampled_parts: list[pd.DataFrame] = []
    for city in sorted(alloc):
        k = alloc[city]
        if k <= 0:
            continue
        c_grp = capped[capped["city"] == city].sort_values(["year", "location_id"])
        pick = rng.choice(len(c_grp), size=k, replace=False)
        sampled_parts.append(c_grp.iloc[sorted(pick)])

    sampled = pd.concat(sampled_parts, ignore_index=True)
    return sampled[["city", "location_id", "year", "pair_label"]].reset_index(drop=True)


def run_synthetic_fault_evaluation(
    df: pd.DataFrame,
    base_st: pd.DataFrame,
    data_version: str,
    seed: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Run Method 1 (strictly in-memory fault injection) for x0.5, x0.7, x1.5, x2.0."""
    targets = _sample_fault_targets(df, base_st, n_target=N_FAULT_SAMPLE, seed=seed)
    n_targets = len(targets)
    injected_keys = set(zip(targets["city"], targets["location_id"], targets["year"]))
    next_year_keys = {(c, lid, int(yr) + 1) for c, lid, yr in injected_keys}
    excluded_from_unmod = injected_keys | next_year_keys

    pm_all = select_primary_metric_rows(df)
    pm_index_mask = df.index.isin(pm_all.index)
    row_keys = list(zip(df["city"], df["location_id"], df["year"]))
    target_row_mask = pm_index_mask & pd.Series([k in injected_keys for k in row_keys], index=df.index).to_numpy()

    base_scored = base_st[base_st["yoy_robust_z"].notna()][["city", "location_id", "year"]].copy()
    base_scored["base_lech"] = _has_signal(base_st.loc[base_scored.index], "lech_nam_truoc").to_numpy()

    rows: list[dict[str, Any]] = []
    plot_rows: list[dict[str, Any]] = []

    for mult in FAULT_MULTIPLIERS:
        df_fault = df.copy()
        df_fault.loc[target_row_mask, "value"] = df_fault.loc[target_row_mask, "value"] * mult

        fault_st, _ = review_stations(df_fault, data_version=data_version)
        fault_st["lech_flg"] = _has_signal(fault_st, "lech_nam_truoc")

        st_keys = list(zip(fault_st["city"], fault_st["location_id"], fault_st["year"]))
        inj_mask = pd.Series([k in injected_keys for k in st_keys], index=fault_st.index)
        recall_pct = round(float(fault_st.loc[inj_mask, "lech_flg"].mean() * 100.0), 2)

        unmod_mask = fault_st["yoy_robust_z"].notna() & ~pd.Series(
            [k in excluded_from_unmod for k in st_keys], index=fault_st.index
        )
        unmod_sub = fault_st.loc[unmod_mask, ["city", "location_id", "year", "lech_flg"]].copy()
        unmod_flagged_pct = round(float(unmod_sub["lech_flg"].mean() * 100.0), 2)

        merged_unmod = unmod_sub.merge(
            base_scored, on=["city", "location_id", "year"], how="inner"
        )
        spillover_pct = round(
            float((merged_unmod["lech_flg"] != merged_unmod["base_lech"]).mean() * 100.0),
            4,
        )

        recall_thr = 85.0 if mult in (0.5, 2.0) else 60.0
        recall_pass = recall_pct >= recall_thr
        unmod_pass = unmod_flagged_pct <= 12.0

        param_label = f"x{mult}"
        rows.append(
            {
                "nhom_danh_gia": "1_cai_loi_gia",
                "ten_chi_so": "recall_lech_nam_truoc",
                "tham_so": param_label,
                "n_mau": int(n_targets),
                "gia_tri": recall_pct,
                "don_vi": "%",
                "nguong_prereg": f">= {recall_thr:.0f}%",
                "dat_nguong": "dat" if recall_pass else "khong_dat",
                "ghi_chu": (
                    f"Chạy trên bản sao bộ nhớ (<=5%/cặp năm, seed={seed}); "
                    f"spillover={spillover_pct:.4f}%."
                ),
                "data_version": data_version,
            }
        )
        rows.append(
            {
                "nhom_danh_gia": "1_cai_loi_gia",
                "ten_chi_so": "unmodified_flagged_rate",
                "tham_so": param_label,
                "n_mau": int(len(unmod_sub)),
                "gia_tri": unmod_flagged_pct,
                "don_vi": "%",
                "nguong_prereg": "<= 12%",
                "dat_nguong": "dat" if unmod_pass else "khong_dat",
                "ghi_chu": (
                    f"Tỷ lệ gắn lech_nam_truoc trên các cặp trạm-năm không bị sửa "
                    f"(đã trừ năm t và t+1 của trạm bị cài lỗi); spillover={spillover_pct:.4f}%."
                ),
                "data_version": data_version,
            }
        )
        rows.append(
            {
                "nhom_danh_gia": "1_cai_loi_gia",
                "ten_chi_so": "spillover_rate",
                "tham_so": param_label,
                "n_mau": int(len(merged_unmod)),
                "gia_tri": spillover_pct,
                "don_vi": "%",
                "nguong_prereg": "theo_doi",
                "dat_nguong": "thong_tin",
                "ghi_chu": "Tỷ lệ dòng không sửa bị đổi nhãn lech_nam_truoc so với chạy gốc.",
                "data_version": data_version,
            }
        )
        plot_rows.append(
            {
                "param": param_label,
                "mult": mult,
                "recall_pct": recall_pct,
                "recall_thr": recall_thr,
                "unmod_flagged_pct": unmod_flagged_pct,
            }
        )

    return rows, plot_rows


def run_covid_check(
    base_st: pd.DataFrame,
    output_dir: Path,
    data_version: str,
    seed: int,
) -> tuple[list[dict[str, Any]], pd.DataFrame]:
    """Run Method 2: COVID year-pairs vs normal year-pairs with city cluster bootstrap CI."""
    scored = base_st[base_st["yoy_robust_z"].notna()].copy()
    scored["pair_label"] = (scored["year"] - 1).astype(str) + "-" + scored["year"].astype(str)
    scored["lech_flg"] = _has_signal(scored, "lech_nam_truoc").astype(int)
    scored["is_covid"] = scored["pair_label"].isin(COVID_PAIRS)

    by_pair = (
        scored.groupby(["pair_label", "is_covid"], as_index=False)
        .agg(n_pairs=("lech_flg", "count"), flagged_n=("lech_flg", "sum"))
        .sort_values("pair_label")
    )
    by_pair["flagged_pct"] = (by_pair["flagged_n"] / by_pair["n_pairs"] * 100.0).round(2)

    covid_sub = scored[scored["is_covid"]]
    norm_sub = scored[~scored["is_covid"]]
    rate_covid = float(covid_sub["lech_flg"].mean() * 100.0)
    rate_normal = float(norm_sub["lech_flg"].mean() * 100.0)
    diff_pp = rate_covid - rate_normal

    # Cluster bootstrap by city (1,000 draws)
    city_stats = scored.groupby("city").apply(
        lambda g: pd.Series(
            {
                "cov_n": int(g["is_covid"].sum()),
                "cov_flg": int(g.loc[g["is_covid"], "lech_flg"].sum()),
                "nor_n": int((~g["is_covid"]).sum()),
                "nor_flg": int(g.loc[~g["is_covid"], "lech_flg"].sum()),
            }
        ),
        include_groups=False,
    )
    cov_n_arr = city_stats["cov_n"].to_numpy(dtype=float)
    cov_f_arr = city_stats["cov_flg"].to_numpy(dtype=float)
    nor_n_arr = city_stats["nor_n"].to_numpy(dtype=float)
    nor_f_arr = city_stats["nor_flg"].to_numpy(dtype=float)
    n_cities = len(city_stats)

    rng = np.random.default_rng(seed)
    boot_diffs = np.empty(N_BOOT, dtype=float)
    for b in range(N_BOOT):
        idx = rng.integers(0, n_cities, size=n_cities)
        cn = cov_n_arr[idx].sum()
        nn = nor_n_arr[idx].sum()
        if cn == 0 or nn == 0:
            boot_diffs[b] = np.nan
        else:
            boot_diffs[b] = (cov_f_arr[idx].sum() / cn - nor_f_arr[idx].sum() / nn) * 100.0
    valid_boots = boot_diffs[~np.isnan(boot_diffs)]
    ci_low, ci_high = np.percentile(valid_boots, [2.5, 97.5])

    d2_path = output_dir.parent / "context" / "covid_stringency.csv"
    d2_note = (
        f"Có file D2 tại {d2_path.name}."
        if d2_path.is_file()
        else "D2 chua co (outputs/context/covid_stringency.csv chưa có trên nhánh)."
    )

    rows: list[dict[str, Any]] = []
    for _, prow in by_pair.iterrows():
        pl = str(prow["pair_label"])
        is_c = bool(prow["is_covid"])
        rows.append(
            {
                "nhom_danh_gia": "2_nam_covid",
                "ten_chi_so": "ty_le_lech_cap_nam",
                "tham_so": f"{pl} ({'COVID' if is_c else 'thuong'})",
                "n_mau": int(prow["n_pairs"]),
                "gia_tri": float(prow["flagged_pct"]),
                "don_vi": "%",
                "nguong_prereg": "theo_doi",
                "dat_nguong": "thong_tin",
                "ghi_chu": f"Số cặp bị gắn: {int(prow['flagged_n'])}/{int(prow['n_pairs'])}.",
                "data_version": data_version,
            }
        )

    rows.append(
        {
            "nhom_danh_gia": "2_nam_covid",
            "ten_chi_so": "ty_le_lech_covid_gop",
            "tham_so": "2019-2020 + 2020-2021",
            "n_mau": int(len(covid_sub)),
            "gia_tri": round(rate_covid, 2),
            "don_vi": "%",
            "nguong_prereg": "so_sanh",
            "dat_nguong": "thong_tin",
            "ghi_chu": f"Gộp 2 cặp năm COVID; năm thường={rate_normal:.2f}% (n={len(norm_sub)}).",
            "data_version": data_version,
        }
    )
    rows.append(
        {
            "nhom_danh_gia": "2_nam_covid",
            "ten_chi_so": "chenh_lech_covid_vs_thuong",
            "tham_so": "rate_covid - rate_normal",
            "n_mau": int(len(scored)),
            "gia_tri": round(diff_pp, 2),
            "don_vi": "diem_phan_tram",
            "nguong_prereg": "<= +3.0 pp",
            "dat_nguong": "dat" if diff_pp <= 3.0 else "khong_dat",
            "ghi_chu": (
                f"CI bootstrap 95% theo {n_cities} thành phố ({N_BOOT} lần): "
                f"[{ci_low:.2f}, {ci_high:.2f}] pp. {d2_note}"
            ),
            "data_version": data_version,
        }
    )
    return rows, by_pair


def _build_station_history_lookup(df: pd.DataFrame) -> dict[tuple[str, str], dict[int, float]]:
    pm = select_primary_metric_rows(df)
    agg = pm.groupby(["city", "location_id", "year"], as_index=False)["value"].median()
    hist: dict[tuple[str, str], dict[int, float]] = {}
    for c, lid, yr, val in zip(agg["city"], agg["location_id"], agg["year"], agg["value"]):
        hist.setdefault((str(c), str(lid)), {})[int(yr)] = round(float(val), 1)
    return hist


def _build_quality_flags_lookup(df: pd.DataFrame) -> dict[tuple[str, str, int], str]:
    pm = select_primary_metric_rows(df)
    res: dict[tuple[str, str, int], str] = {}
    for (c, lid, yr), grp in pm.groupby(["city", "location_id", "year"], sort=False):
        toks = sorted({t for s in grp["quality_flags"].dropna().astype(str) for t in s.split(";") if t})
        res[(str(c), str(lid), int(yr))] = ";".join(toks)
    return res


def _pick_diverse_rows(
    pool: pd.DataFrame,
    n_want: int,
    rng: np.random.Generator,
    already_picked: set[tuple[str, str, int]],
) -> pd.DataFrame:
    if pool.empty or n_want <= 0:
        return pool.iloc[0:0].copy()
    sub = pool[
        ~pd.Series(
            [(c, lid, int(yr)) in already_picked for c, lid, yr in zip(pool["city"], pool["location_id"], pool["year"])],
            index=pool.index,
        )
    ].copy()
    if sub.empty:
        return sub

    sub = sub.sort_values(["city", "year", "location_id"]).reset_index(drop=True)
    # Shuffle deterministically then prioritize city diversity first
    order = rng.permutation(len(sub))
    sub = sub.iloc[order].reset_index(drop=True)

    picked_idx: list[int] = []
    seen_cities: set[str] = set()
    for idx, row in sub.iterrows():
        if row["city"] not in seen_cities:
            picked_idx.append(idx)
            seen_cities.add(str(row["city"]))
            if len(picked_idx) == n_want:
                break
    if len(picked_idx) < n_want:
        for idx in range(len(sub)):
            if idx not in picked_idx:
                picked_idx.append(idx)
                if len(picked_idx) == n_want:
                    break
    chosen = sub.iloc[picked_idx].copy()
    for c, lid, yr in zip(chosen["city"], chosen["location_id"], chosen["year"]):
        already_picked.add((str(c), str(lid), int(yr)))
    return chosen


def generate_30_sample_sheet(
    df: pd.DataFrame,
    base_st: pd.DataFrame,
    out_csv: Path,
    seed: int,
) -> pd.DataFrame:
    """Create a deterministic stratified 30-sample sheet for 2 independent reviewers."""
    rng = np.random.default_rng(seed)
    flagged = base_st[base_st["signals"].fillna("") != ""].copy()
    picked_keys: set[tuple[str, str, int]] = set()
    parts: list[pd.DataFrame] = []

    # Stratum 1: can_kiem_tra (8)
    s1 = _pick_diverse_rows(flagged[flagged["can_kiem_tra"]], 8, rng, picked_keys)
    s1["stratum"] = "can_kiem_tra"
    parts.append(s1)

    # Stratum 2: khong_nen_dung (8), ensuring thieu_do_phu, nhieu_vi_tri, gia_tri_bat_thuong
    bad_pool = flagged[flagged["muc_tin_cay"] == "khong_nen_dung"]
    s2_list = []
    for sig, quota in (("thieu_do_phu", 3), ("nhieu_vi_tri", 3), ("gia_tri_bat_thuong", 2)):
        part = _pick_diverse_rows(bad_pool[_has_signal(bad_pool, sig)], quota, rng, picked_keys)
        s2_list.append(part)
    s2 = pd.concat(s2_list, ignore_index=True)
    if len(s2) < 8:
        topup = _pick_diverse_rows(bad_pool, 8 - len(s2), rng, picked_keys)
        s2 = pd.concat([s2, topup], ignore_index=True)
    s2["stratum"] = "khong_nen_dung"
    parts.append(s2)

    # Stratum 3: lech_nam_truoc (10), balanced positive & negative z spikes
    lech_pool = flagged[_has_signal(flagged, "lech_nam_truoc") & flagged["yoy_robust_z"].notna()]
    s3_pos = _pick_diverse_rows(lech_pool[lech_pool["yoy_robust_z"] > 0], 5, rng, picked_keys)
    s3_neg = _pick_diverse_rows(lech_pool[lech_pool["yoy_robust_z"] < 0], 5, rng, picked_keys)
    s3 = pd.concat([s3_pos, s3_neg], ignore_index=True)
    if len(s3) < 10:
        s3 = pd.concat([s3, _pick_diverse_rows(lech_pool, 10 - len(s3), rng, picked_keys)], ignore_index=True)
    s3["stratum"] = "lech_nam_truoc"
    parts.append(s3)

    # Stratum 4: other note signals (4) covering doi_vi_tri, khong_do_truc_tiep, xuat_hien_bien_mat
    note_pool = flagged[flagged["muc_tin_cay"] == "dung_duoc_co_ghi_chu"]
    s4_list = []
    for sig, quota in (("doi_vi_tri", 2), ("khong_do_truc_tiep", 1), ("xuat_hien_bien_mat", 1)):
        s4_list.append(_pick_diverse_rows(note_pool[_has_signal(note_pool, sig)], quota, rng, picked_keys))
    s4 = pd.concat(s4_list, ignore_index=True)
    if len(s4) < 4:
        s4 = pd.concat([s4, _pick_diverse_rows(note_pool, 4 - len(s4), rng, picked_keys)], ignore_index=True)
    s4["stratum"] = "khac_co_ghi_chu"
    parts.append(s4)

    sample = pd.concat(parts, ignore_index=True)
    if len(sample) < 30:
        sample_topup = _pick_diverse_rows(flagged, 30 - len(sample), rng, picked_keys)
        sample_topup["stratum"] = "bo_sung"
        sample = pd.concat([sample, sample_topup], ignore_index=True)

    hist_lookup = _build_station_history_lookup(df)
    qflag_lookup = _build_quality_flags_lookup(df)

    out_rows: list[dict[str, Any]] = []
    sample = sample.sort_values(["stratum", "city", "location_id", "year"]).reset_index(drop=True)
    for i, row in sample.iterrows():
        c = str(row["city"])
        lid = str(row["location_id"])
        yr = int(row["year"])
        st_hist = hist_lookup.get((c, lid), {})
        val_yr = st_hist.get(yr, np.nan)
        prev_yr = yr - 1 if (yr - 1) in st_hist else pd.NA
        val_prev = st_hist.get(yr - 1, np.nan)
        hist_str = "; ".join(f"{y}:{st_hist[y]:g}" for y in sorted(st_hist))
        lat_v = float(row["lat"]) if pd.notna(row["lat"]) else 0.0
        lon_v = float(row["lon"]) if pd.notna(row["lon"]) else 0.0
        osm_url = f"https://www.openstreetmap.org/?mlat={lat_v:.5f}&mlon={lon_v:.5f}#map=16/{lat_v:.5f}/{lon_v:.5f}"

        out_rows.append(
            {
                "sample_id": f"M{i + 1:02d}",
                "stratum": row["stratum"],
                "city": c,
                "location_id": lid,
                "year": yr,
                "metric_type": row["metric_type"],
                "value_year": val_yr,
                "prev_year": prev_yr,
                "value_prev_year": val_prev,
                "value_history": hist_str,
                "yoy_log_change": row["yoy_log_change"],
                "city_median_log_change": row["city_median_log_change"],
                "yoy_robust_z": row["yoy_robust_z"],
                "months_covered": row["months_covered"],
                "coverage_ratio": row["coverage_ratio"],
                "quality_flags": qflag_lookup.get((c, lid, yr), ""),
                "signals": row["signals"],
                "muc_tin_cay": row["muc_tin_cay"],
                "can_kiem_tra": bool(row["can_kiem_tra"]),
                "ly_do": row["ly_do"],
                "osm_map_url": osm_url,
                "nguoi_xem_1": "",
                "ghi_chu_1": "",
                "nguoi_xem_2": "",
                "ghi_chu_2": "",
            }
        )

    out_df = pd.DataFrame(out_rows, columns=SAMPLE_COLUMNS)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(out_csv, index=False, encoding="utf-8-sig")
    return out_df


def evaluate_manual_review_sheet(
    sample_csv: Path,
    data_version: str,
) -> list[dict[str, Any]]:
    """Evaluate 30-sample manual review sheet if both reviewers have annotated all rows."""
    rev = pd.read_csv(sample_csv, encoding="utf-8-sig", dtype=str)
    n_rows = len(rev)
    r1 = rev["nguoi_xem_1"].fillna("").str.strip().str.lower()
    r2 = rev["nguoi_xem_2"].fillna("").str.strip().str.lower()
    complete = (
        n_rows > 0
        and r1.isin(VALID_REVIEW_LABELS).all()
        and r2.isin(VALID_REVIEW_LABELS).all()
    )

    if not complete:
        n_r1 = int(r1.isin(VALID_REVIEW_LABELS).sum())
        n_r2 = int(r2.isin(VALID_REVIEW_LABELS).sum())
        return [
            {
                "nhom_danh_gia": "3_xem_doc_lap_30_mau",
                "ten_chi_so": "ty_le_hop_ly_trung_binh",
                "tham_so": sample_csv.name,
                "n_mau": n_rows,
                "gia_tri": np.nan,
                "don_vi": "%",
                "nguong_prereg": ">= 70%",
                "dat_nguong": "cho_2_nguoi_cham",
                "ghi_chu": (
                    f"Chưa đủ nhãn 2 người xem độc lập (người 1: {n_r1}/{n_rows}, "
                    f"người 2: {n_r2}/{n_rows}). Điền 'hop_ly' hoặc 'khong_hop_ly' vào {sample_csv.name} rồi chạy lại."
                ),
                "data_version": data_version,
            },
            {
                "nhom_danh_gia": "3_xem_doc_lap_30_mau",
                "ten_chi_so": "muc_dong_thuan_2_nguoi",
                "tham_so": sample_csv.name,
                "n_mau": n_rows,
                "gia_tri": np.nan,
                "don_vi": "%",
                "nguong_prereg": ">= 75% (hoac kappa >= 0.40)",
                "dat_nguong": "cho_2_nguoi_cham",
                "ghi_chu": "Chờ 2 thành viên xem độc lập 30 mẫu trên mau_30_tham_dinh.csv.",
                "data_version": data_version,
            },
        ]

    rate1 = float((r1 == "hop_ly").mean() * 100.0)
    rate2 = float((r2 == "hop_ly").mean() * 100.0)
    rate_avg = (rate1 + rate2) / 2.0
    agree_pct = float((r1 == r2).mean() * 100.0)
    kappa = 1.0 if (r1 == r2).all() else float(cohen_kappa_score(r1, r2, labels=list(VALID_REVIEW_LABELS)))
    passed = (rate_avg >= 70.0) and ((agree_pct >= 75.0) or (kappa >= 0.40))

    return [
        {
            "nhom_danh_gia": "3_xem_doc_lap_30_mau",
            "ten_chi_so": "ty_le_hop_ly_nguoi_1",
            "tham_so": sample_csv.name,
            "n_mau": n_rows,
            "gia_tri": round(rate1, 2),
            "don_vi": "%",
            "nguong_prereg": "theo_doi",
            "dat_nguong": "thong_tin",
            "ghi_chu": "Tỷ lệ đánh giá 'hop_ly' của người xem 1.",
            "data_version": data_version,
        },
        {
            "nhom_danh_gia": "3_xem_doc_lap_30_mau",
            "ten_chi_so": "ty_le_hop_ly_nguoi_2",
            "tham_so": sample_csv.name,
            "n_mau": n_rows,
            "gia_tri": round(rate2, 2),
            "don_vi": "%",
            "nguong_prereg": "theo_doi",
            "dat_nguong": "thong_tin",
            "ghi_chu": "Tỷ lệ đánh giá 'hop_ly' của người xem 2.",
            "data_version": data_version,
        },
        {
            "nhom_danh_gia": "3_xem_doc_lap_30_mau",
            "ten_chi_so": "ty_le_hop_ly_trung_binh",
            "tham_so": sample_csv.name,
            "n_mau": n_rows,
            "gia_tri": round(rate_avg, 2),
            "don_vi": "%",
            "nguong_prereg": ">= 70%",
            "dat_nguong": "dat" if rate_avg >= 70.0 else "khong_dat",
            "ghi_chu": f"Trung bình 2 người xem ({rate1:.1f}% và {rate2:.1f}%).",
            "data_version": data_version,
        },
        {
            "nhom_danh_gia": "3_xem_doc_lap_30_mau",
            "ten_chi_so": "muc_dong_thuan_2_nguoi",
            "tham_so": sample_csv.name,
            "n_mau": n_rows,
            "gia_tri": round(agree_pct, 2),
            "don_vi": "%",
            "nguong_prereg": ">= 75% (hoac kappa >= 0.40)",
            "dat_nguong": "dat" if passed else "khong_dat",
            "ghi_chu": f"Cohen's kappa = {kappa:.4f}.",
            "data_version": data_version,
        },
        {
            "nhom_danh_gia": "3_xem_doc_lap_30_mau",
            "ten_chi_so": "cohen_kappa_2_nguoi",
            "tham_so": sample_csv.name,
            "n_mau": n_rows,
            "gia_tri": round(kappa, 4),
            "don_vi": "kappa",
            "nguong_prereg": ">= 0.40 (hoac dong thuan >= 75%)",
            "dat_nguong": "dat" if passed else "khong_dat",
            "ghi_chu": f"Đồng thuận={agree_pct:.2f}%, hợp lý TB={rate_avg:.2f}%.",
            "data_version": data_version,
        },
    ]


def run_model_retrain_ablation(
    input_path: Path,
    base_st: pd.DataFrame,
    data_version: str,
    seed: int,
) -> list[dict[str, Any]]:
    """Run Method 4: compare pipeline model trained with vs without F5 khong_nen_dung rows."""
    tr_df = load_training_data(input_path)
    keys = _location_keys(tr_df)
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=seed)
    train_idx, test_idx = next(splitter.split(tr_df, groups=keys))
    train_df = tr_df.iloc[train_idx].copy()
    test_df = tr_df.iloc[test_idx].copy()

    bad_sub = base_st[base_st["muc_tin_cay"] == "khong_nen_dung"]
    bad_keys = set(zip(bad_sub["city"].astype(str), bad_sub["location_id"].astype(str), bad_sub["year"].astype(int)))

    train_bad_mask = pd.Series(
        [(c, lid, int(yr)) in bad_keys for c, lid, yr in zip(train_df["city"], train_df["location_id"], train_df["year"])],
        index=train_df.index,
    )
    test_bad_mask = pd.Series(
        [(c, lid, int(yr)) in bad_keys for c, lid, yr in zip(test_df["city"], test_df["location_id"], test_df["year"])],
        index=test_df.index,
    )

    train_clean = train_df.loc[~train_bad_mask].copy()
    test_clean = test_df.loc[~test_bad_mask].copy()

    def _fit_and_eval(fit_df: pd.DataFrame, eval_df: pd.DataFrame) -> dict[str, float]:
        x_tr = fit_df[FEATURES]
        y_tr = np.log10(fit_df["value"].to_numpy())
        x_ev = eval_df[FEATURES]
        y_ev = eval_df["value"].to_numpy()
        pipe = make_pipeline(seed)
        with threadpool_limits(limits=1):
            pipe.fit(x_tr, y_tr)
            tr_log_pred = pipe.predict(x_tr)
            ev_log_pred = pipe.predict(x_ev)
        smear = float(np.mean(10 ** (y_tr - tr_log_pred)))
        m = calculate_metrics(y_ev, ev_log_pred, smear)
        m["mae_log10"] = float(mean_absolute_error(np.log10(y_ev), ev_log_pred))
        return m

    m_base = _fit_and_eval(train_df, test_clean)
    m_f5 = _fit_and_eval(train_clean, test_clean)

    delta_mae = m_f5["mae_vehicles_per_day"] - m_base["mae_vehicles_per_day"]
    delta_log10 = m_f5["mae_log10"] - m_base["mae_log10"]
    n_train_drop = int(train_bad_mask.sum())
    n_test_drop = int(test_bad_mask.sum())
    n_eval = int(len(test_clean))

    return [
        {
            "nhom_danh_gia": "4_train_lai_bo_khong_nen_dung",
            "ten_chi_so": "mae_goc_tren_test_sach",
            "tham_so": f"train={len(train_df)}",
            "n_mau": n_eval,
            "gia_tri": round(m_base["mae_vehicles_per_day"], 2),
            "don_vi": "xe/ngay",
            "nguong_prereg": "tham_chieu",
            "dat_nguong": "thong_tin",
            "ghi_chu": (
                f"MAE log10={m_base['mae_log10']:.4f}, R2_log10={m_base['r2_log10_scale']:.4f}; "
                f"test sạch bỏ {n_test_drop}/{len(test_df)} dòng khong_nen_dung."
            ),
            "data_version": data_version,
        },
        {
            "nhom_danh_gia": "4_train_lai_bo_khong_nen_dung",
            "ten_chi_so": "mae_bo_khong_nen_dung",
            "tham_so": f"train={len(train_clean)} (-{n_train_drop})",
            "n_mau": n_eval,
            "gia_tri": round(m_f5["mae_vehicles_per_day"], 2),
            "don_vi": "xe/ngay",
            "nguong_prereg": "so_voi_mae_goc",
            "dat_nguong": "thong_tin",
            "ghi_chu": (
                f"MAE log10={m_f5['mae_log10']:.4f}, R2_log10={m_f5['r2_log10_scale']:.4f}; "
                f"chạy độc lập trong bộ nhớ (không sửa outputs/ml/)."
            ),
            "data_version": data_version,
        },
        {
            "nhom_danh_gia": "4_train_lai_bo_khong_nen_dung",
            "ten_chi_so": "chenh_lech_mae_xe_ngay",
            "tham_so": "mae_f5 - mae_goc",
            "n_mau": n_eval,
            "gia_tri": round(delta_mae, 2),
            "don_vi": "xe/ngay",
            "nguong_prereg": "< 0 la cai thien",
            "dat_nguong": "thong_tin",
            "ghi_chu": (
                f"Chênh lệch MAE log10 = {delta_log10:+.5f}; nhóm AI (Mai) dựa vào kết quả này "
                "để quyết định có lọc khong_nen_dung khi train hay không."
            ),
            "data_version": data_version,
        },
    ]


def plot_m3_evaluation(
    fault_plot_rows: list[dict[str, Any]],
    by_pair: pd.DataFrame,
    fig_path: Path,
    data_version: str,
) -> None:
    """Create 2-panel M3 summary chart."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 5.6))

    # Panel A: Synthetic fault recall & unmodified flagged rate
    labels = [r["param"] for r in fault_plot_rows]
    recalls = [r["recall_pct"] for r in fault_plot_rows]
    unmods = [r["unmod_flagged_pct"] for r in fault_plot_rows]
    x = np.arange(len(labels))

    bars = ax1.bar(x - 0.16, recalls, width=0.32, color="#2b8cbe", edgecolor="#222222", label="Recall bắt lỗi giả (%)")
    bars_u = ax1.bar(x + 0.16, unmods, width=0.32, color="#fc8d59", edgecolor="#222222", label="Tỷ lệ gắn trên dòng không sửa (%)")
    for b in bars:
        ax1.text(b.get_x() + b.get_width() / 2, b.get_height() + 1.2, f"{b.get_height():.1f}%", ha="center", va="bottom", fontsize=8.5)
    for b in bars_u:
        ax1.text(b.get_x() + b.get_width() / 2, b.get_height() + 1.2, f"{b.get_height():.1f}%", ha="center", va="bottom", fontsize=8.5)

    ax1.axhline(85.0, color="#1a9850", linestyle="--", linewidth=1.3, label="Ngưỡng PREREG mạnh x0.5, x2.0 (85%)")
    ax1.axhline(60.0, color="#66bd63", linestyle="-.", linewidth=1.2, label="Ngưỡng PREREG vừa x0.7, x1.5 (60%)")
    ax1.axhline(12.0, color="#d73027", linestyle=":", linewidth=1.4, label="Trần gắn trên dòng không sửa (12%)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels)
    ax1.set_ylim(0, 112)
    ax1.set_title("Cách 1: Độ nhạy cài lỗi giả & báo nhầm nền", fontsize=11.5, fontweight="bold")
    ax1.set_ylabel("Tỷ lệ (%)")
    ax1.legend(loc="upper right", fontsize=7.8)
    ax1.grid(axis="y", alpha=0.3)

    # Panel B: COVID vs Normal year-pairs
    pair_labels = by_pair["pair_label"].tolist()
    pcts = by_pair["flagged_pct"].tolist()
    colors = ["#d73027" if c else "#4575b4" for c in by_pair["is_covid"]]
    b2 = ax2.bar(pair_labels, pcts, color=colors, edgecolor="#222222", linewidth=0.6)
    for rect, val in zip(b2, pcts):
        ax2.text(rect.get_x() + rect.get_width() / 2, val + 0.25, f"{val:.1f}%", ha="center", va="bottom", fontsize=8.5)

    norm_df = by_pair[~by_pair["is_covid"]]
    norm_mean = float(norm_df["flagged_n"].sum() / norm_df["n_pairs"].sum() * 100.0)
    ax2.axhline(norm_mean, color="#333333", linestyle="--", linewidth=1.2, label=f"TB năm thường ({norm_mean:.2f}%)")
    ax2.axhline(norm_mean + 3.0, color="#d73027", linestyle=":", linewidth=1.4, label=f"Trần PREREG COVID (+3.0 pp = {norm_mean + 3.0:.2f}%)")
    ax2.set_ylim(0, max(pcts + [norm_mean + 3.0]) * 1.25)
    ax2.tick_params(axis="x", rotation=30)
    ax2.set_title("Cách 2: Tỷ lệ lech_nam_truoc theo cặp năm (Đỏ = COVID)", fontsize=11.5, fontweight="bold")
    ax2.set_ylabel("Tỷ lệ gắn dấu hiệu (%)")
    ax2.legend(loc="upper right", fontsize=8.2)
    ax2.grid(axis="y", alpha=0.3)

    fig.suptitle(f"F5 M3 — Kết quả đánh giá trên dữ liệu chốt (data_version={data_version})", fontsize=13.5, fontweight="bold")
    fig.tight_layout()
    fig_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(fig_path, dpi=150)
    plt.close(fig)


def run_evaluation(
    input_path: Path,
    output_dir: Path,
    manual_review_path: Path | None = None,
    overwrite_sample: bool = False,
    seed: int = DEFAULT_SEED,
) -> int:
    """Run all 4 PREREG M3 evaluation methods and write outputs/quality/danh_gia.csv."""
    if not input_path.is_file():
        print(f"Input file not found: {input_path}", file=sys.stderr)
        return 1

    output_dir.mkdir(parents=True, exist_ok=True)
    data_version = compute_data_version(input_path)
    df = pd.read_parquet(input_path)
    base_st, _ = review_stations(df, data_version=data_version)

    # 1. Fault injection
    fault_rows, fault_plot_rows = run_synthetic_fault_evaluation(
        df=df, base_st=base_st, data_version=data_version, seed=seed
    )

    # 2. COVID check
    covid_rows, by_pair = run_covid_check(
        base_st=base_st, output_dir=output_dir, data_version=data_version, seed=seed
    )

    # 3. Manual review 30-sample sheet
    sample_csv = manual_review_path or (output_dir / "mau_30_tham_dinh.csv")
    if overwrite_sample or not sample_csv.is_file():
        generate_30_sample_sheet(df=df, base_st=base_st, out_csv=sample_csv, seed=seed)
    manual_rows = evaluate_manual_review_sheet(sample_csv, data_version=data_version)

    # 4. Model ablation dropping khong_nen_dung
    ablation_rows = run_model_retrain_ablation(
        input_path=input_path, base_st=base_st, data_version=data_version, seed=seed
    )

    all_rows = fault_rows + covid_rows + manual_rows + ablation_rows

    # Compute overall G2 summary verdict based on locked PREREG rules
    auto_checks = [
        r for r in (fault_rows + covid_rows) if r["dat_nguong"] in ("dat", "khong_dat")
    ]
    manual_checks = [r for r in manual_rows if r["dat_nguong"] in ("dat", "khong_dat", "cho_2_nguoi_cham")]
    if any(r["dat_nguong"] == "khong_dat" for r in auto_checks + manual_checks):
        g2_status = "khong_dat"
        g2_note = "Có tiêu chí trong PREREG chưa đạt ngưỡng."
    elif any(r["dat_nguong"] == "cho_2_nguoi_cham" for r in manual_checks):
        g2_status = "cho_2_nguoi_cham"
        g2_note = "Các tiêu chí tự động (Cách 1 & Cách 2) đều ĐẠT; đang chờ 2 người xem độc lập 30 mẫu để chốt G2."
    else:
        g2_status = "dat_g2"
        g2_note = "Đạt đồng thời cả 4 điều kiện G2 theo PREREG_F5.md."

    all_rows.append(
        {
            "nhom_danh_gia": "tong_hop_g2",
            "ten_chi_so": "ket_luan_cong_g2",
            "tham_so": "PREREG_F5.md",
            "n_mau": int(len(base_st)),
            "gia_tri": np.nan,
            "don_vi": "trang_thai",
            "nguong_prereg": "dat ca 4 dieu kien",
            "dat_nguong": g2_status,
            "ghi_chu": g2_note,
            "data_version": data_version,
        }
    )

    out_df = pd.DataFrame(all_rows, columns=DANH_GIA_COLUMNS)
    danh_gia_path = output_dir / "danh_gia.csv"
    out_df.to_csv(danh_gia_path, index=False, encoding="utf-8-sig")

    fig_path = output_dir / "figures" / "04_danh_gia_m3.png"
    plot_m3_evaluation(fault_plot_rows, by_pair, fig_path=fig_path, data_version=data_version)

    print(
        f"M3 evaluation written to {danh_gia_path} "
        f"(rows={len(out_df)}, g2_status={g2_status}, data_version={data_version})"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=REPO_ROOT / "harmonized_traffic_data" / "traffic_clean.parquet",
        help="Path to traffic_clean.parquet",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "outputs" / "quality",
        help="Output directory (default: outputs/quality)",
    )
    parser.add_argument(
        "--manual-review",
        type=Path,
        default=None,
        help="Optional annotated 30-sample CSV path",
    )
    parser.add_argument(
        "--overwrite-sample",
        action="store_true",
        help="Regenerate mau_30_tham_dinh.csv even if it already exists",
    )
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="Random seed (default: 42)")
    args = parser.parse_args(argv)
    return run_evaluation(
        input_path=args.input,
        output_dir=args.output,
        manual_review_path=args.manual_review,
        overwrite_sample=args.overwrite_sample,
        seed=args.seed,
    )


if __name__ == "__main__":
    raise SystemExit(main())
