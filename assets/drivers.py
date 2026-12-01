"""F10: drivers of annual city traffic change (outputs/drivers/PREREG_F10.md).

Step 1 splits the variance of station log AADT into station, city x year and
residual parts. Step 2 regresses the city-year log index on one block at a time
(fuel price, GDP, cars, population) with city fixed effects (M-chinh) and with
city + year fixed effects (M-nam), and applies the PREREG rule.

    python -m assets.drivers \
      --traffic harmonized_traffic_data/traffic_clean.parquet \
      --review outputs/quality/station_review.parquet \
      --index outputs/drivers/chi_so_thanh_pho_nam.csv \
      --context outputs/context/city_year_context.csv \
      --output outputs/drivers
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd

from assets.city_traffic_index import (
    MIN_STATIONS_PER_YEAR,
    MIN_YEARS_PER_CITY,
    MIN_YEARS_PER_SERIES,
    _drop_unreliable_f5,
    _largest_connected_component,
)
from assets.temporal import (
    EXIT_ERROR,
    EXIT_OK,
    EXIT_SKIP,
    METRIC_PRIORITY,
    audit_and_filter,
    file_fingerprint,
    load_traffic_input,
)

COVID_YEARS = (2020, 2021)
MIN_ROWS = 50
MIN_CITIES = 10
MIN_GAIN = 0.05
SEED = 42
N_PERM = 1000
N_BOOT = 9999

BLOCKS = (
    ("gia_nhien_lieu", "log_fuel_real"),
    ("kinh_te", "log_gdp_per_capita_real"),
    ("so_xe", "log_cars_per_1000"),
    ("dan_so", "log_population"),
)
MODELS = ("M-chinh", "M-nam")

# Webb six-point weights
WEBB = np.array([-np.sqrt(1.5), -1.0, -np.sqrt(0.5), np.sqrt(0.5), 1.0, np.sqrt(1.5)])

RESULT_COLUMNS = [
    "khoi", "bien", "mo_hinh", "loai", "n_dong", "n_thanh_pho", "n_nuoc",
    "r2_adj_nen", "r2_adj_khoi", "muc_tang", "muc_tang_hoan_vi_q95", "p_hoan_vi",
    "he_so", "se_cr1", "ci95_thap", "ci95_cao", "ket_luan", "data_version",
]
DECOMP_COLUMNS = [
    "city", "mau", "n_dong", "n_chuoi", "n_nam", "ss_tong",
    "ty_le_giua_tram", "ty_le_thanh_pho_nam", "ty_le_con_lai", "ty_le_thanh_pho_nam_trong_tram", "data_version",
]


# ---------- step 1: variance decomposition ----------

def series_panel(traffic_path: Path, review_path: Path | None) -> pd.DataFrame:
    """Station-year rows behind chi_so_thanh_pho_nam.csv (same filters as assets.city_traffic_index)."""
    traffic = load_traffic_input(traffic_path)
    primary, _ = audit_and_filter(traffic)
    valid = primary.loc[primary["audit_status"] == "valid_candidate"].copy()
    valid["direction"] = valid["direction"].fillna("both")
    valid = valid.loc[pd.to_numeric(valid["value"], errors="coerce") > 0].copy()
    if review_path is not None:
        valid = _drop_unreliable_f5(valid, review_path)
    primary_metric = {
        city: sorted(grp["metric_type"].unique(), key=lambda m: METRIC_PRIORITY.get(str(m), 99))[0]
        for city, grp in valid.groupby("city")
    }
    valid = valid.loc[valid["metric_type"] == valid["city"].map(primary_metric)].copy()
    valid["series_id"] = valid["location_id"].astype(str) + "|" + valid["direction"].astype(str)

    parts = []
    for _, work in valid.groupby("city", sort=True):
        while True:
            before = len(work)
            work = work.loc[work.groupby("series_id")["year"].transform("nunique") >= MIN_YEARS_PER_SERIES]
            if work.empty:
                break
            work = work.loc[work.groupby("year")["location_id"].transform("nunique") >= MIN_STATIONS_PER_YEAR]
            if work.empty:
                break
            work = _largest_connected_component(work)
            if len(work) == before:
                break
        if not work.empty and work["year"].nunique() >= MIN_YEARS_PER_CITY:
            parts.append(work[["city", "series_id", "location_id", "year", "value"]])
    if not parts:
        return pd.DataFrame(columns=["city", "series_id", "location_id", "year", "log_aadt"])
    out = pd.concat(parts, ignore_index=True)
    out["year"] = out["year"].astype(int)
    out["log_aadt"] = np.log(out["value"].astype(float))
    return out.drop(columns="value")


def _two_way_ssr(city_rows: pd.DataFrame) -> float:
    """SSR of log_aadt on series FE + year FE within one city."""
    y = city_rows["log_aadt"].to_numpy(float)
    groups = city_rows["series_id"].to_numpy()
    y_w = y - pd.Series(y).groupby(groups).transform("mean").to_numpy()
    years = sorted(city_rows["year"].unique())
    if len(years) < 2:
        return float(y_w @ y_w)
    cols = []
    for year in years[1:]:
        d = (city_rows["year"].to_numpy() == year).astype(float)
        cols.append(d - pd.Series(d).groupby(groups).transform("mean").to_numpy())
    X = np.column_stack(cols)
    beta, *_ = np.linalg.lstsq(X, y_w, rcond=None)
    resid = y_w - X @ beta
    return float(resid @ resid)


def variance_decomposition(panel: pd.DataFrame, data_version: str) -> pd.DataFrame:
    """Sequential sums of squares: station FE first, then city x year FE, then residual."""
    rows = []
    for label, sample in (("tat_ca", panel), ("bo_2020_2021", panel.loc[~panel["year"].isin(COVID_YEARS)])):
        sample = sample.loc[sample.groupby("series_id")["year"].transform("nunique") >= 2]
        totals = np.zeros(3)
        for city, grp in sample.groupby("city", sort=True):
            parts = _decompose(grp)
            totals += parts
            rows.append(_decomp_row(city, label, grp, parts, data_version))
        rows.append(_decomp_row("tat_ca", label, sample, totals, data_version, grand=True))
    return pd.DataFrame(rows, columns=DECOMP_COLUMNS)


def _decompose(grp: pd.DataFrame) -> np.ndarray:
    y = grp["log_aadt"].to_numpy(float)
    ss_total = float(((y - y.mean()) ** 2).sum())
    within = y - grp.groupby("series_id")["log_aadt"].transform("mean").to_numpy()
    ss_within = float(within @ within)
    ss_resid = _two_way_ssr(grp)
    return np.array([ss_total - ss_within, ss_within - ss_resid, ss_resid])


def _decomp_row(city, label, grp, parts, data_version, grand=False):
    if grand:
        # pooled total around the grand mean; the city-mean part goes to "giua_tram"
        y = grp["log_aadt"].to_numpy(float)
        ss_total = float(((y - y.mean()) ** 2).sum())
        parts = np.array([ss_total - parts[1] - parts[2], parts[1], parts[2]])
    ss = float(parts.sum())
    share = parts / ss if ss > 0 else np.full(3, np.nan)
    return {
        "city": city, "mau": label, "n_dong": len(grp), "n_chuoi": grp["series_id"].nunique(),
        "n_nam": grp["year"].nunique(), "ss_tong": round(ss, 6),
        "ty_le_giua_tram": round(share[0], 6), "ty_le_thanh_pho_nam": round(share[1], 6),
        "ty_le_con_lai": round(share[2], 6),
        # city x year share of the within-station variance
        "ty_le_thanh_pho_nam_trong_tram": round(parts[1] / (parts[1] + parts[2]), 6) if parts[1] + parts[2] > 0 else np.nan,
        "data_version": data_version,
    }


# ---------- step 2: city x year regressions ----------

def regression_table(index: pd.DataFrame, context: pd.DataFrame) -> pd.DataFrame:
    ctx = context.copy()
    ctx["fuel_real"] = (ctx["fuel_petrol_real"] + ctx["fuel_diesel_real"]) / 2
    for src, dst in (("fuel_real", "log_fuel_real"), ("gdp_per_capita_real", "log_gdp_per_capita_real"),
                     ("cars_per_1000", "log_cars_per_1000"), ("population", "log_population")):
        v = pd.to_numeric(ctx[src], errors="coerce")
        ctx[dst] = np.log(v.where(v > 0))
    keep = ["city", "year", "country"] + [b for _, b in BLOCKS]
    df = index[["city", "year", "log_index"]].merge(ctx[keep], on=["city", "year"], how="left")
    df = df.loc[~df["year"].isin(COVID_YEARS)].reset_index(drop=True)
    return df


def _demean(values: np.ndarray, groups: np.ndarray) -> np.ndarray:
    frame = pd.DataFrame(values)
    return (frame - frame.groupby(groups).transform("mean")).to_numpy(float)


def _design(df: pd.DataFrame, cols: Sequence[str], year_fe: bool) -> tuple[np.ndarray, np.ndarray]:
    """City-demeaned y and X; year dummies kept only when they add rank."""
    groups = df["city"].to_numpy()
    y = _demean(df[["log_index"]].to_numpy(float), groups)[:, 0]
    blocks = [_demean(df[list(cols)].to_numpy(float), groups)] if cols else []
    if year_fe:
        for year in sorted(df["year"].unique())[1:]:
            d = _demean((df["year"].to_numpy() == year).astype(float)[:, None], groups)
            trial = np.column_stack(blocks + [d]) if blocks else d
            if np.linalg.matrix_rank(trial) > (np.linalg.matrix_rank(np.column_stack(blocks)) if blocks else 0):
                blocks.append(d)
    X = np.column_stack(blocks) if blocks else np.zeros((len(df), 0))
    return y, X


def _ssr(y: np.ndarray, X: np.ndarray) -> float:
    if X.shape[1] == 0:
        return float(y @ y)
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    r = y - X @ beta
    return float(r @ r)


def r2_adj_within(y: np.ndarray, X: np.ndarray, n_groups: int) -> float:
    """R2_adj = 1 - [SSR / (n - G - p)] / [SST_within / (n - G)] (PREREG 5)."""
    n, p = len(y), X.shape[1]
    sst = float(y @ y)
    return 1 - (_ssr(y, X) / (n - n_groups - p)) / (sst / (n - n_groups))


def _gain(df: pd.DataFrame, cols: Sequence[str], year_fe: bool) -> tuple[float, float]:
    g = df["city"].nunique()
    y0, X0 = _design(df, [], year_fe)
    y1, X1 = _design(df, cols, year_fe)
    base = r2_adj_within(y0, X0, g)
    full = r2_adj_within(y1, X1, g)
    return base, full


def permutation_gains(df: pd.DataFrame, col: str, year_fe: bool, n_perm: int, seed: int) -> np.ndarray:
    """Gain of the block when its values are shuffled across years within each city."""
    rng = np.random.default_rng(seed)
    g = df["city"].nunique()
    y0, X0 = _design(df, [], year_fe)
    base = r2_adj_within(y0, X0, g)
    idx_by_city = [np.flatnonzero(df["city"].to_numpy() == c) for c in df["city"].unique()]
    values = df[col].to_numpy(float)
    out = np.empty(n_perm)
    work = df.copy()
    for b in range(n_perm):
        shuffled = values.copy()
        for idx in idx_by_city:
            shuffled[idx] = values[rng.permutation(idx)]
        work[col] = shuffled
        y1, X1 = _design(work, [col], year_fe)
        out[b] = r2_adj_within(y1, X1, g) - base
    return out


def cluster_inference(y: np.ndarray, X: np.ndarray, clusters: np.ndarray, n_boot: int, seed: int):
    """OLS on the demeaned model; CR1 SEs and wild cluster bootstrap-t 95% CIs (Webb, WCU)."""
    n, k = X.shape
    XtX_inv = np.linalg.pinv(X.T @ X)
    beta = XtX_inv @ X.T @ y
    resid = y - X @ beta
    labels, cl = np.unique(clusters, return_inverse=True)
    G = len(labels)
    scale = G / (G - 1) * (n - 1) / (n - k)
    S = np.zeros((G, k))
    H = np.zeros((G, k, k))
    for g in range(G):
        m = cl == g
        S[g] = X[m].T @ resid[m]
        H[g] = X[m].T @ X[m]
    se = np.sqrt(np.clip(np.diag(scale * XtX_inv @ (S.T @ S) @ XtX_inv), 0, None))

    rng = np.random.default_rng(seed)
    v = WEBB[rng.integers(0, 6, size=(n_boot, G))]           # B x G
    d = (v @ S) @ XtX_inv.T                                   # B x k: beta* - beta
    # cluster scores of bootstrap residuals: v_g S_g - H_g d
    scores = v[:, :, None] * S[None] - np.einsum("gij,bj->bgi", H, d)
    meat = np.einsum("bgi,bgj->bij", scores, scores)
    var = scale * np.einsum("ij,bjk,kl->bil", XtX_inv, meat, XtX_inv)
    se_b = np.sqrt(np.clip(np.diagonal(var, axis1=1, axis2=2), 1e-300, None))
    t = d / se_b
    q_lo, q_hi = np.quantile(t, [0.025, 0.975], axis=0)
    lo = beta - q_hi * se
    hi = beta - q_lo * se
    return beta, se, lo, hi


def _sample(df: pd.DataFrame, cols: Sequence[str]) -> pd.DataFrame:
    s = df.dropna(subset=["log_index", "country", *cols])
    return s.loc[s.groupby("city")["year"].transform("size") >= 2].reset_index(drop=True)


def block_tests(df: pd.DataFrame, data_version: str, n_perm: int, n_boot: int, seed: int) -> list[dict]:
    rows = []
    for block, col in BLOCKS:
        sample = _sample(df, [col])
        for model in MODELS:
            year_fe = model == "M-nam"
            row = _base_row(block, col, model, "phep_thu", sample, data_version)
            if len(sample) < MIN_ROWS or sample["city"].nunique() < MIN_CITIES:
                row["ket_luan"] = "khong_du_du_lieu"
                rows.append(row)
                continue
            base, full = _gain(sample, [col], year_fe)
            gain = full - base
            perm = permutation_gains(sample, col, year_fe, n_perm, seed)
            q95 = float(np.quantile(perm, 0.95))
            y, X = _design(sample, [col], year_fe)
            beta, se, lo, hi = cluster_inference(y, X, sample["country"].to_numpy(), n_boot, seed)
            row.update(
                r2_adj_nen=base, r2_adj_khoi=full, muc_tang=gain, muc_tang_hoan_vi_q95=q95,
                p_hoan_vi=(1 + int((perm >= gain).sum())) / (n_perm + 1),
                he_so=beta[0], se_cr1=se[0], ci95_thap=lo[0], ci95_cao=hi[0],
                ket_luan="giai_thich_duoc" if gain >= MIN_GAIN and gain > q95 else "khong_du_chac",
            )
            rows.append(row)
    return rows


def all_blocks(df: pd.DataFrame, data_version: str, n_boot: int, seed: int) -> list[dict]:
    """Descriptive model with the four blocks on their common sample."""
    cols = [c for _, c in BLOCKS]
    sample = _sample(df, cols)
    rows = []
    if len(sample) < MIN_ROWS or sample["city"].nunique() < MIN_CITIES:
        return rows
    for model in MODELS:
        year_fe = model == "M-nam"
        base, full = _gain(sample, cols, year_fe)
        y, X = _design(sample, cols, year_fe)
        beta, se, lo, hi = cluster_inference(y, X, sample["country"].to_numpy(), n_boot, seed)
        for j, (block, col) in enumerate(BLOCKS):
            row = _base_row(block, col, model, "mo_ta_4_khoi", sample, data_version)
            row.update(r2_adj_nen=base, r2_adj_khoi=full, muc_tang=full - base,
                       he_so=beta[j], se_cr1=se[j], ci95_thap=lo[j], ci95_cao=hi[j], ket_luan="chi_mo_ta")
            rows.append(row)
    return rows


def _base_row(block, col, model, kind, sample, data_version):
    row = dict.fromkeys(RESULT_COLUMNS)
    row.update(khoi=block, bien=col, mo_hinh=model, loai=kind, n_dong=len(sample),
               n_thanh_pho=sample["city"].nunique(), n_nuoc=sample["country"].nunique(),
               data_version=data_version)
    return row


# ---------- figures ----------

def plot_results(results: pd.DataFrame, output: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    tests = results.loc[results["loai"] == "phep_thu"].dropna(subset=["muc_tang"])
    if tests.empty:
        return
    blocks = [b for b, _ in BLOCKS if b in set(tests["khoi"])]
    x = np.arange(len(blocks))
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    for offset, model in ((-0.2, "M-chinh"), (0.2, "M-nam")):
        t = tests.loc[tests["mo_hinh"] == model].set_index("khoi").reindex(blocks)
        axes[0].bar(x + offset, t["muc_tang"], width=0.4, label=model)
        axes[0].scatter(x + offset, t["muc_tang_hoan_vi_q95"], marker="_", s=300, color="black")
        err = np.vstack([t["he_so"] - t["ci95_thap"], t["ci95_cao"] - t["he_so"]])
        axes[1].errorbar(x + offset, t["he_so"], yerr=err, fmt="o", capsize=4, label=model)
    axes[0].axhline(MIN_GAIN, color="grey", linestyle="--", linewidth=1)
    axes[0].set_title("Mức tăng R² hiệu chỉnh\n(vạch đen: phân vị 95% hoán vị; nét đứt: 0,05)")
    axes[1].axhline(0, color="grey", linewidth=1)
    axes[1].set_title("Độ co giãn\n(khoảng tin cậy 95% wild cluster bootstrap)")
    for ax in axes:
        ax.set_xticks(x, blocks)
        ax.legend()
    fig.tight_layout()
    fig.savefig(output / "hinh_f10_khoi.png", dpi=150)
    plt.close(fig)


# ---------- CLI ----------

def run(args: argparse.Namespace) -> tuple[int, str]:
    index = pd.read_csv(args.index)
    context = pd.read_csv(args.context)
    if index.empty:
        return EXIT_SKIP, "skipped: empty city index"
    versions = index["data_version"].dropna().unique()
    data_version = str(versions[0]) if len(versions) == 1 else file_fingerprint(args.traffic)
    args.output.mkdir(parents=True, exist_ok=True)

    panel = series_panel(args.traffic, args.review)
    decomp = variance_decomposition(panel, file_fingerprint(args.traffic))
    decomp.to_csv(args.output / "phan_ra_phuong_sai.csv", index=False, encoding="utf-8")

    df = regression_table(index, context)
    rows = block_tests(df, data_version, args.n_perm, args.n_boot, args.seed)
    rows += all_blocks(df, data_version, args.n_boot, args.seed)
    results = pd.DataFrame(rows, columns=RESULT_COLUMNS)
    num = results.select_dtypes("number").columns.difference(["n_dong", "n_thanh_pho", "n_nuoc"])
    results[num] = results[num].round(6)
    results.to_csv(args.output / "ket_qua_f10.csv", index=False, encoding="utf-8")
    plot_results(results, args.output)
    tests = results.loc[results["loai"] == "phep_thu"]
    summary = ", ".join(f"{r.khoi}/{r.mo_hinh}={r.ket_luan}" for r in tests.itertuples())
    return EXIT_OK, f"drivers ok: data_version={data_version}; {summary}"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m assets.drivers", description="F10: drivers of annual traffic change")
    p.add_argument("--traffic", type=Path, required=True, help="traffic_clean.parquet")
    p.add_argument("--review", type=Path, default=None, help="F5 station_review.parquet (drops khong_nen_dung)")
    p.add_argument("--index", type=Path, required=True, help="chi_so_thanh_pho_nam.csv")
    p.add_argument("--context", type=Path, required=True, help="city_year_context.csv")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--n-perm", type=int, default=N_PERM)
    p.add_argument("--n-boot", type=int, default=N_BOOT)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        code, message = run(args)
    except Exception as exc:
        print(f"drivers error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    print(message)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
