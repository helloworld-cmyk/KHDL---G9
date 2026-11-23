"""MÔ HÌNH GIẢ (FAKE MODEL) cho unit test của /predict.

Không phải mô hình thật: train lúc chạy test trên 120 dòng bịa của FakeCityA/FakeCityB, cùng cấu
trúc với assets/train_traffic_model.py (ColumnTransformer: median + missing indicator cho số,
"Unknown" + one-hot cho chữ; HistGradientBoosting trên log10(AADT); hệ số Duan smearing). Không
commit file pickle: pickle của scikit-learn chỉ nạp đúng được với phiên bản đã ghi ra nó.
"""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from backend.loaders import MODEL_FIELD_TYPES
from backend.tests.fake_data import FAKE_CITY, FAKE_CITY_B

FEATURES = list(MODEL_FIELD_TYPES)
CATEGORICAL = [name for name, kind in MODEL_FIELD_TYPES.items() if kind in ("str", "bool")]
NUMERIC = [name for name in FEATURES if name not in CATEGORICAL]
OSM_TYPES = ("primary", "secondary", "residential")
_BASE = {"primary": 20000.0, "secondary": 8000.0, "residential": 1500.0}


def training_rows() -> pd.DataFrame:
    """Fake labelled rows, already prepared like Team 6 training rows (oneway as yes/no)."""
    rng = np.random.default_rng(42)
    rows = []
    for i in range(120):
        city = FAKE_CITY if i % 2 == 0 else FAKE_CITY_B
        osm_type = OSM_TYPES[i % 3]
        lanes = float(1 + i % 4)
        rows.append({
            "city": city, "year": float(2019 + i % 6), "direction": "both",
            "flow_scope": "whole_road" if i % 5 else "one_direction", "osm_type": osm_type,
            "osm_lanes": lanes, "osm_maxspeed": float(30 + 10 * (i % 5)),
            "lon": (10.0 if city == FAKE_CITY else 20.0) + 0.01 * (i % 10),
            "lat": (50.0 if city == FAKE_CITY else 55.0) + 0.01 * (i % 7),
            "osm_oneway_implied": "yes" if i % 4 == 0 else "no",
            "value": _BASE[osm_type] * (1 + 0.2 * (lanes - 1)) * float(rng.uniform(0.8, 1.2)),
        })
    return pd.DataFrame(rows)


def fake_bundle() -> dict:
    """The dict assets/train_traffic_model.py dumps, fitted on training_rows()."""
    frame = training_rows()
    pipeline = Pipeline([
        ("preprocess", ColumnTransformer([
            ("numeric", Pipeline([("imputer", SimpleImputer(strategy="median", add_indicator=True))]), NUMERIC),
            ("categorical", Pipeline([("imputer", SimpleImputer(strategy="constant", fill_value="Unknown")),
                                      ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False))]),
             CATEGORICAL),
        ])),
        ("model", HistGradientBoostingRegressor(max_iter=30, random_state=42)),
    ])
    target = np.log10(frame["value"].to_numpy())
    pipeline.fit(frame[FEATURES], target)
    smearing = float(np.mean(10 ** (target - pipeline.predict(frame[FEATURES]))))
    return {"pipeline": pipeline, "features": FEATURES, "target_transform": "log10", "smearing_factor": smearing}


def fake_schema(data_version: str) -> dict:
    """model_schema.json of plan 3B.5 for the fake model: allowed/min/max from training_rows()."""
    frame = training_rows()

    def span(column: str) -> dict:
        return {"min": float(frame[column].min()), "max": float(frame[column].max())}

    return {
        "model_version": "hgb-FAKE", "target": "AADT", "target_unit": "vehicles_per_day",
        "data_version": data_version, "trained_at": "2026-11-18T00:00:00Z",
        "fields": {
            "city": {"type": "str", "required": True, "allowed": [FAKE_CITY, FAKE_CITY_B]},
            "year": {"type": "int", "required": True, **span("year")},
            "direction": {"type": "str", "required": False, "allowed": ["both"]},
            "flow_scope": {"type": "str", "required": True, "allowed": ["whole_road", "one_direction"]},
            "osm_type": {"type": "str", "required": True, "allowed": list(OSM_TYPES)},
            "osm_lanes": {"type": "float", "required": False, **span("osm_lanes"), "unit": "lanes"},
            "osm_maxspeed": {"type": "float", "required": False, **span("osm_maxspeed"), "unit": "km/h"},
            "osm_oneway_implied": {"type": "bool", "required": False},
            "lon": {"type": "float", "required": True, **span("lon")},
            "lat": {"type": "float", "required": True, **span("lat")},
        },
    }


def write_fake_model(root: Path, bundle, schema) -> None:
    """Write outputs/ml/model_pipeline.joblib and model_schema.json under `root` (a pytest tmp_path).
    `schema` is a dict (dumped as JSON) or a str (written as is)."""
    folder = root / "outputs" / "ml"
    folder.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, folder / "model_pipeline.joblib")
    text = schema if isinstance(schema, str) else json.dumps(schema)
    (folder / "model_schema.json").write_text(text, encoding="utf-8")
