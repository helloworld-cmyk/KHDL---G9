"""Train and use a grouped-split model for observed AADT traffic counts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from threadpoolctl import threadpool_limits


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA = ROOT / "harmonized_traffic_data" / "traffic_clean.parquet"
DEFAULT_OUTPUT = ROOT / "outputs" / "model"
FEATURES = [
    "city", "year", "direction", "flow_scope", "osm_type", "osm_lanes",
    "osm_maxspeed", "lon", "lat", "osm_oneway_implied",
]
CATEGORICAL = ["city", "direction", "flow_scope", "osm_type", "osm_oneway_implied"]
NUMERIC = [c for c in FEATURES if c not in CATEGORICAL]


def load_training_data(path: Path) -> pd.DataFrame:
    df = pd.read_parquet(path)
    required = {"city", "location_id", "year", "metric_type", "value", "data_kind", "ml_label_ok"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Dataset is missing required columns: {sorted(missing)}")

    # AADT excludes AAWT, weekday proxies, modelled values, and provider estimates.
    keep = df["ml_label_ok"].fillna(False) & (df["metric_type"] == "AADT") & (df["data_kind"] == "observed")
    if "months_covered" in df:
        keep &= df["months_covered"].isna() | (df["months_covered"] >= 9)
    df = df.loc[keep].copy()
    missing_features = set(FEATURES) - set(df.columns)
    if missing_features:
        raise ValueError(f"Dataset is missing model features: {sorted(missing_features)}")
    df = df.dropna(subset=["value", "city", "location_id"])
    df = df[df["value"].between(2, 200_000)].copy()
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    for col in NUMERIC:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    for col in CATEGORICAL:
        df[col] = df[col].astype("string").fillna("Unknown").astype(str)
    df["osm_oneway_implied"] = df["osm_oneway_implied"].map({True: "yes", False: "no"}).fillna("Unknown")
    return df


def make_pipeline(seed: int) -> Pipeline:
    numeric = Pipeline([
        ("imputer", SimpleImputer(strategy="median", add_indicator=True)),
    ])
    categorical = Pipeline([
        ("imputer", SimpleImputer(strategy="constant", fill_value="Unknown")),
        ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
    ])
    prep = ColumnTransformer([
        ("numeric", numeric, NUMERIC),
        ("categorical", categorical, CATEGORICAL),
    ])
    return Pipeline([
        ("preprocess", prep),
        ("model", HistGradientBoostingRegressor(
            max_iter=80, max_leaf_nodes=15, l2_regularization=1.0,
            random_state=seed,
        )),
    ])


def calculate_metrics(y_true: np.ndarray, log_pred: np.ndarray, smearing_factor: float = 1.0) -> dict:
    pred = np.maximum(10 ** log_pred * smearing_factor, 0)
    return {
        "mae_vehicles_per_day": float(mean_absolute_error(y_true, pred)),
        "rmse_vehicles_per_day": float(np.sqrt(mean_squared_error(y_true, pred))),
        "r2_original_scale": float(r2_score(y_true, pred)),
        "r2_log10_scale": float(r2_score(np.log10(y_true), log_pred)),
    }


def train(data_path: Path, output_dir: Path, seed: int = 42, test_size: float = 0.2) -> dict:
    df = load_training_data(data_path)
    if df["location_id"].nunique() < 2:
        raise ValueError("At least two distinct locations are required for grouped train/test split")
    groups = df["city"].astype(str) + "::" + df["location_id"].astype(str)
    splitter = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=seed)
    train_idx, test_idx = next(splitter.split(df, groups=groups))
    train_df, test_df = df.iloc[train_idx], df.iloc[test_idx]
    x_train, x_test = train_df[FEATURES], test_df[FEATURES]
    y_train = np.log10(train_df["value"].to_numpy())
    y_test = test_df["value"].to_numpy()

    model = make_pipeline(seed)
    # Limit OpenMP workers so sklearn does not try to create denied workers
    # in constrained Windows/Jupyter environments.
    with threadpool_limits(limits=1):
        model.fit(x_train, y_train)
        train_log_predictions = model.predict(x_train)
        predictions = model.predict(x_test)
    # Duan smearing corrects the downward retransformation bias from exponentiating
    # log-scale predictions. It is estimated on train only, never on the held-out test.
    smearing_factor = float(np.mean(10 ** (y_train - train_log_predictions)))
    metrics = calculate_metrics(y_test, predictions, smearing_factor)
    baseline_log = np.full(len(test_df), np.median(y_train))
    baseline = calculate_metrics(y_test, baseline_log)

    output_dir.mkdir(parents=True, exist_ok=True)
    model_path = output_dir / "aadt_model.joblib"
    joblib.dump({"pipeline": model, "features": FEATURES, "target_transform": "log10",
                 "smearing_factor": smearing_factor}, model_path)
    prediction_frame = test_df[["city", "location_id", "year", "direction", "metric_type", "flow_scope", "value"]].copy()
    prediction_frame = prediction_frame.rename(columns={"value": "actual_aadt"})
    prediction_frame["predicted_aadt"] = 10 ** predictions * smearing_factor
    prediction_frame.to_csv(output_dir / "test_predictions.csv", index=False)

    report = {
        "target": "observed AADT (vehicles/day)",
        "data_file": str(data_path.relative_to(ROOT) if data_path.is_relative_to(ROOT) else data_path),
        "filter": "ml_label_ok; metric_type=AADT; data_kind=observed; >=9 covered months when known",
        "split": "GroupShuffleSplit by city + location_id; all years for a location stay in one split",
        "seed": seed,
        "n_rows": int(len(df)),
        "n_train_rows": int(len(train_idx)),
        "n_test_rows": int(len(test_idx)),
        "n_train_locations": int(groups.iloc[train_idx].nunique()),
        "n_test_locations": int(groups.iloc[test_idx].nunique()),
        "features": FEATURES,
        "model": "HistGradientBoostingRegressor, trained on log10(AADT)",
        "retransformation_smearing_factor": smearing_factor,
        "model_metrics": metrics,
        "median_baseline_metrics": baseline,
        "model_file": model_path.name,
    }
    (output_dir / "metrics.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def predict(model_path: Path, input_csv: Path, output_csv: Path) -> None:
    bundle = joblib.load(model_path)
    frame = pd.read_csv(input_csv)
    missing = set(bundle["features"]) - set(frame.columns)
    if missing:
        raise ValueError(f"Input CSV is missing features: {sorted(missing)}")
    values = np.maximum(10 ** bundle["pipeline"].predict(frame[bundle["features"]])
                        * bundle.get("smearing_factor", 1.0), 0)
    result = frame.copy()
    result["predicted_aadt"] = values
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(output_csv, index=False)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA, help="Input traffic_clean.parquet")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--test-size", type=float, default=0.2)
    parser.add_argument("--predict-csv", type=Path, help="Predict rows in a CSV using a saved model")
    parser.add_argument("--model", type=Path, help="Saved aadt_model.joblib for --predict-csv")
    parser.add_argument("--prediction-output", type=Path, help="Output CSV for --predict-csv")
    args = parser.parse_args()
    if args.predict_csv:
        if not args.model or not args.prediction_output:
            parser.error("--predict-csv requires --model and --prediction-output")
        predict(args.model, args.predict_csv, args.prediction_output)
        print(f"Predictions saved to {args.prediction_output}")
    else:
        report = train(args.data, args.output_dir, args.seed, args.test_size)
        print(json.dumps(report, indent=2, ensure_ascii=False))
        print(f"\nArtifacts saved to {args.output_dir}")


if __name__ == "__main__":
    main()
