"""Team 2 EDA pipeline module.

Extracts the canonical EDA table (``by_city_road_type``) and statistical tests
(Q1 Kruskal-Wallis and Q3 Spearman with bootstrap CIs) into a standalone CLI
command for the automated pipeline.

Run from the repository root::

    python -m assets.eda --input harmonized_traffic_data/traffic_clean.parquet --output outputs/eda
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
from scipy import stats

EXIT_OK = 0
EXIT_SKIP = 10
EXIT_ERROR = 1

DEFAULT_SEED = 42
DEFAULT_N_BOOT = 2000

REQUIRED_COLUMNS = (
    "city",
    "location_id",
    "direction",
    "metric_type",
    "value",
    "ml_label_ok",
    "months_covered",
    "flow_scope",
    "osm_type",
    "osm_lanes",
    "osm_maxspeed",
    "osm_oneway_implied",
    "year",
)
KEY_COLS = ["city", "location_id", "direction", "metric_type"]
Q3_FLOW_SCOPES = ("whole_road", "one_direction", "both_on_oneway_way")
Q3_FEATURES = ("osm_lanes", "osm_maxspeed")
Q3_ROAD_TYPES = ("motorway", "trunk", "primary", "secondary", "tertiary", "residential")


def compute_data_version(path: Path) -> str:
    """Return the first 12 hex characters of the SHA-256 digest of ``path``."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()[:12]


def build_analysis_dataset(clean: pd.DataFrame) -> pd.DataFrame:
    """Filter valid AADT/AAWT rows and aggregate to one row per location-direction-metric."""
    cov_mask = clean["months_covered"].isna() | (clean["months_covered"] >= 9)
    ml_mask = clean["ml_label_ok"].fillna(False).astype(bool)
    filtered = clean[
        ml_mask & cov_mask & clean["metric_type"].isin(["AADT", "AAWT"])
    ].copy()
    if filtered.empty:
        return pd.DataFrame()

    return filtered.groupby(KEY_COLS, as_index=False, dropna=False).agg(
        value=("value", "median"),
        flow_scope=("flow_scope", "first"),
        osm_type=("osm_type", "first"),
        osm_lanes=("osm_lanes", "first"),
        osm_maxspeed=("osm_maxspeed", "first"),
        osm_oneway_implied=("osm_oneway_implied", "first"),
        n_years=("year", "count"),
        year_min=("year", "min"),
        year_max=("year", "max"),
    )


def build_by_city_road_type(df: pd.DataFrame) -> list[dict[str, Any]]:
    """Build descriptive statistics grouped by (city, metric_type, flow_scope, osm_type)."""
    records: list[dict[str, Any]] = []
    group_cols = ["city", "metric_type", "flow_scope", "osm_type"]
    for (city, metric_type, flow_scope, osm_type), group in df.groupby(group_cols, dropna=False):
        values = group["value"].dropna().to_numpy()
        if len(values) == 0:
            continue
        p10, p25, p75, p90 = np.percentile(values, [10, 25, 75, 90])
        y_min = int(group["year_min"].min())
        y_max = int(group["year_max"].max())
        year_window = f"{y_min}-{y_max}" if y_min != y_max else f"{y_min}"
        records.append(
            {
                "city": str(city),
                "metric_type": str(metric_type),
                "flow_scope": str(flow_scope) if pd.notna(flow_scope) else None,
                "osm_type": str(osm_type) if pd.notna(osm_type) else None,
                "year_window": year_window,
                "n_locations": int(group["location_id"].nunique()),
                "n_observations": int(len(group)),
                "mean": round(float(np.mean(values)), 2),
                "median": round(float(np.median(values)), 2),
                "iqr": round(float(p75 - p25), 2),
                "p10": round(float(p10), 2),
                "p90": round(float(p90), 2),
                "missing_lanes_rate": round(float(group["osm_lanes"].isna().mean()), 4),
                "missing_maxspeed_rate": round(float(group["osm_maxspeed"].isna().mean()), 4),
            }
        )
    return records


