"""F6+ (reduced): City motorization rate vs traffic flow within road type (HU-5.2).

Implements the exact analysis protocol pre-registered in
``outputs/motorization/PREREG_F6.md``:
- Primary test: Spearman rank correlation + 10,000-permutation two-sided test +
  Benjamini-Hochberg FDR + 2,000 city-bootstrap 95% CIs between
  ``cars_per_1000`` and city-median ``AADT`` within each OSM road type
  (``whole_road``, non-COVID years 2015-2019 & 2022-2024, F5-filtered).
- Sensitivity & secondary checks: ``AADT+AAWT``, ``2022-2024`` only,
  unfiltered F5, ``one_direction``, and ``population`` (D1b).

Run from repository root AFTER committing ``PREREG_F6.md``::

    python outputs/motorization/run_f6.py --input harmonized_traffic_data/traffic_clean.parquet --context outputs/context/city_year_context.csv --output outputs/motorization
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
from scipy import stats

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from assets.station_review import compute_data_version, review_stations

DEFAULT_SEED = 42
DEFAULT_N_PERM = 10_000
DEFAULT_N_BOOT = 2_000
MIN_STATIONS_PER_CITY = 5
MIN_CITIES_FOR_TEST = 10

ROAD_TYPES = (
    "motorway",
    "trunk",
    "primary",
    "secondary",
    "tertiary",
    "residential",
)
PRIMARY_PLOT_ROADS = ("primary", "secondary", "tertiary", "residential")

NON_COVID_YEARS = (2015, 2016, 2017, 2018, 2019, 2022, 2023, 2024)
POST_COVID_YEARS = (2022, 2023, 2024)

KET_QUA_COLUMNS = [
    "nhom_phan_tich",
    "vai_tro",
    "bien_giai_thich",
    "metric_filter",
    "flow_scope",
    "years_used",
    "loc_f5",
    "osm_type",
    "n_cities",
    "total_stations",
    "spearman_rho",
    "ci95_low",
    "ci95_high",
    "p_perm",
    "p_adj_bh",
    "dat_dieu_kien_chinh",
    "trang_thai",
    "ghi_chu",
    "data_version",
]

DANH_GIA_COLUMNS = [
    "nhom_danh_gia",
    "ten_chi_so",
    "tham_so",
    "n_cities",
    "gia_tri",
    "don_vi",
    "nguong_prereg",
    "dat_nguong",
    "ghi_chu",
    "data_version",
]


def _rank_corr_unit_vectors(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    rx = stats.rankdata(x) - (len(x) + 1.0) / 2.0
    ry = stats.rankdata(y) - (len(y) + 1.0) / 2.0
    nx = float(np.linalg.norm(rx))
    ny = float(np.linalg.norm(ry))
    if nx == 0.0 or ny == 0.0:
        return rx * 0.0, ry * 0.0
    return rx / nx, ry / ny


def spearman_perm_bootstrap(
    x: np.ndarray,
    y: np.ndarray,
    n_perm: int,
    n_boot: int,
    seed: int,
) -> dict[str, float | None]:
    """Compute Spearman rho, 2-sided permutation p-value, and percentile bootstrap 95% CI."""
    n = len(x)
    if n < 3 or np.unique(x).size < 2 or np.unique(y).size < 2:
        return {"rho": None, "p_perm": None, "ci_low": None, "ci_high": None}

    rho_obs = float(stats.spearmanr(x, y).statistic)
    rng = np.random.default_rng(seed)

    ux, uy = _rank_corr_unit_vectors(x, y)
    abs_obs = abs(rho_obs) - 1e-12
    exceed = 0
    for _ in range(n_perm):
        perm_idx = rng.permutation(n)
        rho_p = float(np.dot(ux[perm_idx], uy))
        if abs(rho_p) >= abs_obs:
            exceed += 1
    p_perm = float((1 + exceed) / (1 + n_perm))

    boot_vals = np.empty(n_boot, dtype=float)
    for b in range(n_boot):
        idx = rng.integers(0, n, size=n)
        xb, yb = x[idx], y[idx]
        if np.unique(xb).size < 2 or np.unique(yb).size < 2:
            boot_vals[b] = np.nan
        else:
            boot_vals[b] = float(stats.spearmanr(xb, yb).statistic)

    valid_boot = boot_vals[~np.isnan(boot_vals)]
    if len(valid_boot) == 0:
        ci_low, ci_high = None, None
    else:
        lo, hi = np.percentile(valid_boot, [2.5, 97.5])
        ci_low, ci_high = round(float(lo), 4), round(float(hi), 4)

    return {
        "rho": round(rho_obs, 4),
        "p_perm": round(p_perm, 6),
        "ci_low": ci_low,
        "ci_high": ci_high,
    }


def build_city_road_table(
    traffic_df: pd.DataFrame,
    context_df: pd.DataFrame,
    bad_f5_keys: set[tuple[str, str, int]],
    *,
    metric_types: tuple[str, ...],
    flow_scope: str,
    years: tuple[int, ...],
    filter_f5: bool,
    x_col: str,
) -> pd.DataFrame:
    """Aggregate filtered traffic records to one city row per ``osm_type``."""
    cov_ok = traffic_df["months_covered"].isna() | (traffic_df["months_covered"] >= 9)
    mask = (
        traffic_df["ml_label_ok"].fillna(False).astype(bool)
        & cov_ok
        & (traffic_df["data_kind"] == "observed")
        & traffic_df["metric_type"].isin(metric_types)
        & (traffic_df["flow_scope"] == flow_scope)
        & traffic_df["year"].isin(years)
        & traffic_df["osm_type"].isin(ROAD_TYPES)
    )
    sub = traffic_df.loc[mask].copy()
    if filter_f5 and not sub.empty and bad_f5_keys:
        keep_f5 = [
            (str(c), str(lid), int(yr)) not in bad_f5_keys
            for c, lid, yr in zip(sub["city"], sub["location_id"], sub["year"])
        ]
        sub = sub.loc[keep_f5].copy()

    if sub.empty:
        return pd.DataFrame()

    ctx_sub = context_df[["city", "year", x_col, "vehicles_scope", "pop_scope"]].dropna(
        subset=[x_col]
    )
    merged = sub.merge(ctx_sub, on=["city", "year"], how="inner")
    if merged.empty:
        return pd.DataFrame()

    # Step 1: median AADT per station (city, location_id, direction, osm_type) over matched years
    station_agg = (
        merged.groupby(["city", "osm_type", "location_id", "direction"], as_index=False)
        .agg(
            station_aadt=("value", "median"),
            x_station=(x_col, "median"),
        )
    )

    # Compute city x_col median over the exact matched (city, year) rows within each osm_type
    city_year_x = (
        merged[["city", "osm_type", "year", x_col, "vehicles_scope", "pop_scope"]]
        .drop_duplicates(subset=["city", "osm_type", "year"])
        .groupby(["city", "osm_type"], as_index=False)
        .agg(
            x_median=(x_col, "median"),
            n_years=("year", "nunique"),
            vehicles_scope=("vehicles_scope", "first"),
            pop_scope=("pop_scope", "first"),
        )
    )

    # Step 2: median AADT across stations within (city, osm_type); require >= MIN_STATIONS_PER_CITY
    city_road = (
        station_agg.groupby(["city", "osm_type"], as_index=False)
        .agg(
            median_aadt=("station_aadt", "median"),
            n_stations=("location_id", "nunique"),
        )
        .merge(city_year_x, on=["city", "osm_type"], how="inner")
    )
    city_road = city_road[city_road["n_stations"] >= MIN_STATIONS_PER_CITY].copy()
    return city_road.sort_values(["osm_type", "city"]).reset_index(drop=True)


def run_spec_tests(
    city_road: pd.DataFrame,
    *,
    nhom_phan_tich: str,
    vai_tro: str,
    x_col: str,
    metric_label: str,
    flow_scope: str,
    years_label: str,
    filter_f5: bool,
    n_perm: int,
    n_boot: int,
    seed: int,
    data_version: str,
) -> list[dict[str, Any]]:
    """Run Spearman + permutation + BH across all road types for one specification."""
    spec_rows: list[dict[str, Any]] = []
    tested_indices: list[int] = []

    for idx_rt, rt in enumerate(ROAD_TYPES):
        grp = city_road[city_road["osm_type"] == rt] if not city_road.empty else city_road
        n_cities = int(len(grp))
        tot_stations = int(grp["n_stations"].sum()) if n_cities else 0
        if n_cities < 3:
            spec_rows.append(
                {
                    "nhom_phan_tich": nhom_phan_tich,
                    "vai_tro": vai_tro,
                    "bien_giai_thich": x_col,
                    "metric_filter": metric_label,
                    "flow_scope": flow_scope,
                    "years_used": years_label,
                    "loc_f5": filter_f5,
                    "osm_type": rt,
                    "n_cities": n_cities,
                    "total_stations": tot_stations,
                    "spearman_rho": np.nan,
                    "ci95_low": np.nan,
                    "ci95_high": np.nan,
                    "p_perm": np.nan,
                    "p_adj_bh": np.nan,
                    "dat_dieu_kien_chinh": False,
                    "trang_thai": "khong_du_thanh_pho",
                    "ghi_chu": f"Chỉ có {n_cities} thành phố đạt >= {MIN_STATIONS_PER_CITY} trạm.",
                    "data_version": data_version,
                }
            )
            continue

        res = spearman_perm_bootstrap(
            grp["x_median"].to_numpy(dtype=float),
            grp["median_aadt"].to_numpy(dtype=float),
            n_perm=n_perm,
            n_boot=n_boot,
            seed=seed + idx_rt * 100,
        )
        is_tested = n_cities >= MIN_CITIES_FOR_TEST and res["p_perm"] is not None
        status = "du_dieu_kien_kiem_dinh" if is_tested else "chi_mo_ta"
        note = (
            f"Đã kiểm định hoán vị ({n_perm} lần) & bootstrap ({n_boot} lần)."
            if is_tested
            else f"n_cities={n_cities} < {MIN_CITIES_FOR_TEST}, chỉ báo cáo mô tả theo PREREG."
        )
        if is_tested:
            tested_indices.append(len(spec_rows))

        spec_rows.append(
            {
                "nhom_phan_tich": nhom_phan_tich,
                "vai_tro": vai_tro,
                "bien_giai_thich": x_col,
                "metric_filter": metric_label,
                "flow_scope": flow_scope,
                "years_used": years_label,
                "loc_f5": filter_f5,
                "osm_type": rt,
                "n_cities": n_cities,
                "total_stations": tot_stations,
                "spearman_rho": res["rho"],
                "ci95_low": res["ci_low"],
                "ci95_high": res["ci_high"],
                "p_perm": res["p_perm"],
                "p_adj_bh": np.nan,
                "dat_dieu_kien_chinh": False,
                "trang_thai": status,
                "ghi_chu": note,
                "data_version": data_version,
            }
        )

    if tested_indices:
        raw_ps = [float(spec_rows[i]["p_perm"]) for i in tested_indices]
        padjs = stats.false_discovery_control(raw_ps, method="bh")
        for i, padj in zip(tested_indices, padjs):
            padj_val = round(float(padj), 6)
            spec_rows[i]["p_adj_bh"] = padj_val
            rho_val = spec_rows[i]["spearman_rho"]
            passed = (
                rho_val is not None
                and float(rho_val) > 0.0
                and abs(float(rho_val)) >= 0.35
                and padj_val < 0.05
            )
            spec_rows[i]["dat_dieu_kien_chinh"] = bool(passed)

    return spec_rows


def plot_scatter_by_road_type(
    primary_city_road: pd.DataFrame,
    primary_stats: list[dict[str, Any]],
    fig_path: Path,
    data_version: str,
) -> None:
    """Plot 2x2 scatter grid of cars_per_1000 vs median AADT across primary road types."""
    stats_map = {r["osm_type"]: r for r in primary_stats}
    scope_palette = {
        "nuts2": "#1b9e77",
        "country": "#d95f02",
        "uk_lad": "#7570b3",
        "city": "#e7298a",
    }

    fig, axes = plt.subplots(2, 2, figsize=(13.5, 10.2))
    for ax, rt in zip(axes.flat, PRIMARY_PLOT_ROADS):
        grp = primary_city_road[primary_city_road["osm_type"] == rt] if not primary_city_road.empty else primary_city_road
        st = stats_map.get(rt, {})
        if grp.empty:
            ax.text(0.5, 0.5, f"{rt}: Chưa đủ dữ liệu", ha="center", va="center", transform=ax.transAxes)
            ax.set_title(rt)
            continue

        for sc_val, sc_grp in grp.groupby("vehicles_scope", dropna=False):
            sc_name = str(sc_val) if pd.notna(sc_val) else "unknown"
            col = scope_palette.get(sc_name, "#4575b4")
            ax.scatter(
                sc_grp["x_median"],
                sc_grp["median_aadt"],
                s=65,
                color=col,
                edgecolor="#222222",
                linewidth=0.7,
                alpha=0.88,
                label=sc_name,
            )

        for _, row in grp.iterrows():
            ax.annotate(
                str(row["city"]),
                (row["x_median"], row["median_aadt"]),
                fontsize=7.5,
                xytext=(4, 3),
                textcoords="offset points",
                alpha=0.85,
            )

        ax.set_yscale("log")
        rho_v = st.get("spearman_rho")
        p_v = st.get("p_perm")
        padj_v = st.get("p_adj_bh")
        n_c = st.get("n_cities", len(grp))
        if rho_v is not None and pd.notna(rho_v):
            p_str = f"{p_v:.4f}" if pd.notna(p_v) else "NA"
            pa_str = f"{padj_v:.4f}" if pd.notna(padj_v) else "NA"
            title_sub = f"n={n_c} TP | rho={rho_v:+.3f} | p_perm={p_str} | p_BH={pa_str}"
        else:
            title_sub = f"n={n_c} TP"
        ax.set_title(f"{rt} ({title_sub})", fontsize=11, fontweight="bold")
        ax.set_xlabel("Số ô tô / 1.000 dân (trung vị giai đoạn phi-COVID)")
        ax.set_ylabel("Trung vị AADT (xe/ngày, thang log)")
        ax.grid(True, which="both", alpha=0.25)
        ax.legend(title="Cấp dữ liệu xe", fontsize=8, title_fontsize=8, loc="best")

    fig.suptitle(
        f"F6+ — Mức cơ giới hóa vs Trung vị AADT theo loại đường (whole_road, data_version={data_version})",
        fontsize=13,
        fontweight="bold",
    )
    fig.tight_layout()
    fig_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(fig_path, dpi=150)
    plt.close(fig)


def plot_spearman_summary(
    all_results: pd.DataFrame,
    fig_path: Path,
    data_version: str,
) -> None:
    """Plot 2-panel Spearman forest chart comparing specs and D4 vs D1b."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 5.8), sharey=True)
    roads_present = [
        rt for rt in ("primary", "secondary", "tertiary", "residential")
        if (all_results["osm_type"] == rt).any()
    ]
    if not roads_present:
        roads_present = list(ROAD_TYPES)
    y_pos = np.arange(len(roads_present))

    specs_left = [
        ("chinh_cars_per_1000", "Chính: AADT, whole_road, lọc F5", "#1b9e77", -0.21, "o"),
        ("do_nhay_aadt_aawt_whole_road", "Độ nhạy: AADT + AAWT", "#d95f02", -0.07, "s"),
        ("do_nhay_2022_2024", "Độ nhạy: chỉ 2022–2024", "#7570b3", +0.07, "^"),
        ("do_nhay_khong_loc_f5", "Độ nhạy: không lọc F5", "#e7298a", +0.21, "D"),
    ]
    for spec_name, label, col, offset, marker in specs_left:
        sub = all_results[all_results["nhom_phan_tich"] == spec_name].set_index("osm_type")
        xs, y_coords, err_lo, err_hi = [], [], [], []
        for idx, rt in enumerate(roads_present):
            if rt not in sub.index:
                continue
            rho = sub.loc[rt, "spearman_rho"]
            lo = sub.loc[rt, "ci95_low"]
            hi = sub.loc[rt, "ci95_high"]
            if pd.isna(rho):
                continue
            rho_f = float(rho)
            xs.append(rho_f)
            y_coords.append(y_pos[idx] + offset)
            err_lo.append(max(0.0, rho_f - float(lo)) if pd.notna(lo) else 0.0)
            err_hi.append(max(0.0, float(hi) - rho_f) if pd.notna(hi) else 0.0)
        if xs:
            ax1.errorbar(
                xs,
                y_coords,
                xerr=[err_lo, err_hi],
                fmt=marker,
                color=col,
                ecolor=col,
                elinewidth=1.4,
                capsize=3,
                markersize=6.5,
                label=label,
            )

    ax1.axvline(0.0, color="#333333", linestyle="--", linewidth=1.1)
    ax1.axvline(0.35, color="#1a9850", linestyle=":", linewidth=1.4, label="Ngưỡng PREREG rho = +0.35")
    ax1.set_yticks(y_pos)
    ax1.set_yticklabels(roads_present)
    ax1.invert_yaxis()
    ax1.set_xlim(-1.05, 1.05)
    ax1.set_xlabel("Hệ số tương quan Spearman ρ (kèm CI bootstrap 95%)")
    ax1.set_title("Độ nhạy tương quan cars_per_1000 theo cấu hình", fontsize=11.2, fontweight="bold")
    ax1.legend(loc="lower left", fontsize=8)
    ax1.grid(axis="x", alpha=0.3)

    specs_right = [
        ("chinh_cars_per_1000", "D4: Số xe / 1.000 dân (chính)", "#1b9e77", -0.10, "o"),
        ("phu_dan_so_d1b", "D1b: Dân số vùng/TP (phụ)", "#3288bd", +0.10, "s"),
    ]
    for spec_name, label, col, offset, marker in specs_right:
        sub = all_results[all_results["nhom_phan_tich"] == spec_name].set_index("osm_type")
        xs, y_coords, err_lo, err_hi = [], [], [], []
        for idx, rt in enumerate(roads_present):
            if rt not in sub.index:
                continue
            rho = sub.loc[rt, "spearman_rho"]
            lo = sub.loc[rt, "ci95_low"]
            hi = sub.loc[rt, "ci95_high"]
            if pd.isna(rho):
                continue
            rho_f = float(rho)
            xs.append(rho_f)
            y_coords.append(y_pos[idx] + offset)
            err_lo.append(max(0.0, rho_f - float(lo)) if pd.notna(lo) else 0.0)
            err_hi.append(max(0.0, float(hi) - rho_f) if pd.notna(hi) else 0.0)
        if xs:
            ax2.errorbar(
                xs,
                y_coords,
                xerr=[err_lo, err_hi],
                fmt=marker,
                color=col,
                ecolor=col,
                elinewidth=1.4,
                capsize=3,
                markersize=6.5,
                label=label,
            )

    ax2.axvline(0.0, color="#333333", linestyle="--", linewidth=1.1)
    ax2.axvline(0.35, color="#1a9850", linestyle=":", linewidth=1.4)
    ax2.set_xlim(-1.05, 1.05)
    ax2.set_xlabel("Hệ số tương quan Spearman ρ (kèm CI bootstrap 95%)")
    ax2.set_title("So sánh mức cơ giới hóa (D4) và dân số (D1b)", fontsize=11.2, fontweight="bold")
    ax2.legend(loc="lower left", fontsize=8.5)
    ax2.grid(axis="x", alpha=0.3)

    fig.suptitle(
        f"F6+ — Tổng hợp tương quan Spearman giữa các thành phố (data_version={data_version})",
        fontsize=13,
        fontweight="bold",
    )
    fig.tight_layout()
    fig_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(fig_path, dpi=150)
    plt.close(fig)


