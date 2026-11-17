"""/predict with a FAKE Team 6 model (trained at test time, files in pytest's tmp_path), plus a
read-only parity check against the real Team 6 model and its own test predictions when present."""
import copy
import json
import math

import joblib
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.ensemble import HistGradientBoostingRegressor

from backend.config import REPO_ROOT, Settings
from backend.loaders import (MODEL_FIELD_TYPES, ReaderContext, check_model_pair, file_fingerprint, load_store,
                             read_model_pipeline, read_model_schema)
from backend.main import create_app
from backend.schemas import PredictRequest
from backend.services.prediction import model_input, predict_aadt
from backend.tests.fake_data import FAKE_CITY
from backend.tests.fake_model import fake_bundle, fake_schema, write_fake_model

API = "/api/v1"
SETTINGS = dict(cors_origins=("http://localhost:8501",))
BODY = {"city": FAKE_CITY, "year": 2022, "direction": "both", "flow_scope": "whole_road", "osm_type": "primary",
        "osm_lanes": 2.0, "osm_maxspeed": 50.0, "osm_oneway_implied": False, "lon": 10.03, "lat": 50.02}


@pytest.fixture(scope="module")
def bundle():
    return fake_bundle()


def _fingerprint(root):
    return file_fingerprint(root / "harmonized_traffic_data" / "traffic_clean.parquet")


@pytest.fixture
def model_root(fake_root, bundle):
    write_fake_model(fake_root, bundle, fake_schema(_fingerprint(fake_root)))
    return fake_root


def _post(root, body):
    with TestClient(create_app(Settings(root=root, **SETTINGS))) as client:
        return client.get(f"{API}/health").json(), client.post(f"{API}/predict", json=body)


def _reasons(root):
    return {m.name: (m.reason, m.message) for m in load_store(Settings(root=root)).missing_artifacts}


def _expected(bundle, row):
    """Team 6 inference written out by hand (not through services/prediction)."""
    frame = pd.DataFrame([row])[bundle["features"]]
    return float(10 ** bundle["pipeline"].predict(frame)[0] * bundle["smearing_factor"])


def test_request_fields_are_the_model_inputs():
    assert list(PredictRequest.model_fields) == list(MODEL_FIELD_TYPES)


def test_delivered_model_opens_predict(model_root, bundle):
    health, response = _post(model_root, BODY)
    assert health["model_loaded"] is True and health["capabilities"]["predict"] is True
    assert not {"model_pipeline", "model_schema"} & {m["name"] for m in health["missing_artifacts"]}
    assert response.status_code == 200, response.text
    body = response.json()
    assert {"api_version", "data_version", "generated_at", "unit", "data"} == set(body)
    data = body["data"]
    assert data["predicted_aadt"] == pytest.approx(_expected(bundle, {**BODY, "osm_oneway_implied": "no"}), rel=1e-12)
    assert (data["unit"], data["model_version"], data["reference_interval"]) == ("vehicles_per_day", "hgb-FAKE", None)
    assert data["out_of_domain"] is False and data["warnings"] == [] and data["disclaimer"]


def test_missing_optional_inputs_are_imputed_with_warnings(model_root, bundle):
    body = {k: v for k, v in BODY.items() if k not in ("direction", "osm_lanes", "osm_maxspeed", "osm_oneway_implied")}
    _, response = _post(model_root, body)
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    row = {**body, "direction": "Unknown", "osm_lanes": math.nan, "osm_maxspeed": math.nan,
           "osm_oneway_implied": "Unknown"}
    assert data["predicted_aadt"] == pytest.approx(_expected(bundle, row), rel=1e-12)
    assert sorted(w.split(" ")[1] for w in data["warnings"]) == [
        "direction", "osm_lanes", "osm_maxspeed", "osm_oneway_implied"]
    assert all(w.startswith("missing: ") for w in data["warnings"]) and data["out_of_domain"] is False


def test_values_outside_the_training_domain_are_flagged(model_root):
    _, response = _post(model_root, {**BODY, "city": "Atlantis", "lon": 30.0, "osm_type": "motorway"})
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["out_of_domain"] is True and data["predicted_aadt"] >= 0
    flagged = sorted(w.split(" ")[1].split("=")[0] for w in data["warnings"])
    assert flagged == ["city", "lon", "osm_type"] and all(w.startswith("out_of_domain: ") for w in data["warnings"])


