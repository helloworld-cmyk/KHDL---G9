"""Train and use a grouped-split model for observed AADT traffic counts."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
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
DEFAULT_OUTPUT = ROOT / "outputs" / "ml"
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
    # Preserve the boolean signal before normalizing categorical values to strings.
    df["osm_oneway_implied"] = df["osm_oneway_implied"].map(
        {True: "yes", False: "no"}
    ).fillna("Unknown")
    for col in (name for name in CATEGORICAL if name != "osm_oneway_implied"):
        df[col] = df[col].astype("string").fillna("Unknown").astype(str)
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


def data_fingerprint(path: Path) -> str:
    """First 12 hex characters of the input file's SHA-256, as required by 3B.5."""
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()[:12]


def _numeric_domain(series: pd.Series, *, integer: bool = False) -> dict:
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        return {}
    cast = int if integer else float
    return {"min": cast(values.min()), "max": cast(values.max())}


def make_model_schema(train_df: pd.DataFrame, model_version: str,
                      version: str, trained_at: str) -> dict:
    """Describe exactly the ten model inputs and their observed training domains."""
    fields = {
        "city": {"type": "str", "required": True,
                 "allowed": sorted(train_df["city"].astype(str).unique().tolist())},
        "year": {"type": "int", "required": True,
                 **_numeric_domain(train_df["year"], integer=True)},
        "direction": {"type": "str", "required": False,
                      "allowed": sorted(train_df["direction"].astype(str).unique().tolist())},
        "flow_scope": {"type": "str", "required": True,
                       "allowed": sorted(train_df["flow_scope"].astype(str).unique().tolist())},
        "osm_type": {"type": "str", "required": True,
                     "allowed": sorted(train_df["osm_type"].astype(str).unique().tolist())},
        "osm_lanes": {"type": "float", "required": False,
                      **_numeric_domain(train_df["osm_lanes"]), "unit": "lanes"},
        "osm_maxspeed": {"type": "float", "required": False,
                         **_numeric_domain(train_df["osm_maxspeed"]), "unit": "km/h"},
        "osm_oneway_implied": {"type": "bool", "required": False},
        "lon": {"type": "float", "required": True, **_numeric_domain(train_df["lon"])},
        "lat": {"type": "float", "required": True, **_numeric_domain(train_df["lat"])},
    }
    return {
        "model_version": model_version,
        "target": "AADT",
        "target_unit": "vehicles_per_day",
        "data_version": version,
        "trained_at": trained_at,
        "fields": fields,
    }


def _location_keys(df: pd.DataFrame) -> pd.Series:
    return df["city"].astype(str) + "::" + df["location_id"].astype(str)


def _hash_split_is_test(key: str) -> bool:
    value = int(hashlib.sha256(key.encode("utf-8")).hexdigest(), 16)
    return value % 5 == 0


def _load_or_create_test_locations(df: pd.DataFrame, output_dir: Path,
                                   seed: int, test_size: float) -> set[str]:
    """Keep the original grouped holdout and deterministically assign unseen locations."""
    test_path = output_dir / "test_locations.csv"
    train_path = output_dir / "train_locations.csv"
    keys = _location_keys(df)
    current_keys = set(keys.unique())

    if test_path.exists():
        fixed = pd.read_csv(test_path, dtype={"city": str, "location_id": str})
        required = {"city", "location_id"}
        if not required.issubset(fixed.columns):
            raise ValueError("test_locations.csv must contain city,location_id columns")
        test_keys = set(fixed["city"] + "::" + fixed["location_id"])
        if train_path.exists():
            fixed_train = pd.read_csv(train_path, dtype={"city": str, "location_id": str})
            known_train_keys = set(fixed_train["city"] + "::" + fixed_train["location_id"])
        else:
            known_train_keys = set()
        known_keys = test_keys | known_train_keys
    else:
        if keys.nunique() < 2:
            raise ValueError("At least two distinct locations are required for grouped train/test split")
        splitter = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=seed)
        initial_train_idx, initial_test_idx = next(splitter.split(df, groups=keys))
        test_keys = set(keys.iloc[initial_test_idx].unique())
        known_train_keys = set(keys.iloc[initial_train_idx].unique())
        known_keys = test_keys | known_train_keys

    # New locations receive a deterministic assignment and stay on that side later.
    for key in current_keys - known_keys:
        city, location_id = key.split("::", 1)
        if _hash_split_is_test(f"{city}::{location_id}"):
            test_keys.add(key)
        else:
            known_train_keys.add(key)
    known_train_keys.update(current_keys - test_keys - known_train_keys)

    # Persist both sides: test_locations is the published contract; train_locations
    # lets future runs distinguish previously seen train stations from new stations.
    test_rows = pd.DataFrame([key.split("::", 1) for key in sorted(test_keys)],
                             columns=["city", "location_id"])
    train_rows = pd.DataFrame([key.split("::", 1) for key in sorted(known_train_keys)],
                              columns=["city", "location_id"])
    test_rows.to_csv(test_path, index=False)
    train_rows.to_csv(train_path, index=False)
    return test_keys


