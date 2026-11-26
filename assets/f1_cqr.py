"""Fit a CQR interval layer for F1 and evaluate it on the fixed location holdout.

The point model remains the pipeline model. Lower and upper quantile models are
fit on a deterministic subset of the pipeline's training locations; a disjoint
calibration subset sets the conformal expansion. The fixed test locations are
excluded from both stages.

Run from the repository root::

    python -m assets.f1_cqr
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

from assets import train_traffic_model as trainer


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA = ROOT / "harmonized_traffic_data" / "traffic_clean.parquet"
DEFAULT_ML_DIR = ROOT / "outputs" / "ml"
DEFAULT_OUTPUT_DIR = ROOT / "outputs" / "network_aadt"
ALPHA = 0.2
CALIBRATION_MODULUS = 5
CALIBRATION_RULE = 'int(SHA256("<city>::<location_id>::cqr-cal-v1"), 16) % 5 == 0'
MODEL_VERSION_SUFFIX = "v1"


def _location_keys(df: pd.DataFrame) -> pd.Series:
    return df["city"].astype(str) + "::" + df["location_id"].astype(str)


def _is_calibration_location(key: str) -> bool:
    digest = hashlib.sha256(f"{key}::cqr-cal-v1".encode("utf-8")).hexdigest()
    return int(digest, 16) % CALIBRATION_MODULUS == 0


def is_in_scope_road_type(road_type: str, station_count: int, threshold: int = 30) -> bool:
    """Unknown or missing road classes stay out of scope regardless of count."""
    normalized = str(road_type).strip().casefold()
    if normalized in {"", "unknown", "(missing)", "nan", "none", "<na>"}:
        return False
    return int(station_count) >= threshold


def calibration_location_keys(keys) -> set[str]:
    """Return the deterministic calibration subset from train-side location keys."""
    return {str(key) for key in keys if _is_calibration_location(str(key))}


def conformal_qhat(scores, alpha: float = ALPHA) -> float:
    """Finite-sample CQR correction using the registered order statistic."""
    values = np.sort(np.asarray(scores, dtype=float))
    if values.size == 0:
        raise ValueError("CQR calibration set is empty")
    if not np.isfinite(values).all():
        raise ValueError("CQR calibration scores must all be finite")
    if not 0 < alpha < 1:
        raise ValueError("alpha must be between 0 and 1")
    rank = int(math.ceil((values.size + 1) * (1 - alpha)))
    return float(values[min(rank, values.size) - 1])


def cqr_scores(y_true, q_low, q_high) -> np.ndarray:
    y_true, q_low, q_high = map(lambda x: np.asarray(x, dtype=float),
                                (y_true, q_low, q_high))
    if not (len(y_true) == len(q_low) == len(q_high)):
        raise ValueError("y_true, q_low, and q_high must have equal lengths")
    return np.maximum(q_low - y_true, y_true - q_high)


def prepare_model_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Normalize network or CSV inputs the same way training normalizes features."""
    missing = set(trainer.FEATURES) - set(frame.columns)
    if missing:
        raise ValueError(f"Input is missing model features: {sorted(missing)}")
    out = frame[trainer.FEATURES].copy()
    for col in trainer.NUMERIC:
        out[col] = pd.to_numeric(out[col], errors="coerce")
    for col in (c for c in trainer.CATEGORICAL if c != "osm_oneway_implied"):
        out[col] = out[col].astype("string").fillna("Unknown").astype(str)

    def encode_oneway(value):
        if pd.isna(value):
            return "Unknown"
        if isinstance(value, (bool, np.bool_)):
            return "yes" if bool(value) else "no"
        normalized = str(value).strip().casefold()
        if normalized in {"yes", "true", "1", "-1"}:
            return "yes"
        if normalized in {"no", "false", "0"}:
            return "no"
        return "Unknown"

    out["osm_oneway_implied"] = out["osm_oneway_implied"].map(encode_oneway)
    return out


def predict_intervals(bundle: dict, frame: pd.DataFrame) -> pd.DataFrame:
    """Predict pipeline point AADT and CQR bounds for prepared model input rows."""
    features = prepare_model_features(frame)
    if "in_scope_osm_types" not in bundle:
        raise ValueError("CQR bundle has no pre-registered in-scope road types")
    with threadpool_limits(limits=1):
        point_log = bundle["point_bundle"]["pipeline"].predict(features)
        low_log = bundle["lower_pipeline"].predict(features)
        high_log = bundle["upper_pipeline"].predict(features)
    low_raw, high_raw = np.minimum(low_log, high_log), np.maximum(low_log, high_log)
    qhat = float(bundle["q_hat"])
    point = np.maximum(10 ** point_log * bundle["point_bundle"].get("smearing_factor", 1.0), 0)
    in_scope = features["osm_type"].isin(bundle["in_scope_osm_types"]).to_numpy()
    result = pd.DataFrame({
        "predicted_aadt": point,
        "q10": 10 ** (low_raw - qhat),
        "q90": 10 ** (high_raw + qhat),
        "trong_pham_vi": in_scope,
        "model_version": bundle["model_version"],
        "data_version": bundle["data_version"],
    }, index=frame.index)
    result.loc[~result["trong_pham_vi"], ["predicted_aadt", "q10", "q90"]] = np.nan
    return result