def test_field_required_by_the_schema_is_422(fake_root, bundle):
    schema = fake_schema(_fingerprint(fake_root))
    schema["fields"]["osm_lanes"]["required"] = True
    write_fake_model(fake_root, bundle, schema)
    _, response = _post(fake_root, {k: v for k, v in BODY.items() if k != "osm_lanes"})
    assert response.status_code == 422 and response.json()["error"]["code"] == "invalid_prediction_input"
    assert response.json()["error"]["details"]["errors"][0]["loc"] == ["body", "osm_lanes"]


@pytest.mark.parametrize("change", [{"year": 2014}, {"year": None}, {"lat": 91.0}, {"osm_lanes": -1.0},
                                    {"flow_scope": "both"}, {"city": ""}, {"cluster_id": 3}])
def test_bad_bodies_are_422(model_root, change):
    _, response = _post(model_root, {**BODY, **change})
    assert response.status_code == 422 and response.json()["error"]["code"] == "invalid_prediction_input"


def test_model_of_another_data_version_still_predicts_with_a_warning(fake_root, bundle):
    write_fake_model(fake_root, bundle, fake_schema("000000000000"))
    health, response = _post(fake_root, BODY)
    assert health["capabilities"]["predict"] is True and response.status_code == 200
    assert [w for w in response.json()["data"]["warnings"] if w.startswith("data_version: ")]


def _mutated(schema, path, value):
    schema = copy.deepcopy(schema)
    target = schema
    for key in path[:-1]:
        target = target[key]
    if value is KeyError:
        del target[path[-1]]
    else:
        target[path[-1]] = value
    return schema


@pytest.mark.parametrize("path,value", [
    (("target_unit",), "vehicles_per_hour"), (("target",), "AAWT"), (("model_version",), ""),
    (("fields", "lat"), KeyError), (("fields", "cluster_id"), {"type": "int", "required": False}),
    (("fields", "year", "type"), "float"), (("fields", "year", "min"), 2030),
    (("fields", "osm_lanes", "allowed"), ["1"]), (("fields", "city", "required"), "yes"),
    (("fields", "lon", "max"), "east"),
])
def test_invalid_schema_keeps_predict_off(fake_root, bundle, path, value):
    write_fake_model(fake_root, bundle, _mutated(fake_schema(_fingerprint(fake_root)), path, value))
    assert _reasons(fake_root)["model_schema"][0] == "invalid_schema"
    _, response = _post(fake_root, BODY)
    assert response.status_code == 503 and response.json()["error"]["code"] == "model_not_loaded"


def test_schema_that_is_not_json_is_invalid(fake_root, bundle):
    write_fake_model(fake_root, bundle, "{not json")
    assert _reasons(fake_root)["model_schema"][0] == "invalid_schema"


@pytest.mark.parametrize("change", [{"features": ["city", "year"]}, {"target_transform": "ln"},
                                    {"smearing_factor": 0.0}, {"smearing_factor": True}, {"pipeline": "text"}])
def test_invalid_bundle_keeps_predict_off(fake_root, bundle, change):
    write_fake_model(fake_root, {**bundle, **change}, fake_schema(_fingerprint(fake_root)))
    assert _reasons(fake_root)["model_pipeline"][0] == "invalid_schema"


def test_files_that_are_not_a_bundle_are_invalid(fake_root, bundle):
    write_fake_model(fake_root, [1, 2, 3], fake_schema(_fingerprint(fake_root)))
    assert _reasons(fake_root)["model_pipeline"][0] == "invalid_schema"
    (fake_root / "outputs" / "ml" / "model_pipeline.joblib").write_text("not a pickle", encoding="utf-8")
    reason, message = _reasons(fake_root)["model_pipeline"]
    assert reason == "invalid_schema" and message.startswith("cannot unpickle")


def test_pipeline_that_cannot_predict_is_rejected_at_startup(fake_root, bundle):
    unfitted = {**bundle, "pipeline": HistGradientBoostingRegressor()}
    write_fake_model(fake_root, unfitted, fake_schema(_fingerprint(fake_root)))
    store = load_store(Settings(root=fake_root))
    reasons = {m.name: (m.reason, m.message) for m in store.missing_artifacts}
    assert reasons["model_pipeline"][0] == "invalid_schema" and "test prediction failed" in reasons["model_pipeline"][1]
    assert store.capabilities["predict"] is False and "model_schema" not in reasons