def _apply_bh_and_format(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Apply Benjamini-Hochberg FDR adjustment and normalize output keys."""
    if not records:
        return []
    p_adjs = stats.false_discovery_control([r["p_raw"] for r in records], method="bh")
    formatted: list[dict[str, Any]] = []
    for rec, padj in zip(records, p_adjs):
        formatted.append(
            {
                "name": rec["name"],
                "city": rec["city"],
                "metric_type": rec["metric_type"],
                "flow_scope": rec["flow_scope"],
                "statistic": rec["statistic"],
                "effect_size": rec["effect_size"],
                "effect_size_name": rec["effect_size_name"],
                "ci_low": rec.get("ci_low"),
                "ci_high": rec.get("ci_high"),
                "p_adj": float(padj),
                "n": rec["n"],
            }
        )
    return formatted


def run_kruskal_single(
    df_sub: pd.DataFrame,
    city_label: str,
    metric_type: str,
    scope_label: str,
) -> dict[str, Any] | None:
    """Run a single Kruskal-Wallis test across road types with >= 5 observations."""
    d = df_sub[df_sub["osm_type"].notna() & df_sub["value"].notna()].copy()
    vc = d["osm_type"].value_counts()
    valid_types = vc[vc >= 5].index.tolist()
    d = d[d["osm_type"].isin(valid_types)]
    if len(valid_types) < 2 or np.unique(d["value"].to_numpy()).size < 2:
        return None

    groups = [grp["value"].to_numpy() for _, grp in d.groupby("osm_type")]
    h_stat, p_raw = stats.kruskal(*groups)
    n = len(d)
    eps2 = float(h_stat * (n + 1) / (n**2 - 1))
    return {
        "name": "kruskal_wallis_osm_type",
        "city": city_label,
        "metric_type": metric_type,
        "flow_scope": scope_label,
        "statistic": round(float(h_stat), 4),
        "effect_size": round(eps2, 4),
        "effect_size_name": "epsilon_squared",
        "ci_low": None,
        "ci_high": None,
        "p_raw": float(p_raw),
        "n": int(n),
    }


def run_q1_tests(aadt_df: pd.DataFrame, aawt_df: pd.DataFrame) -> list[dict[str, Any]]:
    """Run Q1 Kruskal-Wallis tests for Zurich checkpoint and each (city, flow_scope)."""
    kw_results: list[dict[str, Any]] = []

    zurich_aadt = aadt_df[aadt_df["city"] == "Zurich"]
    zurich_rec = run_kruskal_single(zurich_aadt, "Zurich", "AADT", "all_pooled")
    if zurich_rec is not None:
        kw_results.append(zurich_rec)

    for metric_name, m_df in (("AADT", aadt_df), ("AAWT", aawt_df)):
        if m_df.empty:
            continue
        for (city, f_scope), grp in m_df.groupby(["city", "flow_scope"]):
            rec = run_kruskal_single(grp, str(city), metric_name, str(f_scope))
            if rec is not None:
                kw_results.append(rec)

    return _apply_bh_and_format(kw_results)


def spearman_bootstrap(
    df_sub: pd.DataFrame,
    feature_col: str,
    n_boot: int = DEFAULT_N_BOOT,
    seed: int = DEFAULT_SEED,
) -> dict[str, Any] | None:
    """Compute Spearman rank correlation with percentile bootstrap 95% CI."""
    clean_sub = df_sub[["location_id", "value", feature_col]].dropna()
    n = len(clean_sub)
    if n < 10:
        return None

    y = clean_sub["value"].to_numpy()
    x = clean_sub[feature_col].to_numpy()
    if np.unique(x).size < 2 or np.unique(y).size < 2:
        return None

    rho, p_raw = stats.spearmanr(y, x)
    rng = np.random.default_rng(seed)
    boot_rhos = np.empty(n_boot)
    for b in range(n_boot):
        idx = rng.integers(0, n, size=n)
        if np.unique(x[idx]).size < 2 or np.unique(y[idx]).size < 2:
            boot_rhos[b] = np.nan
        else:
            boot_rhos[b] = stats.spearmanr(y[idx], x[idx]).statistic

    valid_boots = boot_rhos[~np.isnan(boot_rhos)]
    if len(valid_boots) == 0:
        ci_low, ci_high = None, None
    else:
        ci_l, ci_h = np.percentile(valid_boots, [2.5, 97.5])
        ci_low, ci_high = round(float(ci_l), 4), round(float(ci_h), 4)

    return {
        "rho": round(float(rho), 4),
        "p_raw": float(p_raw),
        "ci_low": ci_low,
        "ci_high": ci_high,
        "n": int(n),
    }


def _make_spearman_record(
    name: str,
    city: str,
    flow_scope: str,
    res: dict[str, Any],
) -> dict[str, Any]:
    return {
        "name": name,
        "city": city,
        "metric_type": "AADT",
        "flow_scope": flow_scope,
        "statistic": res["rho"],
        "effect_size": res["rho"],
        "effect_size_name": "spearman_rho",
        "ci_low": res["ci_low"],
        "ci_high": res["ci_high"],
        "p_raw": res["p_raw"],
        "n": res["n"],
    }


def run_q3_tests(
    aadt_df: pd.DataFrame,
    n_boot: int = DEFAULT_N_BOOT,
    seed: int = DEFAULT_SEED,
) -> list[dict[str, Any]]:
    """Run Q3 Spearman correlation tests on pooled AADT and stratified by osm_type."""
    if aadt_df.empty:
        return []

    q3_records: list[dict[str, Any]] = []
    zurich_df = aadt_df[aadt_df["city"] == "Zurich"]
    for feat in ("osm_maxspeed", "osm_lanes"):
        res = spearman_bootstrap(zurich_df, feat, n_boot=n_boot, seed=seed)
        if res is not None:
            q3_records.append(_make_spearman_record(f"spearman_{feat}", "Zurich", "all_pooled", res))

    for f_scope in Q3_FLOW_SCOPES:
        sub_sc = aadt_df[aadt_df["flow_scope"] == f_scope]
        if sub_sc.empty:
            continue
        for feat in Q3_FEATURES:
            res_pool = spearman_bootstrap(sub_sc, feat, n_boot=n_boot, seed=seed)
            if res_pool is not None:
                q3_records.append(
                    _make_spearman_record(f"spearman_{feat}", "ALL_AADT", f_scope, res_pool)
                )
            for rt in Q3_ROAD_TYPES:
                sub_rt = sub_sc[sub_sc["osm_type"] == rt]
                res_rt = spearman_bootstrap(sub_rt, feat, n_boot=n_boot, seed=seed)
                if res_rt is not None:
                    q3_records.append(
                        _make_spearman_record(
                            f"spearman_{feat}_within_{rt}", "ALL_AADT", f_scope, res_rt
                        )
                    )

    return _apply_bh_and_format(q3_records)


def run_eda(
    input_path: Path,
    output_dir: Path,
    seed: int = DEFAULT_SEED,
    n_boot: int = DEFAULT_N_BOOT,
) -> int:
    """Execute the EDA pipeline from ``input_path`` and write ``eda_summary.json``."""
    if not input_path.is_file():
        print(f"Input file not found: {input_path}", file=sys.stderr)
        return EXIT_ERROR

    clean = pd.read_parquet(input_path)
    missing_cols = [col for col in REQUIRED_COLUMNS if col not in clean.columns]
    if missing_cols:
        print(f"Missing required columns in {input_path}: {missing_cols}", file=sys.stderr)
        return EXIT_ERROR

    if clean.empty:
        print("Input parquet has 0 rows; skipping EDA")
        return EXIT_SKIP

    analysis_df = build_analysis_dataset(clean)
    if analysis_df.empty:
        print("No valid AADT/AAWT rows after filtering; skipping EDA")
        return EXIT_SKIP

    by_city_road_type = build_by_city_road_type(analysis_df)
    if not by_city_road_type:
        print("No non-empty city-road-type groups after aggregation; skipping EDA")
        return EXIT_SKIP

    aadt_df = analysis_df[analysis_df["metric_type"] == "AADT"].copy()
    aawt_df = analysis_df[analysis_df["metric_type"] == "AAWT"].copy()

    tests = run_q1_tests(aadt_df, aawt_df) + run_q3_tests(aadt_df, n_boot=n_boot, seed=seed)
    data_version = compute_data_version(input_path)

    payload = {
        "data_version": data_version,
        "by_city_road_type": by_city_road_type,
        "tests": tests,
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    out_path = output_dir / "eda_summary.json"
    with out_path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2, allow_nan=False)

    print(
        f"EDA summary written to {out_path} "
        f"(data_version={data_version}, rows={len(by_city_road_type)}, tests={len(tests)})"
    )
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for ``python -m assets.eda``."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Path to traffic_clean.parquet")
    parser.add_argument("--output", type=Path, required=True, help="Output directory for eda_summary.json")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="Random seed (default: 42)")
    parser.add_argument(
        "--n-boot", type=int, default=DEFAULT_N_BOOT, help="Bootstrap iterations for Q3 (default: 2000)"
    )
    args = parser.parse_args(argv)

    try:
        return run_eda(
            input_path=args.input,
            output_dir=args.output,
            seed=args.seed,
            n_boot=args.n_boot,
        )
    except Exception as exc:  # pragma: no cover - top-level CLI error boundary
        print(f"EDA failed: {exc}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