def _make_quantile_pipeline(alpha: float, seed: int):
    pipeline = trainer.make_pipeline(seed)
    pipeline.set_params(model=HistGradientBoostingRegressor(
        loss="quantile", quantile=alpha, max_iter=80, max_leaf_nodes=15,
        l2_regularization=1.0, random_state=seed, early_stopping=False,
    ))
    return pipeline


def _validation_rows(frame: pd.DataFrame, prediction: pd.DataFrame,
                     point_log: np.ndarray, qhat: float,
                     road_type_counts: dict[str, int],
                     n_train_locations: int) -> pd.DataFrame:
    actual = frame["value"].to_numpy(dtype=float)
    low = prediction["q10"].to_numpy(dtype=float)
    high = prediction["q90"].to_numpy(dtype=float)
    y_log = np.log10(actual)
    rows = []
    groups = [("all", frame.index)]
    groups.extend((str(name), group.index) for name, group in frame.groupby(
        frame["osm_type"].fillna("(missing)"), dropna=False))
    for road_type, indices in groups:
        pos = frame.index.get_indexer(indices)
        actual_g, low_g, high_g = actual[pos], low[pos], high[pos]
        y_g, point_g = y_log[pos], point_log[pos]
        rows.append({
            "evaluation": "fixed_test",
            "scope": "overall" if road_type == "all" else "osm_type",
            "osm_type": "all" if road_type == "all" else road_type,
            "n_rows": int(len(pos)),
            "n_locations": int(_location_keys(frame.iloc[pos]).nunique()),
            "n_train_locations": (n_train_locations if road_type == "all"
                                  else int(road_type_counts.get(road_type, 0))),
            "trong_pham_vi": (True if road_type == "all" else is_in_scope_road_type(
                road_type, road_type_counts.get(road_type, 0))),
            "mae_log10": float(np.mean(np.abs(y_g - point_g))),
            "coverage_pct": float(100 * np.mean((actual_g >= low_g) & (actual_g <= high_g))),
            "nominal_coverage_pct": 100 * (1 - ALPHA),
            "mean_width_log10": float(np.mean(np.log10(high_g) - np.log10(low_g))),
            "q_hat_log10": float(qhat),
        })
    return pd.DataFrame(rows)