def _baseline_predictions(train_df: pd.DataFrame, test_df: pd.DataFrame) -> np.ndarray:
    """Median baseline by city/type; back off to type, then global median."""
    train = train_df.copy()
    train["_location_key"] = _location_keys(train)
    global_median = float(train["value"].median())
    city_type = train.groupby(["osm_type", "city"], dropna=False).agg(
        median=("value", "median"), locations=("_location_key", "nunique"))
    type_median = train.groupby("osm_type", dropna=False)["value"].median()

    output: list[float] = []
    for row in test_df[["osm_type", "city"]].itertuples(index=False):
        road_type, city = row
        group = city_type.loc[(road_type, city)] if (road_type, city) in city_type.index else None
        if group is not None and int(group["locations"]) >= 10:
            output.append(float(group["median"]))
        elif road_type in type_median.index:
            output.append(float(type_median.loc[road_type]))
        else:
            output.append(global_median)
    return np.asarray(output, dtype=float)


def _predict_bundle(bundle: dict, frame: pd.DataFrame) -> np.ndarray:
    log_pred = bundle["pipeline"].predict(frame[bundle["features"]])
    return np.maximum(10 ** log_pred * bundle.get("smearing_factor", 1.0), 0)


PREDICTION_KEYS = ["city", "location_id", "year", "direction", "metric_type"]


def write_predictions(df: pd.DataFrame, test_mask: pd.Series, bundle: dict,
                      model_version: str, version: str, output_dir: Path) -> Path:
    """Batch predictions of the active model for every valid label row (3B.5)."""
    frame = df[PREDICTION_KEYS + ["flow_scope", "value"]].rename(columns={"value": "actual_aadt"})
    with threadpool_limits(limits=1):
        frame["predicted_aadt"] = _predict_bundle(bundle, df)
    frame["split"] = np.where(test_mask.to_numpy(), "test", "train")
    frame["model_version"] = model_version
    frame["data_version"] = version
    path = output_dir / "predictions.parquet"
    frame.reset_index(drop=True).to_parquet(path, index=False)
    return path


