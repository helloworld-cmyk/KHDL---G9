"""MA-2.5: paired D1 feature-block evaluation on fixed training folds.

The fixed pipeline test locations are excluded. Baseline and candidate for each
block are evaluated on identical complete-case rows and identical folds.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from threadpoolctl import threadpool_limits

from assets import f1_cv, train_traffic_model as trainer

ROOT = Path(__file__).resolve().parents[1]

BLOCKS = {
    "population_station": ["pop_500m", "pop_1km", "pop_density_1km"],
    "poi_station": ["poi_500m"],
    "station_package": ["pop_500m", "pop_1km", "pop_density_1km", "poi_500m"],
    "city_package": ["population", "cars_per_1000", "gdp_per_capita_real"],
}

def _pipeline(features: list[str], seed: int = 42) -> Pipeline:
    numeric = [c for c in features if c not in trainer.CATEGORICAL]
    prep = ColumnTransformer([
        ("numeric", SimpleImputer(strategy="median", add_indicator=True), numeric),
        ("categorical", Pipeline([
            ("imputer", SimpleImputer(strategy="constant", fill_value="Unknown")),
            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]), trainer.CATEGORICAL),
    ])
    return Pipeline([("preprocess", prep), ("model", HistGradientBoostingRegressor(
        max_iter=80, max_leaf_nodes=15, l2_regularization=1.0, random_state=seed,
    ))])


def prepare(data_path: Path, ml_dir: Path, context_path: Path,
            city_context_path: Path | None = None) -> tuple[pd.DataFrame, pd.DataFrame, str]:
    df = trainer.load_training_data(data_path).reset_index(drop=True)
    fixed = pd.read_csv(ml_dir / "test_locations.csv", dtype={"city": str, "location_id": str})
    test_keys = set(fixed.city + "::" + fixed.location_id)
    keys = df.city.astype(str) + "::" + df.location_id.astype(str)
    df = df.loc[~keys.isin(test_keys)].copy().reset_index(drop=True)
    summary = json.loads((ml_dir / "train_summary.json").read_text(encoding="utf-8"))
    if len(df) != int(summary["n_train_rows"]):
        raise ValueError("Training rows differ from the locked train split")

    data_ver = trainer.data_fingerprint(data_path)
    context = pd.read_parquet(context_path)
    if context.duplicated(["city", "location_id"]).any():
        raise ValueError("station_context must have one row per city/location")
    if context.data_version.nunique() != 1 or context.data_version.iloc[0] != data_ver:
        raise ValueError("station_context data_version does not match traffic input fingerprint")
    df = df.merge(context.drop(columns=["lon", "lat"], errors="ignore"),
                  on=["city", "location_id"], how="left", validate="many_to_one")
    if df["pop_year"].isna().any():
        raise ValueError("Some training rows have no station context")

    # Ghép dữ liệu cấp thành phố thật (chỉ lấy đúng cặp city, year)
    if city_context_path is not None and city_context_path.exists():
        city_ctx = (pd.read_parquet(city_context_path)
                    if city_context_path.suffix == ".parquet"
                    else pd.read_csv(city_context_path))
        city_cols = ["city", "year", "population", "cars_per_1000", "gdp_per_capita_real"]
        city_ctx = city_ctx[city_cols].dropna().drop_duplicates(["city", "year"])
        city_ctx["city"] = city_ctx["city"].astype(str)
        city_ctx["year"] = city_ctx["year"].astype(int)
        df["year"] = df["year"].astype(int)
        df = df.merge(city_ctx, on=["city", "year"], how="left", validate="many_to_one")

    if "osmid" not in df:
        raw = pd.read_parquet(data_path, columns=["city", "location_id", "osmid"])
        raw = raw.drop_duplicates(["city", "location_id"])
        df = df.merge(raw, on=["city", "location_id"], how="left", validate="many_to_one")
    stations = df[["city", "location_id", "osmid", "lon", "lat", "osm_type"]].drop_duplicates(
        ["city", "location_id"])
    fold = f1_cv.make_folds(stations)
    fold["_key"] = fold.city.astype(str) + "::" + fold.location_id.astype(str)
    lookup = fold.set_index("_key")[["fold", "fold_loco"]]
    df["_key"] = df.city.astype(str) + "::" + df.location_id.astype(str)
    for col in ("fold", "fold_loco"):
        df[col] = df._key.map(lookup[col]).astype(int)
    return df, fold, data_ver

def evaluate(df: pd.DataFrame, blocks: dict[str, list[str]] = BLOCKS,
             modes: tuple[str, ...] = ("spatial", "loco")) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows, paired = [], []
    for block, additions in blocks.items():
        print(f"=== Running block: {block} ===", flush=True)
        missing = set(additions) - set(df.columns)
        if missing:
            raise ValueError(f"Missing {block} columns: {sorted(missing)}")
        eligible = df[additions].notna().all(axis=1)
        part = df.loc[eligible].copy()
        if part.empty:
            continue
        feature_count = int(part[["city", "location_id"]].drop_duplicates().shape[0])
        for mode in modes:
            print(f"  -> Mode: {mode}", flush=True)
            fold_col = "fold" if mode == "spatial" else "fold_loco"
            for fold_id in sorted(part[fold_col].unique()):
                val = part[part[fold_col] == fold_id]
                fit = part[part[fold_col] != fold_id]
                if val.empty or fit.empty:
                    continue
                y_fit = np.log10(fit.value.to_numpy(float))
                y_val = np.log10(val.value.to_numpy(float))
                scores = {}
                for label, features in (("baseline", trainer.FEATURES),
                                        ("candidate", trainer.FEATURES + additions)):
                    model = _pipeline(features, seed=42)
                    model.fit(fit[features], y_fit)
                    pred = model.predict(val[features])
                    scores[label] = float(np.mean(np.abs(y_val - pred)))
                d = scores["candidate"] - scores["baseline"]
                fold_label = str(int(fold_id))
                city = str(val.city.iloc[0]) if mode == "loco" else None
                record = {"block": block, "evaluation": mode, "fold": fold_label,
                          "city": city, "n_rows": len(val),
                          "n_locations": val[["city", "location_id"]].drop_duplicates().shape[0],
                          "mae_baseline_log10": scores["baseline"],
                          "mae_candidate_log10": scores["candidate"], "d_mae_log10": d}
                rows.append(record)
                paired.append(record)
        # Store the complete-case denominator once per block.
        for row in rows:
            if row["block"] == block:
                row["eligible_rows_block"] = len(part)
                row["eligible_locations_block"] = feature_count
    print("=== Evaluation complete! ===", flush=True)
    return pd.DataFrame(rows), pd.DataFrame(paired)


def summarize(results: pd.DataFrame) -> pd.DataFrame:
    out = []
    for (block, mode), group in results.groupby(["block", "evaluation"], sort=False):
        delta = group.d_mae_log10.to_numpy(float)
        out.append({"block": block, "evaluation": mode, "n_folds": len(group),
                    "mean_d_mae_log10": float(delta.mean()),
                    "sd_d_mae_log10": float(np.std(delta, ddof=1)) if len(delta) > 1 else None,
                    "eligible_rows_block": int(group.eligible_rows_block.iloc[0]),
                    "eligible_locations_block": int(group.eligible_locations_block.iloc[0]),
                    "status": "evaluated"})
    return pd.DataFrame(out)

def append_to_danh_gia(summary: pd.DataFrame, folds: pd.DataFrame,
                       danh_gia_path: Path, model_tag: str, data_ver: str) -> None:
    new_rows = []
    for block in summary["block"].unique():
        sub_sum = summary[summary["block"] == block]
        sub_fold = folds[folds["block"] == block]
        sp = sub_sum[sub_sum["evaluation"] == "spatial"].iloc[0]
        lo = sub_sum[sub_sum["evaluation"] == "loco"].iloc[0]
        lo_folds = sub_fold[sub_fold["evaluation"] == "loco"]

        n_cities = int(lo["n_folds"])
        better_cities = int((lo_folds["d_mae_log10"] < 0).sum())
        worse_cities = int((lo_folds["d_mae_log10"] > 0).sum())

        # Áp dụng đúng luật giữ Mục 4 PREREG_D1
        if block == "city_package":
            if n_cities < 5:
                verdict = f"chua_du_du_lieu ({n_cities} thanh pho < 5)"
            elif (-lo["mean_d_mae_log10"] >= lo["sd_d_mae_log10"]) and (sp["mean_d_mae_log10"] <= 0):
                verdict = "dat_luat_giu"
            else:
                verdict = "khong_dat"
        elif block == "station_package":
            if n_cities < 3:
                verdict = "chua_du_du_lieu"
            elif (-sp["mean_d_mae_log10"] >= sp["sd_d_mae_log10"]) and (worse_cities <= n_cities / 2):
                verdict = "dat_luat_giu"
            else:
                verdict = "khong_dat"
        else:
            verdict = "phan_tich_dong_gop"

        for _, r in sub_sum.iterrows():
            method = f"D1_M3_{model_tag}_{r['evaluation']}_{block}"
            new_rows.append({
                "chuc_nang": "D1",
                "thanh_pho": f"ALL ({int(r['n_folds'])} folds)",
                "phuong_phap": method,
                "thuoc_do": "mean_d_mae_log10",
                "gia_tri": round(float(r["mean_d_mae_log10"]), 6),
                "khoang_tin_cay": f"sd={r['sd_d_mae_log10']:.6f}; worse={worse_cities}/{n_cities}",
                "ket_luan": verdict,
                "data_version": data_ver,
            })

    df_new = pd.DataFrame(new_rows)
    if danh_gia_path.exists():
        df_old = pd.read_csv(danh_gia_path)
        # danh_gia.csv is a shared append-only ledger. Never replace prior rows:
        # append only unseen method/data-version pairs and reject conflicting reruns.
        keys = ["phuong_phap", "data_version"]
        existing = df_old.drop_duplicates(keys).set_index(keys)
        additions = []
        for row in df_new.to_dict("records"):
            key = (row["phuong_phap"], row["data_version"])
            if key not in existing.index:
                additions.append(row)
                continue
            prior = existing.loc[key]
            if isinstance(prior, pd.DataFrame):
                prior = prior.iloc[0]
            for column in ("thanh_pho", "thuoc_do", "gia_tri", "khoang_tin_cay", "ket_luan"):
                old_value = "" if pd.isna(prior[column]) else str(prior[column])
                new_value = "" if pd.isna(row[column]) else str(row[column])
                if old_value != new_value:
                    raise ValueError(
                        f"Conflicting append-only result for {key}; preserve the old row "
                        "and use a new method/data version for a new analysis"
                    )
        df_out = pd.concat([df_old, pd.DataFrame(additions)], ignore_index=True)
    else:
        df_out = df_new
    df_out.to_csv(danh_gia_path, index=False)

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "harmonized_traffic_data/traffic_clean.parquet")
    parser.add_argument("--ml-dir", type=Path, default=ROOT / "outputs/ml")
    parser.add_argument("--context", type=Path, default=ROOT / "outputs/context/station_context.parquet")
    parser.add_argument("--city-context", type=Path, default=ROOT / "outputs/context/city_year_context.csv")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "outputs/context")
    args = parser.parse_args()
    frame, _, data_ver = prepare(args.data, args.ml_dir, args.context, args.city_context)
    result, _ = evaluate(frame)
    summary = summarize(result)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    folds_path = args.output_dir / "d1_m3_folds.csv"
    summary_path = args.output_dir / "d1_m3_summary.csv"

    if folds_path.exists():
        old_folds = pd.read_csv(folds_path)
        old_folds = old_folds[old_folds["block"] != "city_package"]
        result = pd.concat([old_folds, result], ignore_index=True)

    if summary_path.exists():
        old_summary = pd.read_csv(summary_path)
        old_summary = old_summary[old_summary["block"] != "city_package"]
        summary = pd.concat([old_summary, summary], ignore_index=True)

    result.to_csv(folds_path, index=False)
    summary.to_csv(summary_path, index=False)
    append_to_danh_gia(summary, result, args.output_dir / "danh_gia.csv", model_tag="HGB", data_ver=data_ver)
    print(summary.to_string(index=False))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