def fit_and_validate(data_path: Path, ml_dir: Path, output_dir: Path,
                     seed: int = 42) -> dict:
    """Fit quantile models, calibrate without test leakage, and score fixed test."""
    data_version = trainer.data_fingerprint(data_path)
    point_model_path = ml_dir / "model_pipeline.joblib"
    schema_path = ml_dir / "model_schema.json"
    summary_path = ml_dir / "train_summary.json"
    test_locations_path = ml_dir / "test_locations.csv"
    required = [point_model_path, schema_path, summary_path, test_locations_path]
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"Required fixed-holdout model assets are missing: {missing}")

    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    if schema.get("data_version") != data_version:
        raise ValueError(
            f"Model data_version {schema.get('data_version')} does not match input {data_version}"
        )
    train_summary = json.loads(summary_path.read_text(encoding="utf-8"))
    if train_summary.get("model_version") != schema.get("model_version"):
        raise ValueError("train_summary.json and model_schema.json refer to different active models")
    if train_summary.get("data_version") != data_version:
        raise ValueError("train_summary.json and input parquet have different data versions")
    point_bundle = joblib.load(point_model_path)
    df = trainer.load_training_data(data_path).reset_index(drop=True)
    if (df["value"] <= 0).any():
        raise ValueError("CQR requires strictly positive AADT labels")

    fixed = pd.read_csv(test_locations_path, dtype={"city": str, "location_id": str})
    if fixed.duplicated(["city", "location_id"]).any():
        raise ValueError("test_locations.csv contains duplicate city/location_id keys")
    test_keys = set(fixed["city"] + "::" + fixed["location_id"])
    all_keys = _location_keys(df)
    present_keys = set(all_keys.unique())
    absent_test_keys = test_keys - present_keys
    if absent_test_keys:
        raise ValueError(f"Fixed test keys are absent from input data: {len(absent_test_keys)}")

    test_mask = all_keys.isin(test_keys)
    train_mask = ~test_mask
    train_df = df.loc[train_mask].copy()
    test_df = df.loc[test_mask].copy()
    if int(train_summary.get("n_test_rows", -1)) != len(test_df):
        raise ValueError("Fixed test row count differs from train_summary.json")
    train_keys = _location_keys(train_df)
    calibration_keys = calibration_location_keys(train_keys.unique())
    calibration_mask = train_keys.isin(calibration_keys)
    fit_df = train_df.loc[~calibration_mask].copy()
    calibration_df = train_df.loc[calibration_mask].copy()
    if fit_df.empty or calibration_df.empty or test_df.empty:
        raise ValueError("Fit, calibration, and fixed test splits must all contain rows")

    x_fit, y_fit = fit_df[trainer.FEATURES], np.log10(fit_df["value"].to_numpy())
    x_cal, y_cal = calibration_df[trainer.FEATURES], np.log10(calibration_df["value"].to_numpy())
    x_test, y_test = test_df[trainer.FEATURES], np.log10(test_df["value"].to_numpy())
    lower_pipeline = _make_quantile_pipeline(0.1, seed)
    upper_pipeline = _make_quantile_pipeline(0.9, seed)
    with threadpool_limits(limits=1):
        lower_pipeline.fit(x_fit, y_fit)
        upper_pipeline.fit(x_fit, y_fit)
        low_cal = lower_pipeline.predict(x_cal)
        high_cal = upper_pipeline.predict(x_cal)
        low_test = lower_pipeline.predict(x_test)
        high_test = upper_pipeline.predict(x_test)
        point_log = point_bundle["pipeline"].predict(x_test)

    low_cal, high_cal = np.minimum(low_cal, high_cal), np.maximum(low_cal, high_cal)
    qhat = conformal_qhat(cqr_scores(y_cal, low_cal, high_cal), ALPHA)
    low_test, high_test = np.minimum(low_test, high_test), np.maximum(low_test, high_test)
    road_type_counts = {
        str(road_type): int(group[["city", "location_id"]].drop_duplicates().shape[0])
        for road_type, group in train_df.groupby(train_df["osm_type"].fillna("Unknown"), dropna=False)
    }
    in_scope_osm_types = sorted(
        road_type for road_type, count in road_type_counts.items()
        if is_in_scope_road_type(road_type, count)
    )
    version = f"hgb-cqr-{schema['model_version'].removeprefix('hgb-')}-{data_version}-{MODEL_VERSION_SUFFIX}"
    bundle = {
        "point_bundle": point_bundle,
        "lower_pipeline": lower_pipeline,
        "upper_pipeline": upper_pipeline,
        "features": trainer.FEATURES,
        "q_hat": qhat,
        "alpha": ALPHA,
        "model_version": version,
        "base_model_version": schema["model_version"],
        "data_version": data_version,
        "calibration_rule": CALIBRATION_RULE,
        "calibration_location_count": int(len(calibration_keys)),
        "fit_location_count": int(train_keys.nunique() - len(calibration_keys)),
        "test_location_count": int(_location_keys(test_df).nunique()),
        "road_type_station_counts": road_type_counts,
        "in_scope_osm_types": in_scope_osm_types,
        "minimum_stations_per_road_type": 30,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, output_dir / "cqr_model.joblib")

    prediction_base = test_df[["city", "location_id", "year", "direction", "metric_type",
                               "osm_type", "value"]].copy()
    prediction_base = prediction_base.rename(columns={"value": "actual_aadt"})
    point = np.maximum(10 ** point_log * point_bundle.get("smearing_factor", 1.0), 0)
    prediction_base["predicted_aadt"] = point
    prediction_base["q10"] = 10 ** (low_test - qhat)
    prediction_base["q90"] = 10 ** (high_test + qhat)
    prediction_base["split"] = "test"
    prediction_base["model_version"] = version
    prediction_base["data_version"] = data_version
    prediction_base.to_parquet(output_dir / "cqr_fixed_test_predictions.parquet", index=False)

    scored_intervals = pd.DataFrame({"q10": prediction_base.q10, "q90": prediction_base.q90},
                                    index=test_df.index)
    report = _validation_rows(
        test_df, scored_intervals, point_log, qhat, road_type_counts,
        int(train_keys.nunique()),
    )
    report["model_version"] = version
    report["data_version"] = data_version
    report.to_csv(output_dir / "danh_gia.csv", index=False)
    metadata = {
        "model_version": version,
        "base_model_version": schema["model_version"],
        "data_version": data_version,
        "alpha": ALPHA,
        "q_hat_log10": qhat,
        "calibration_rule": CALIBRATION_RULE,
        "n_fit_locations": bundle["fit_location_count"],
        "n_calibration_locations": bundle["calibration_location_count"],
        "n_test_locations": bundle["test_location_count"],
        "n_fit_rows": int(len(fit_df)),
        "n_calibration_rows": int(len(calibration_df)),
        "n_test_rows": int(len(test_df)),
        "quantile_model": "HistGradientBoostingRegressor",
        "quantile_parameters": {
            "loss": "quantile", "quantiles": [0.1, 0.9], "max_iter": 80,
            "max_leaf_nodes": 15, "l2_regularization": 1.0, "seed": seed,
        },
    }
    (output_dir / "cqr_validation.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return metadata


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--ml-dir", type=Path, default=DEFAULT_ML_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    result = fit_and_validate(args.data, args.ml_dir, args.output_dir, args.seed)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print(pd.read_csv(args.output_dir / "danh_gia.csv").to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