def test_model_saved_with_another_scikit_learn_is_rejected(fake_root, bundle, monkeypatch):
    from sklearn.exceptions import InconsistentVersionWarning

    write_fake_model(fake_root, bundle, fake_schema(_fingerprint(fake_root)))
    real_load = joblib.load

    def load_with_warning(path, *args, **kwargs):
        import warnings
        warnings.warn(InconsistentVersionWarning(estimator_name="Pipeline", current_sklearn_version="9.9",
                                                 original_sklearn_version="0.1"))
        return real_load(path, *args, **kwargs)

    monkeypatch.setattr(joblib, "load", load_with_warning)
    reason, message = _reasons(fake_root)["model_pipeline"]
    assert reason == "invalid_schema" and "another scikit-learn version" in message


# ---------------------------------------------------------------- real Team 6 model (read-only)

REAL_MODEL = REPO_ROOT / "outputs" / "model" / "aadt_model.joblib"
REAL_PREDICTIONS = REPO_ROOT / "outputs" / "model" / "test_predictions.csv"
PARQUET = REPO_ROOT / "harmonized_traffic_data" / "traffic_clean.parquet"
KEY = ["city", "location_id", "year", "direction", "metric_type", "flow_scope"]


@pytest.mark.skipif(not (REAL_MODEL.is_file() and REAL_PREDICTIONS.is_file() and PARQUET.is_file()),
                    reason="Team 6 model, its test predictions or traffic_clean.parquet not present")
def test_real_team6_model_reproduces_its_own_test_predictions(tmp_path):
    """The mapping body -> model input gives the predictions Team 6 wrote for its test split."""
    context = ReaderContext(data_fingerprint=file_fingerprint(PARQUET))
    bundle = read_model_pipeline(REAL_MODEL, context)
    fields = {name: {"type": kind, "required": name in ("city", "year", "flow_scope", "osm_type", "lon", "lat")}
              for name, kind in MODEL_FIELD_TYPES.items()}
    schema_path = tmp_path / "model_schema.json"
    schema_path.write_text(json.dumps({"model_version": "real-team6", "target": "AADT",
                                       "target_unit": "vehicles_per_day", "data_version": context.data_fingerprint,
                                       "trained_at": "unknown", "fields": fields}), encoding="utf-8")
    schema = read_model_schema(schema_path, context)
    check_model_pair(bundle, schema)

    expected = pd.read_csv(REAL_PREDICTIONS, float_precision="round_trip",
                           dtype={"location_id": str, "direction": str})
    traffic = pd.read_parquet(PARQUET, columns=KEY + ["osm_type", "osm_lanes", "osm_maxspeed", "osm_oneway_implied",
                                                      "lon", "lat", "ml_label_ok", "data_kind"])
    traffic = traffic[traffic["ml_label_ok"] & (traffic["metric_type"] == "AADT") & (traffic["data_kind"] == "observed")]
    traffic = traffic.drop_duplicates(KEY, keep=False)  # keys of duplicate_key rows are ambiguous
    rows = expected.merge(traffic, on=KEY).dropna(subset=["lon", "lat"]).sort_values(KEY).head(60)
    assert len(rows) == 60
    for row in rows.itertuples(index=False):
        body = PredictRequest(
            city=row.city, year=row.year, direction=row.direction, flow_scope=row.flow_scope,
            osm_type="Unknown" if pd.isna(row.osm_type) else row.osm_type,
            osm_lanes=None if pd.isna(row.osm_lanes) else row.osm_lanes,
            osm_maxspeed=None if pd.isna(row.osm_maxspeed) else row.osm_maxspeed,
            osm_oneway_implied=None if pd.isna(row.osm_oneway_implied) else bool(row.osm_oneway_implied),
            lon=row.lon, lat=row.lat)
        value = predict_aadt(bundle, model_input(body.model_dump(), schema, bundle.features))
        assert value == pytest.approx(row.predicted_aadt, rel=1e-9), (row.city, row.location_id, row.year)
    assert np.isfinite(rows["predicted_aadt"]).all()
