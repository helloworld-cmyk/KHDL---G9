"""Out-of-fold spatial and leave-one-city-out evaluation for F1 CQR.

The fixed holdout locations are excluded from every CV fit. Spatial groups use
the Team 6 5 km EPSG:3035 + shared-osmid fold procedure, regenerated for the
current pipeline training stations so Barcelona is included as well.

Run after ``python -m assets.f1_cqr``::

    python -m assets.f1_cv
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from assets import f1_cqr, train_traffic_model as trainer


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA = ROOT / "harmonized_traffic_data" / "traffic_clean.parquet"
DEFAULT_ML_DIR = ROOT / "outputs" / "ml"
DEFAULT_OUTPUT_DIR = ROOT / "outputs" / "network_aadt"
PREDICTION_COLUMNS = [
    "evaluation", "fold", "city", "location_id", "year", "direction",
    "flow_scope", "metric_type", "osm_type", "y_log10", "pred_log10", "q10_log10",
    "q90_log10", "q_hat_log10",
]


def make_folds(stations: pd.DataFrame) -> pd.DataFrame:
    """Generate deterministic five-fold spatial and city holdouts as Team 6 did."""
    required = {"city", "location_id", "osmid", "lon", "lat", "osm_type"}
    missing = required - set(stations.columns)
    if missing:
        raise ValueError(f"Station table is missing fold fields: {sorted(missing)}")
    if stations.duplicated(["city", "location_id"]).any():
        raise ValueError("Spatial folds require one row per independent station")
    sys.path.insert(0, str(ROOT / "src"))
    from team6.chia_de import chia

    return chia(stations.reset_index(drop=True))[[
        "city", "location_id", "osm_type", "fold", "fold_loco", "o", "osmid", "x", "y",
    ]]


def _score_rows(predictions: pd.DataFrame, train_counts: dict[str, int],
                evaluation: str, fold_label: str) -> list[dict]:
    groups = [("overall", "all", predictions)]
    groups.extend(("osm_type", str(name), part) for name, part in
                  predictions.groupby(predictions.osm_type.fillna("(missing)"), dropna=False))
    if evaluation == "loco_cv":
        groups.extend(("city", str(name), part) for name, part in
                      predictions.groupby("city", dropna=False))
        groups.extend(("city_osm_type", f"{city}::{road_type}", part)
                      for (city, road_type), part in predictions.groupby(
                          ["city", predictions.osm_type.fillna("(missing)")], dropna=False))
    rows = []
    for scope, key, part in groups:
        y = part.y_log10.to_numpy(dtype=float)
        pred = part.pred_log10.to_numpy(dtype=float)
        lo, hi = part.q10_log10.to_numpy(dtype=float), part.q90_log10.to_numpy(dtype=float)
        road_type = (key if scope == "osm_type" else
                     key.split("::", 1)[1] if scope == "city_osm_type" else None)
        count = train_counts.get(road_type, 0) if road_type is not None else sum(train_counts.values())
        n_locations = int(part[["city", "location_id"]].drop_duplicates().shape[0])
        rows.append({
            "evaluation": evaluation,
            "fold": fold_label,
            "scope": scope,
            "group": key,
            "osm_type": road_type,
            "n_rows": int(len(part)),
            "n_locations": n_locations,
            "coverage_reliable": n_locations >= 10,
            "n_train_locations": int(count),
            "trong_pham_vi": (True if road_type is None else
                              f1_cqr.is_in_scope_road_type(road_type, count)),
            "mae_log10": float(np.mean(np.abs(y - pred))),
            "coverage_pct": float(100 * np.mean((y >= lo) & (y <= hi))),
            "nominal_coverage_pct": 80.0,
            "mean_width_log10": float(np.mean(hi - lo)),
            "q_hat_log10": float(part.q_hat_log10.mean()),
        })
    return rows


def summarize_oof(predictions: pd.DataFrame, stations: pd.DataFrame,
                  fold_table: pd.DataFrame, model_version: str,
                  data_version: str) -> pd.DataFrame:
    """Rebuild fold and pooled metric rows from saved OOF predictions."""
    station_folds = fold_table[["city", "location_id", "osm_type", "fold", "fold_loco"]].copy()
    rows: list[dict] = []

    def counts_for(mode: str, fold: str | None) -> dict[str, int]:
        column = "fold" if mode == "spatial" else "fold_loco"
        selected = station_folds if fold is None else station_folds[station_folds[column].astype(str) != str(fold)]
        return {
            str(road_type): int(group[["city", "location_id"]].drop_duplicates().shape[0])
            for road_type, group in selected.groupby(selected.osm_type.fillna("Unknown"), dropna=False)
        }

    def add_group(mode: str, fold: str, scope: str, group_name: str,
                  part: pd.DataFrame, train_counts: dict[str, int],
                  city: str | None = None, road_type: str | None = None) -> None:
        n = int(len(part))
        n_locations = int(part[["city", "location_id"]].drop_duplicates().shape[0])
        classes = sum(train_counts.values()) if road_type is None else train_counts.get(road_type, 0)
        y, pred = part.y_log10.to_numpy(float), part.pred_log10.to_numpy(float)
        low, high = part.q10_log10.to_numpy(float), part.q90_log10.to_numpy(float)
        rows.append({
            "evaluation": f"{mode}_cv", "fold": fold, "scope": scope,
            "group": group_name, "city": city, "osm_type": road_type,
            "n_rows": n, "n_locations": n_locations,
            "n_train_locations": classes, "coverage_reliable": n_locations >= 10,
            "trong_pham_vi": (True if road_type is None else
                              f1_cqr.is_in_scope_road_type(road_type, classes)),
            "mae_log10": float(np.mean(np.abs(y - pred))),
            "coverage_pct": float(100 * np.mean((y >= low) & (y <= high))),
            "nominal_coverage_pct": 80.0,
            "mean_width_log10": float(np.mean(high - low)),
            "q_hat_log10": float(part.q_hat_log10.mean()),
            "model_version": model_version, "data_version": data_version,
        })

    for mode in ("spatial", "loco"):
        evaluation = f"{mode}_cv"
        oof = predictions[predictions.evaluation == evaluation]
        fold_column = "fold" if mode == "spatial" else "fold_loco"
        for fold in sorted(oof.fold.astype(str).unique(), key=int):
            val = oof[oof.fold.astype(str) == fold]
            counts = counts_for(mode, fold)
            add_group(mode, fold, "overall", "all", val, counts)
            for road_type, part in val.groupby(val.osm_type.fillna("(missing)"), dropna=False):
                add_group(mode, fold, "osm_type", str(road_type), part, counts,
                          road_type=str(road_type))
            if mode == "loco":
                held_city = str(val.city.iloc[0])
                add_group(mode, fold, "city", held_city, val, counts, city=held_city)
                for road_type, part in val.groupby(val.osm_type.fillna("(missing)"), dropna=False):
                    add_group(mode, fold, "city_osm_type", f"{held_city}::{road_type}", part,
                              counts, city=held_city, road_type=str(road_type))

        all_counts = counts_for(mode, None)
        add_group(mode, "pooled", "overall", "all", oof, all_counts)
        for road_type, part in oof.groupby(oof.osm_type.fillna("(missing)"), dropna=False):
            add_group(mode, "pooled", "osm_type", str(road_type), part, all_counts,
                      road_type=str(road_type))
        if mode == "loco":
            for city, city_part in oof.groupby("city", dropna=False):
                city = str(city)
                counts = counts_for(mode, str(fold_table.loc[fold_table.city == city, "fold_loco"].iloc[0]))
                add_group(mode, "pooled", "city", city, city_part, counts, city=city)
                for road_type, part in city_part.groupby(city_part.osm_type.fillna("(missing)"), dropna=False):
                    add_group(mode, "pooled", "city_osm_type", f"{city}::{road_type}", part,
                              counts, city=city, road_type=str(road_type))
    return pd.DataFrame(rows)


def rebuild_report(data_path: Path = DEFAULT_DATA, ml_dir: Path = DEFAULT_ML_DIR,
                   output_dir: Path = DEFAULT_OUTPUT_DIR) -> pd.DataFrame:
    """Recalculate metrics from stored OOF rows without refitting any models."""
    df = trainer.load_training_data(data_path).reset_index(drop=True)
    fixed = pd.read_csv(ml_dir / "test_locations.csv", dtype={"city": str, "location_id": str})
    key = lambda frame: frame.city.astype(str) + "::" + frame.location_id.astype(str)
    train = df.loc[~key(df).isin(set(fixed.city + "::" + fixed.location_id))]
    stations = train[["city", "location_id", "osmid", "lon", "lat", "osm_type"]].drop_duplicates(
        ["city", "location_id"])
    folds = make_folds(stations)
    prediction_path = output_dir / "cqr_spatial_loco_oof.parquet"
    predictions = pd.read_parquet(prediction_path)
    # Recover row-level identifiers from the deterministic fold row order. OOF
    # predictions are created directly from these val_rows in the same order.
    train = train.reset_index(drop=True)
    fold_lookup = folds.assign(_key=key(folds)).set_index("_key")
    train["_key"] = key(train)
    train["fold"] = train._key.map(fold_lookup.fold).astype(int)
    train["fold_loco"] = train._key.map(fold_lookup.fold_loco).astype(int)
    for mode in ("spatial", "loco"):
        fold_col = "fold" if mode == "spatial" else "fold_loco"
        eval_name = f"{mode}_cv"
        for fold in sorted(train[fold_col].unique()):
            mask = (predictions.evaluation == eval_name) & (predictions.fold.astype(str) == str(fold))
            indices = predictions.index[mask]
            expected = train.loc[train[fold_col] == fold].reset_index(drop=True)
            actual = predictions.loc[indices].reset_index(drop=True)
            aligned = (actual[["city", "location_id", "osm_type"]].astype(str).equals(
                       expected[["city", "location_id", "osm_type"]].astype(str)) and
                       np.allclose(actual.y_log10.to_numpy(), np.log10(expected.value.to_numpy()),
                                   rtol=0, atol=1e-12))
            if not aligned:
                raise ValueError(f"Cannot align saved {mode} fold {fold} OOF rows to source observations")
            for column in ("year", "direction", "flow_scope", "metric_type"):
                predictions.loc[indices, column] = expected[column].to_numpy()
    predictions.to_parquet(prediction_path, index=False)
    metadata = json.loads((output_dir / "cqr_validation.json").read_text(encoding="utf-8"))
    cv_report = summarize_oof(predictions, stations, folds,
                              metadata["model_version"], metadata["data_version"])
    fixed_path = output_dir / "danh_gia.csv"
    existing = pd.read_csv(fixed_path)
    existing = existing[~existing.evaluation.isin(["spatial_cv", "loco_cv"])]
    existing["group"] = existing.apply(
        lambda row: "all" if row["scope"] == "overall" else str(row["osm_type"]), axis=1)
    existing["fold"] = "fixed_test"
    existing["coverage_reliable"] = existing["n_locations"] >= 10
    existing["city"] = pd.NA
    combined = pd.concat([existing, cv_report], ignore_index=True, sort=False)
    combined.to_csv(fixed_path, index=False)
    return combined


def evaluate(data_path: Path = DEFAULT_DATA, ml_dir: Path = DEFAULT_ML_DIR,
             output_dir: Path = DEFAULT_OUTPUT_DIR, seed: int = 42,
             modes: tuple[str, ...] = ("spatial", "loco")) -> pd.DataFrame:
    """Fit point and quantile models per outer fold and write leakage-free OOF scores."""
    if not (ml_dir / "train_summary.json").is_file():
        raise FileNotFoundError(ml_dir / "train_summary.json")
    df = trainer.load_training_data(data_path).reset_index(drop=True)
    if "osmid" not in df:
        raw = pd.read_parquet(data_path, columns=["city", "location_id", "osmid"])
        raw = raw.drop_duplicates(["city", "location_id"])
        df = df.merge(raw, on=["city", "location_id"], how="left", validate="many_to_one")
    fixed = pd.read_csv(ml_dir / "test_locations.csv", dtype={"city": str, "location_id": str})
    test_keys = set(fixed.city + "::" + fixed.location_id)
    location_key = df.city.astype(str) + "::" + df.location_id.astype(str)
    train_df = df.loc[~location_key.isin(test_keys)].copy().reset_index(drop=True)
    if int(json.loads((ml_dir / "train_summary.json").read_text(encoding="utf-8"))["n_train_rows"]) != len(train_df):
        raise ValueError("Fixed train row count does not match train_summary.json")

    station_cols = ["city", "location_id", "osmid", "lon", "lat", "osm_type"]
    stations = train_df[station_cols].drop_duplicates(["city", "location_id"]).reset_index(drop=True)
    if stations.duplicated(["city", "location_id"]).any():
        raise AssertionError("Station fold keys must be unique")
    fold_table = make_folds(stations)
    key = lambda frame: frame.city.astype(str) + "::" + frame.location_id.astype(str)
    fold_lookup = fold_table.assign(_key=key(fold_table)).set_index("_key")
    train_df["_key"] = key(train_df)
    for col in ("fold", "fold_loco"):
        train_df[col] = train_df._key.map(fold_lookup[col]).astype(int)

    all_predictions: list[pd.DataFrame] = []
    for mode in modes:
        fold_col = "fold" if mode == "spatial" else "fold_loco"
        for fold in sorted(train_df[fold_col].unique()):
            fit_rows = train_df[train_df[fold_col] != fold].copy()
            val_rows = train_df[train_df[fold_col] == fold].copy()
            fit_location_keys = f1_cqr._location_keys(fit_rows)
            cal_keys = f1_cqr.calibration_location_keys(fit_location_keys.unique())
            is_cal = fit_location_keys.isin(cal_keys)
            quantile_fit = fit_rows.loc[~is_cal]
            calibration = fit_rows.loc[is_cal]
            if quantile_fit.empty or calibration.empty or val_rows.empty:
                raise ValueError(f"Empty fit/calibration/validation split in {mode} fold {fold}")

            x_fit = quantile_fit[trainer.FEATURES]
            y_fit = np.log10(quantile_fit.value.to_numpy(dtype=float))
            x_cal = calibration[trainer.FEATURES]
            y_cal = np.log10(calibration.value.to_numpy(dtype=float))
            x_train = fit_rows[trainer.FEATURES]
            y_train = np.log10(fit_rows.value.to_numpy(dtype=float))
            x_val = val_rows[trainer.FEATURES]
            y_val = np.log10(val_rows.value.to_numpy(dtype=float))
            # Explicit fitting makes the three models use identical training-side data rules.
            lower_pipeline, upper_pipeline = (f1_cqr._make_quantile_pipeline(q, seed)
                                               for q in (0.1, 0.9))
            point_pipeline = trainer.make_pipeline(seed)
            with threadpool_limits(limits=1):
                lower_pipeline.fit(x_fit, y_fit)
                upper_pipeline.fit(x_fit, y_fit)
                point_pipeline.fit(x_train, y_train)
                cal_low = lower_pipeline.predict(x_cal)
                cal_high = upper_pipeline.predict(x_cal)
                val_low = lower_pipeline.predict(x_val)
                val_high = upper_pipeline.predict(x_val)
                val_point = point_pipeline.predict(x_val)
                train_point = point_pipeline.predict(x_train)
            qhat = f1_cqr.conformal_qhat(f1_cqr.cqr_scores(
                y_cal, np.minimum(cal_low, cal_high), np.maximum(cal_low, cal_high)))
            smear = float(np.mean(10 ** (y_train - train_point)))
            # MAE is evaluated on log10 point output, consistent with 7.8; Duan is for vehicle totals.
            val_low, val_high = np.minimum(val_low, val_high), np.maximum(val_low, val_high)
            fold_predictions = pd.DataFrame({
                "evaluation": f"{mode}_cv",
                "fold": str(fold),
                "city": val_rows.city.to_numpy(),
                "location_id": val_rows.location_id.to_numpy(),
                "year": val_rows.year.to_numpy(),
                "direction": val_rows.direction.to_numpy(),
                "flow_scope": val_rows.flow_scope.to_numpy(),
                "metric_type": val_rows.metric_type.to_numpy(),
                "osm_type": val_rows.osm_type.to_numpy(),
                "y_log10": y_val,
                "pred_log10": val_point,
                "predicted_aadt": np.maximum(10 ** val_point * smear, 0),
                "q10_log10": val_low - qhat,
                "q90_log10": val_high + qhat,
                "q_hat_log10": qhat,
            })
            all_predictions.append(fold_predictions)
            print(f"{mode} fold {fold}: train={fit_rows['_key'].nunique()} "
                  f"cal={len(cal_keys)} test={val_rows['_key'].nunique()} qhat={qhat:.6f}", flush=True)

    predictions = pd.concat(all_predictions, ignore_index=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    predictions.to_parquet(output_dir / "cqr_spatial_loco_oof.parquet", index=False)
    return rebuild_report(data_path, ml_dir, output_dir)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--ml-dir", type=Path, default=DEFAULT_ML_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    report = evaluate(args.data, args.ml_dir, args.output_dir, args.seed)
    pooled = report[(report.fold.astype(str) == "pooled") &
                    report.scope.isin(["overall", "osm_type"])]
    print(pooled.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