def run_f6(
    input_path: Path,
    context_path: Path,
    output_dir: Path,
    *,
    seed: int = DEFAULT_SEED,
    n_perm: int = DEFAULT_N_PERM,
    n_boot: int = DEFAULT_N_BOOT,
) -> int:
    """Execute pre-registered F6+ analysis and write CSV & chart artifacts."""
    if not input_path.is_file():
        print(f"Input traffic file not found: {input_path}", file=sys.stderr)
        return 1
    if not context_path.is_file():
        print(f"Input context file not found: {context_path}", file=sys.stderr)
        return 1

    output_dir.mkdir(parents=True, exist_ok=True)
    data_version = compute_data_version(input_path)
    traffic_df = pd.read_parquet(input_path)
    context_df = pd.read_csv(context_path)

    st_review, _ = review_stations(traffic_df, data_version=data_version)
    bad_sub = st_review[st_review["muc_tin_cay"] == "khong_nen_dung"]
    bad_f5_keys = set(
        zip(
            bad_sub["city"].astype(str),
            bad_sub["location_id"].astype(str),
            bad_sub["year"].astype(int),
        )
    )

    specs = [
        ("chinh_cars_per_1000", "chinh", "cars_per_1000", ("AADT",), "AADT", "whole_road", NON_COVID_YEARS, "2015-2019,2022-2024", True),
        ("do_nhay_aadt_aawt_whole_road", "do_nhay", "cars_per_1000", ("AADT", "AAWT"), "AADT+AAWT", "whole_road", NON_COVID_YEARS, "2015-2019,2022-2024", True),
        ("do_nhay_2022_2024", "do_nhay", "cars_per_1000", ("AADT",), "AADT", "whole_road", POST_COVID_YEARS, "2022-2024", True),
        ("do_nhay_khong_loc_f5", "do_nhay", "cars_per_1000", ("AADT",), "AADT", "whole_road", NON_COVID_YEARS, "2015-2019,2022-2024", False),
        ("phu_one_direction", "phu", "cars_per_1000", ("AADT",), "AADT", "one_direction", NON_COVID_YEARS, "2015-2019,2022-2024", True),
        ("phu_dan_so_d1b", "phu", "population", ("AADT",), "AADT", "whole_road", NON_COVID_YEARS, "2015-2019,2022-2024", True),
    ]

    all_result_rows: list[dict[str, Any]] = []
    primary_city_road = pd.DataFrame()
    primary_stats: list[dict[str, Any]] = []

    for idx_s, (nhom, vai_tro, x_col, m_tup, m_lbl, f_scope, yrs, yrs_lbl, f5_flt) in enumerate(specs):
        city_road = build_city_road_table(
            traffic_df,
            context_df,
            bad_f5_keys,
            metric_types=m_tup,
            flow_scope=f_scope,
            years=yrs,
            filter_f5=f5_flt,
            x_col=x_col,
        )
        res_rows = run_spec_tests(
            city_road,
            nhom_phan_tich=nhom,
            vai_tro=vai_tro,
            x_col=x_col,
            metric_label=m_lbl,
            flow_scope=f_scope,
            years_label=yrs_lbl,
            filter_f5=f5_flt,
            n_perm=n_perm,
            n_boot=n_boot,
            seed=seed + idx_s * 1000,
            data_version=data_version,
        )
        all_result_rows.extend(res_rows)
        if nhom == "chinh_cars_per_1000":
            primary_city_road = city_road
            primary_stats = res_rows

    ket_qua_df = pd.DataFrame(all_result_rows, columns=KET_QUA_COLUMNS)
    ket_qua_path = output_dir / "ket_qua_f6.csv"
    ket_qua_df.to_csv(ket_qua_path, index=False, encoding="utf-8-sig")

    # Build danh_gia.csv with explicit PREREG G2 gate decision
    danh_gia_rows: list[dict[str, Any]] = []
    tested_primary = [r for r in primary_stats if r["trang_thai"] == "du_dieu_kien_kiem_dinh"]
    for r in primary_stats:
        if r["trang_thai"] == "du_dieu_kien_kiem_dinh":
            danh_gia_rows.append(
                {
                    "nhom_danh_gia": "kiem_dinh_chinh_f6",
                    "ten_chi_so": f"spearman_rho_{r['osm_type']}",
                    "tham_so": f"p_perm={r['p_perm']}, p_adj_bh={r['p_adj_bh']}",
                    "n_cities": int(r["n_cities"]),
                    "gia_tri": r["spearman_rho"],
                    "don_vi": "spearman_rho",
                    "nguong_prereg": "rho > 0, |rho| >= 0.35, p_BH < 0.05",
                    "dat_nguong": "dat" if r["dat_dieu_kien_chinh"] else "khong_dat",
                    "ghi_chu": (
                        f"CI95=[{r['ci95_low']}, {r['ci95_high']}]; "
                        f"tổng trạm={r['total_stations']}."
                    ),
                    "data_version": data_version,
                }
            )
        else:
            danh_gia_rows.append(
                {
                    "nhom_danh_gia": "mo_ta_them_f6",
                    "ten_chi_so": f"spearman_rho_{r['osm_type']}",
                    "tham_so": r["trang_thai"],
                    "n_cities": int(r["n_cities"]),
                    "gia_tri": r["spearman_rho"],
                    "don_vi": "spearman_rho",
                    "nguong_prereg": f"n_cities >= {MIN_CITIES_FOR_TEST}",
                    "dat_nguong": "thong_tin",
                    "ghi_chu": r["ghi_chu"],
                    "data_version": data_version,
                }
            )

    n_passed = sum(1 for r in tested_primary if r["dat_dieu_kien_chinh"])
    g2_status = "dat_g2" if n_passed >= 1 else "khong_dat_g2"
    g2_note = (
        f"Có {n_passed}/{len(tested_primary)} loại đường chính đạt cả 3 điều kiện PREREG_F6.md."
        if n_passed >= 1
        else (
            f"0/{len(tested_primary)} loại đường chính đạt đồng thời rho>0, |rho|>=0.35 và p_adj_bh<0.05; "
            "giữ trung thực kết quả âm cho báo cáo (Q29), không tích hợp."
        )
    )
    danh_gia_rows.append(
        {
            "nhom_danh_gia": "tong_hop_g2",
            "ten_chi_so": "ket_luan_cong_g2",
            "tham_so": "PREREG_F6.md",
            "n_cities": int(max((r["n_cities"] for r in tested_primary), default=0)),
            "gia_tri": float(n_passed),
            "don_vi": "so_loai_duong_dat",
            "nguong_prereg": ">= 1 loai duong chinh dat ca 3 dieu kien",
            "dat_nguong": g2_status,
            "ghi_chu": g2_note,
            "data_version": data_version,
        }
    )

    danh_gia_df = pd.DataFrame(danh_gia_rows, columns=DANH_GIA_COLUMNS)
    danh_gia_path = output_dir / "danh_gia.csv"
    danh_gia_df.to_csv(danh_gia_path, index=False, encoding="utf-8-sig")

    fig_dir = output_dir / "figures"
    plot_scatter_by_road_type(
        primary_city_road,
        primary_stats,
        fig_path=fig_dir / "01_f6_scatter_theo_loai_duong.png",
        data_version=data_version,
    )
    plot_spearman_summary(
        ket_qua_df,
        fig_path=fig_dir / "02_f6_spearman_va_hoan_vi.png",
        data_version=data_version,
    )

    print(
        f"F6+ analysis written to {output_dir} "
        f"(rows={len(ket_qua_df)}, g2_status={g2_status}, data_version={data_version})"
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
        "--context",
        type=Path,
        default=REPO_ROOT / "outputs" / "context" / "city_year_context.csv",
        help="Path to city_year_context.csv",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "outputs" / "motorization",
        help="Output directory (default: outputs/motorization)",
    )
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--n-perm", type=int, default=DEFAULT_N_PERM)
    parser.add_argument("--n-boot", type=int, default=DEFAULT_N_BOOT)
    args = parser.parse_args(argv)
    return run_f6(
        input_path=args.input,
        context_path=args.context,
        output_dir=args.output,
        seed=args.seed,
        n_perm=args.n_perm,
        n_boot=args.n_boot,
    )


if __name__ == "__main__":
    raise SystemExit(main())