def log_to_mlflow(summary: dict, metrics: dict, params: dict, candidate_bundle: dict,
                  candidate_schema: dict, active_schema: dict | None) -> str | None:
    """Log one training run when MLFLOW_TRACKING_URI is set; otherwise skip (3B.1)."""
    uri = os.environ.get("MLFLOW_TRACKING_URI")
    if not uri:
        return None
    try:
        import mlflow

        mlflow.set_tracking_uri(uri)
        mlflow.set_experiment(os.environ.get("MLFLOW_EXPERIMENT_NAME", "aadt-model"))
        # A run describes the candidate trained in this invocation. The active
        # model can differ when this candidate is rejected by the promotion rule.
        with mlflow.start_run(run_name=candidate_schema["model_version"]) as run:
            mlflow.log_params(params)
            values = {
                "mae_new": summary["mae_new"],
                "rmse_new": summary["rmse_new"],
                "r2_log10_new": summary["r2_log10_new"],
                "r2_original_new": metrics["r2_original_scale"],
                "baseline_mae": summary["baseline_mae"],
            }
            if summary["mae_current"] is not None:
                values["mae_current"] = summary["mae_current"]
            mlflow.log_metrics(values)
            mlflow.set_tags({
                "candidate_model_version": candidate_schema["model_version"],
                "active_model_version": summary["model_version"],
                "candidate_data_version": candidate_schema["data_version"],
                "promoted": str(summary["promoted"]),
                "reason": summary["reason"],
            })
            with tempfile.TemporaryDirectory() as tmp:
                candidate_path = Path(tmp) / "model_pipeline.joblib"
                joblib.dump(candidate_bundle, candidate_path)
                mlflow.log_artifact(str(candidate_path), artifact_path="model")
                candidate_schema_path = Path(tmp) / "model_schema.json"
                candidate_schema_path.write_text(
                    json.dumps(candidate_schema, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8",
                )
                mlflow.log_artifact(str(candidate_schema_path), artifact_path="candidate")
                if active_schema is not None:
                    active_schema_path = Path(tmp) / "active_model_schema.json"
                    active_schema_path.write_text(
                        json.dumps(active_schema, indent=2, ensure_ascii=False) + "\n",
                        encoding="utf-8",
                    )
                    mlflow.log_artifact(str(active_schema_path), artifact_path="active")
            return run.info.run_id
    except Exception as exc:  # MLflow is optional; a tracking failure must not block the release.
        print(f"MLflow logging skipped: {exc}", file=sys.stderr)
        return None


def train(data_path: Path, output_dir: Path, seed: int = 42, test_size: float = 0.2,
          run_id: str | None = None) -> dict:
    df = load_training_data(data_path)
    started_at = datetime.now(timezone.utc).replace(microsecond=0)
    run_id = run_id or started_at.strftime("%Y%m%dT%H%M%SZ")
    candidate_model_version = f"hgb-{run_id}"
    trained_at = started_at.isoformat().replace("+00:00", "Z")
    version = data_fingerprint(data_path)
    output_dir.mkdir(parents=True, exist_ok=True)
    test_keys = _load_or_create_test_locations(df, output_dir, seed, test_size)
    keys = _location_keys(df)
    test_mask = keys.isin(test_keys)
    train_df, test_df = df.loc[~test_mask].copy(), df.loc[test_mask].copy()
    if train_df.empty or test_df.empty:
        raise ValueError("Fixed test split must contain both train and test rows")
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
    model_path = output_dir / "model_pipeline.joblib"
    candidate_bundle = {"pipeline": model, "features": FEATURES, "target_transform": "log10",
                        "smearing_factor": smearing_factor}

    current_mae: float | None = None
    current_version: str | None = None
    current_bundle = None
    current_schema_path = output_dir / "model_schema.json"
    if model_path.exists():
        current_bundle = joblib.load(model_path)
        current_predictions = _predict_bundle(current_bundle, x_test)
        current_mae = float(mean_absolute_error(y_test, current_predictions))
        if current_schema_path.exists():
            current_schema = json.loads(current_schema_path.read_text(encoding="utf-8"))
            current_version = current_schema.get("model_version")
        else:
            raise ValueError("model_schema.json is required to identify the current model version")

    if current_bundle is None:
        promoted, reason = True, "first_model"
    elif current_mae is not None and metrics["mae_vehicles_per_day"] < current_mae:
        promoted, reason = True, "better_mae"
    else:
        promoted, reason = False, "not_better"

    model_version = candidate_model_version if promoted else (current_version or candidate_model_version)
    active_bundle = candidate_bundle if promoted else current_bundle
    active_predictions = (np.maximum(10 ** predictions * smearing_factor, 0)
                          if promoted else current_predictions)
    candidate_schema = make_model_schema(train_df, candidate_model_version, version, trained_at)
    active_schema = candidate_schema
    if promoted:
        joblib.dump(candidate_bundle, model_path)
        current_schema_path.write_text(
            json.dumps(candidate_schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    elif current_schema_path.exists():
        active_schema = json.loads(current_schema_path.read_text(encoding="utf-8"))

    # Q39: measure the same held-out locations with direction omitted as the UI does.
    x_test_no_direction = x_test.copy()
    x_test_no_direction["direction"] = "Unknown"
    no_direction_predictions = np.maximum(
        10 ** active_bundle["pipeline"].predict(x_test_no_direction)
        * active_bundle.get("smearing_factor", 1.0), 0)
    mae_direction_missing = float(mean_absolute_error(y_test, no_direction_predictions))

    prediction_columns = ["city", "location_id", "year", "direction", "metric_type"]
    prediction_columns.extend(feature for feature in FEATURES if feature not in prediction_columns)
    prediction_columns.append("value")
    prediction_frame = test_df[prediction_columns].copy()
    prediction_frame = prediction_frame.rename(columns={"value": "actual_aadt"})
    prediction_frame["predicted_aadt"] = active_predictions
    prediction_frame["split"] = "test"
    prediction_frame["model_version"] = model_version
    prediction_frame["data_version"] = version
    prediction_frame.to_csv(output_dir / "test_predictions.csv", index=False)
    write_predictions(df, test_mask, active_bundle, model_version, version, output_dir)

    report = {
        "target": "estimate observed AADT (vehicles/day) for a road/location-year record; not a future time-series forecast",
        "data_file": str(data_path.relative_to(ROOT) if data_path.is_relative_to(ROOT) else data_path),
        "filter": "ml_label_ok; metric_type=AADT; data_kind=observed; >=9 covered months when known",
        "split": "fixed location holdout; initial GroupShuffleSplit seed 42, new locations by SHA-256 % 5",
        "seed": seed,
        "n_rows": int(len(df)),
        "n_train_rows": int(len(train_df)),
        "n_test_rows": int(len(test_df)),
        "n_train_locations": int(_location_keys(train_df).nunique()),
        "n_test_locations": int(_location_keys(test_df).nunique()),
        "n_cities": int(df.city.nunique()),
        "model_version": model_version,
        "data_version": version,
        "promoted": promoted,
        "reason": reason,
        "features": FEATURES,
        "model": "HistGradientBoostingRegressor, trained on log10(AADT)",
        "retransformation_smearing_factor": smearing_factor,
        "model_metrics": metrics,
        "mae_direction_missing": mae_direction_missing,
        "current_model_mae_vehicles_per_day": current_mae,
        "baseline_mae": float(mean_absolute_error(y_test, _baseline_predictions(train_df, test_df))),
        "model_file": model_path.name,
    }
    (output_dir / "metrics.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    summary = {
        "run_at": trained_at,
        "data_version": version,
        "n_rows": int(len(df)),
        "n_train_rows": int(len(train_df)),
        "n_test_rows": int(len(test_df)),
        "mae_new": metrics["mae_vehicles_per_day"],
        "rmse_new": metrics["rmse_vehicles_per_day"],
        "r2_log10_new": metrics["r2_log10_scale"],
        "baseline_mae": report["baseline_mae"],
        "mae_current": current_mae,
        "promoted": promoted,
        "reason": reason,
        "model_version": model_version,
        "mlflow_run_id": None,
    }
    hgb = model.named_steps["model"]
    params = {"seed": seed, "test_size": test_size, "max_iter": hgb.max_iter,
              "max_leaf_nodes": hgb.max_leaf_nodes, "l2_regularization": hgb.l2_regularization,
              "target_transform": "log10", "smearing_factor": smearing_factor}
    summary["mlflow_run_id"] = log_to_mlflow(summary, metrics, params, candidate_bundle,
                                             candidate_schema, active_schema)
    (output_dir / "train_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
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
    parser.add_argument("--run-id", help="Pipeline run ID used for model_version (defaults to UTC train start)")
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
        report = train(args.data, args.output_dir, args.seed, args.test_size, args.run_id)
        print(json.dumps(report, indent=2, ensure_ascii=False))
        print(f"\nArtifacts saved to {args.output_dir}")


if __name__ == "__main__":
    main()
