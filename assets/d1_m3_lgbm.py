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
import lightgbm as lgb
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

    model = lgb.LGBMRegressor(
        objective="regression",
        num_leaves=31,
        min_child_samples=50,
        n_estimators=200,
        learning_rate=0.05,
        subsample=0.8,
        subsample_freq=1,
        colsample_bytree=0.8,
        random_state=seed,
        n_jobs=-1,
        verbose=-1,
    )

    return Pipeline([
        ("preprocess", prep),
        ("model", model),
    ])


def prepare(data_path: Path, ml_dir: Path, context_path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    df = trainer.load_training_data(data_path).reset_index(drop=True)
    fixed = pd.read_csv(ml_dir / "test_locations.csv", dtype={"city": str, "location_id": str})
    test_keys = set(fixed.city + "::" + fixed.location_id)
    keys = df.city.astype(str) + "::" + df.location_id.astype(str)
    df = df.loc[~keys.isin(test_keys)].copy().reset_index(drop=True)
    summary = json.loads((ml_dir / "train_summary.json").read_text(encoding="utf-8"))
    if len(df) != int(summary["n_train_rows"]):
        raise ValueError("Training rows differ from the locked train split")
    context = pd.read_parquet(context_path)
    if context.duplicated(["city", "location_id"]).any():
        raise ValueError("station_context must have one row per city/location")
    if context.data_version.nunique() != 1 or context.data_version.iloc[0] != trainer.data_fingerprint(data_path):
        raise ValueError("station_context data_version does not match traffic input fingerprint")
    df = df.merge(context.drop(columns=["lon", "lat"], errors="ignore"),
                  on=["city", "location_id"], how="left", validate="many_to_one")
    if df["pop_year"].isna().any():
        raise ValueError("Some training rows have no station context")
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
    return df, fold


def evaluate(df: pd.DataFrame, blocks: dict[str, list[str]] = BLOCKS,
             modes: tuple[str, ...] = ("spatial", "loco")) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows, paired = [], []
    for block, additions in blocks.items():
        missing = set(additions) - set(df.columns)
        if missing:
            raise ValueError(f"Missing {block} columns: {sorted(missing)}")
        eligible = df[additions].notna().all(axis=1)
        part = df.loc[eligible].copy()
        if part.empty:
            continue
        feature_count = int(part[["city", "location_id"]].drop_duplicates().shape[0])
        for mode in modes:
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
                    with threadpool_limits(limits=1):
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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "harmonized_traffic_data/traffic_clean.parquet")
    parser.add_argument("--ml-dir", type=Path, default=ROOT / "outputs/ml")
    parser.add_argument("--context", type=Path, default=ROOT / "outputs/context/station_context.parquet")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "outputs/context")
    args = parser.parse_args()
    frame, _ = prepare(args.data, args.ml_dir, args.context)
    result, _ = evaluate(frame)
    summary = summarize(result)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    result.to_csv(args.output_dir / "d1_m3_lgbm_folds.csv", index=False)
    summary.to_csv(args.output_dir / "d1_m3_lgbm_summary.csv", index=False)
    print(summary.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
