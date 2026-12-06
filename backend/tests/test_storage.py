"""Plan v3.2: data served from the release that current.json of bucket `serve` points to.

MinIO is replaced by moto (in-memory S3, no network); every object is FAKE data from
fake_data.py / fake_model.py / fake_pipeline.py and the cache lives in pytest's tmp_path.
"""
import json
import time
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from backend import storage
from backend.config import REPO_ROOT, S3Settings, Settings
from backend.loaders import RequiredDataError, file_sha256, load_store
from backend.main import create_app
from backend.services.release_watch import reload_if_changed
from backend.tests.fake_data import FAKE_CITY, write_fake_root
from backend.tests.fake_model import fake_bundle, fake_schema, write_fake_model
from backend.tests.fake_pipeline import history_runs, status_files

boto3 = pytest.importorskip("boto3")
moto = pytest.importorskip("moto")

API = "/api/v1"
RELEASE = "20261117T031500Z"
ENV = ("S3_ENDPOINT", "S3_ACCESS_KEY", "S3_SECRET_KEY", "S3_BUCKET_SERVE", "TEAM7_CACHE_DIR", "TEAM7_DATA_ROOT",
       "TEAM7_RELEASE_POLL_SECONDS")


@pytest.fixture
def bucket(monkeypatch):
    """Bucket `serve` in moto; the backend's client factory returns this client."""
    with moto.mock_aws():
        client = boto3.client("s3", region_name="us-east-1", aws_access_key_id="test", aws_secret_access_key="test")
        client.create_bucket(Bucket="serve")
        monkeypatch.setattr(storage, "make_client", lambda s3: client)
        yield client


@pytest.fixture
def s3_settings(tmp_path):
    return Settings(s3=S3Settings(endpoint="http://minio.test:9000", access_key="test", secret_key="test",
                                  cache_dir=tmp_path / "cache"),
                    cors_origins=("http://localhost:8501",), pipeline_status_ttl=0.0)


@pytest.fixture
def release_root(tmp_path):
    root = tmp_path / "release"
    write_fake_root(root)
    return root


def _put(client, key, body: bytes):
    client.put_object(Bucket="serve", Key=key, Body=body)


def publish(client, root, release_id=RELEASE, **pointer_changes) -> dict:
    """Push a release tree, then the current.json pointer, as plan 3B.1 orders it."""
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        _put(client, f"releases/{release_id}/{path.relative_to(root).as_posix()}", path.read_bytes())
    sha = file_sha256(root / "harmonized_traffic_data" / "traffic_clean.parquet")
    pointer = {"release_id": release_id, "release_path": f"releases/{release_id}", "run_id": release_id,
               "data_version": sha[:12], "dataset_version": sha, **pointer_changes}
    _put(client, "current.json", json.dumps(pointer).encode("utf-8"))
    return pointer


def _problems(settings) -> str:
    with pytest.raises(RequiredDataError) as err:
        load_store(settings)
    return "\n".join(err.value.problems)


def test_store_loads_the_release_current_json_points_to(bucket, s3_settings, release_root):
    pointer = publish(bucket, release_root)
    store = load_store(s3_settings)
    assert store.rows_loaded == 10 and store.data_fingerprint == pointer["data_version"]
    assert store.release.release_id == RELEASE and store.release.run_id == RELEASE
    cached = s3_settings.s3.cache_dir / RELEASE / "harmonized_traffic_data" / "traffic_clean.parquet"
    assert cached.is_file() and not list(cached.parent.glob("*.part"))
    # artifacts absent from the release are reported like files absent from a folder
    assert {m.reason for m in store.missing_artifacts} == {"not_found"}


def test_api_serves_data_model_and_pipeline_status_from_the_bucket(bucket, s3_settings, release_root):
    sha = file_sha256(release_root / "harmonized_traffic_data" / "traffic_clean.parquet")
    write_fake_model(release_root, fake_bundle(), fake_schema(sha[:12]))
    publish(bucket, release_root)
    runs = history_runs()
    for name, content in status_files(runs[-1], runs).items():
        _put(bucket, name, content)
    with TestClient(create_app(s3_settings)) as client:
        health = client.get(f"{API}/health").json()
        cities = client.get(f"{API}/cities").json()["data"]
        predicted = client.post(f"{API}/predict", json={
            "city": FAKE_CITY, "year": 2022, "flow_scope": "whole_road", "osm_type": "primary",
            "lon": 10.03, "lat": 50.02})
        schema = client.get(f"{API}/model/schema").json()
        listed = client.get(f"{API}/pipeline/runs").json()
    assert health["data_fingerprint"] == sha[:12] and health["capabilities"]["predict"] is True
    assert (health["pipeline_status"], health["pipeline_run_id"]) == ("failed", runs[-1]["run_id"])
    assert health["last_updated"] == runs[2]["finished_at"]
    assert {c["city"] for c in cities} == {"FakeCityA", "FakeCityB"}
    assert predicted.status_code == 200 and predicted.json()["data"]["model_version"] == "hgb-FAKE"
    assert schema == fake_schema(sha[:12])
    assert listed["total"] == 4 and listed["data"][0]["run_id"] == runs[-1]["run_id"]


def test_model_schema_is_503_without_a_model(bucket, s3_settings, release_root):
    publish(bucket, release_root)
    with TestClient(create_app(s3_settings)) as client:
        response = client.get(f"{API}/model/schema")
    assert response.status_code == 503 and response.json()["error"]["code"] == "model_not_loaded"


def test_cached_release_is_reused_without_downloading_again(bucket, s3_settings, release_root):
    publish(bucket, release_root)
    load_store(s3_settings)
    listed = bucket.list_objects_v2(Bucket="serve", Prefix=f"releases/{RELEASE}/")["Contents"]
    bucket.delete_objects(Bucket="serve", Delete={"Objects": [{"Key": o["Key"]} for o in listed]})
    assert load_store(s3_settings).release.release_id == RELEASE


def test_rollback_is_a_new_pointer(bucket, s3_settings, release_root):
    """current.json pointing back to an older release serves that release."""
    publish(bucket, release_root, release_id="20261116T031500Z")
    publish(bucket, release_root, release_id=RELEASE)
    assert load_store(s3_settings).release.release_id == RELEASE
    publish(bucket, release_root, release_id="20261116T031500Z")
    assert load_store(s3_settings).release.release_id == "20261116T031500Z"


def test_no_pointer_means_no_release_yet(bucket, s3_settings):
    assert "current.json not found" in _problems(s3_settings)
    with pytest.raises(RequiredDataError):
        with TestClient(create_app(s3_settings)):
            pass


@pytest.mark.parametrize("changes,expected", [
    ({"release_path": "releases/other"}, "release_path"),
    ({"release_id": "../escape", "release_path": "releases/../escape"}, "release_id"),
    ({"data_version": "XYZ"}, "data_version"),
    ({"dataset_version": "0" * 64}, "dataset_version"),
    ({"run_id": ""}, "missing or empty ['run_id']"),
])
def test_invalid_pointer_is_named(bucket, s3_settings, release_root, changes, expected):
    publish(bucket, release_root, **changes)
    assert expected in _problems(s3_settings)


def test_release_file_other_than_the_pointer_is_rejected(bucket, s3_settings, release_root):
    other = "0123456789ab" + "0" * 52
    publish(bucket, release_root, data_version=other[:12], dataset_version=other)
    assert "is not the file current.json names" in _problems(s3_settings)


def test_missing_bucket_is_a_startup_error(bucket, tmp_path):
    settings = Settings(s3=S3Settings(endpoint="http://minio.test:9000", access_key="test", secret_key="test",
                                      bucket="nope", cache_dir=tmp_path / "cache"))
    assert "cannot read bucket 'nope'" in _problems(settings)


def test_bucket_lost_after_startup(bucket, s3_settings, release_root):
    """Data stays served from the loaded release; pipeline status reports the source as unreadable."""
    publish(bucket, release_root)
    with TestClient(create_app(s3_settings)) as client:
        listed = bucket.list_objects_v2(Bucket="serve")["Contents"]
        bucket.delete_objects(Bucket="serve", Delete={"Objects": [{"Key": o["Key"]} for o in listed]})
        bucket.delete_bucket(Bucket="serve")
        health = client.get(f"{API}/health")
        runs = client.get(f"{API}/pipeline/runs")
        traffic = client.get(f"{API}/traffic", params={"city": FAKE_CITY})
    assert health.status_code == 200 and health.json()["pipeline_status"] is None
    assert runs.status_code == 503 and runs.json()["error"]["details"]["reason"] == "unreadable"
    assert traffic.status_code == 200


def _app_serving(s3_settings):
    app = create_app(s3_settings, load_data=False)
    app.state.store = load_store(s3_settings)
    return app


def test_new_pointer_is_served_without_restart(bucket, s3_settings, release_root):
    publish(bucket, release_root, release_id="20261116T031500Z")
    app = _app_serving(s3_settings)
    source = storage.S3Source(s3_settings.s3)
    assert reload_if_changed(app, source) is False
    publish(bucket, release_root, release_id=RELEASE)
    assert reload_if_changed(app, source) is True
    assert app.state.store.release.release_id == RELEASE
    assert reload_if_changed(app, source) is False


def test_release_that_cannot_load_keeps_the_old_one(bucket, s3_settings, release_root):
    publish(bucket, release_root, release_id="20261116T031500Z")
    app = _app_serving(s3_settings)
    publish(bucket, release_root, release_id=RELEASE, data_version="0" * 12, dataset_version="0" * 64)
    source = storage.S3Source(s3_settings.s3)
    assert reload_if_changed(app, source) is False
    assert app.state.store.release.release_id == "20261116T031500Z"
    # the broken release is not loaded again on the next poll
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("backend.services.release_watch.load_store",
                      lambda settings: pytest.fail("broken release loaded again"))
        assert reload_if_changed(app, source) is False
    # a new pointer is tried again
    publish(bucket, release_root, release_id="20261118T031500Z")
    assert reload_if_changed(app, source) is True
    assert app.state.store.release.release_id == "20261118T031500Z"


def test_running_server_picks_up_a_publish(bucket, s3_settings, release_root):
    publish(bucket, release_root, release_id="20261116T031500Z")
    with TestClient(create_app(replace(s3_settings, release_poll_seconds=0.05))) as client:
        publish(bucket, release_root, release_id=RELEASE)
        deadline = time.monotonic() + 10
        while client.app.state.store.release.release_id != RELEASE and time.monotonic() < deadline:
            time.sleep(0.05)
        served = client.app.state.store.release.release_id
        health = client.get(f"{API}/health")
    assert served == RELEASE and health.status_code == 200


def test_client_targets_minio_with_path_style():
    client = storage.make_client(S3Settings(endpoint="http://minio:9000", access_key="a", secret_key="b"))
    assert client.meta.endpoint_url == "http://minio:9000"
    assert client.meta.config.s3["addressing_style"] == "path"


# ---------------------------------------------------------------- settings from the environment


@pytest.fixture
def clean_env(monkeypatch):
    for name in ENV:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_without_variables_the_repo_folder_is_read(clean_env):
    settings = Settings.from_env()
    assert settings.s3 is None and settings.root == REPO_ROOT


def test_team7_data_root_points_at_another_folder(clean_env, tmp_path):
    clean_env.setenv("TEAM7_DATA_ROOT", str(tmp_path))
    assert Settings.from_env().root == tmp_path


def test_s3_variables_select_bucket_serve(clean_env, tmp_path):
    for name, value in {"S3_ENDPOINT": "http://minio:9000", "S3_ACCESS_KEY": "key-id",
                        "S3_SECRET_KEY": "very-secret", "TEAM7_CACHE_DIR": str(tmp_path)}.items():
        clean_env.setenv(name, value)
    s3 = Settings.from_env().s3
    assert (s3.endpoint, s3.bucket, s3.cache_dir) == ("http://minio:9000", "serve", tmp_path)
    assert "very-secret" not in repr(s3) and "key-id" not in repr(s3)
    clean_env.setenv("S3_BUCKET_SERVE", "serve-demo")
    assert Settings.from_env().s3.bucket == "serve-demo"


@pytest.mark.parametrize("variables", [{"S3_ENDPOINT": "http://minio:9000"},
                                       {"S3_ENDPOINT": "http://minio:9000", "S3_ACCESS_KEY": "a",
                                        "S3_SECRET_KEY": "b", "TEAM7_DATA_ROOT": "data"}])
def test_incomplete_or_conflicting_variables_are_refused(clean_env, variables):
    for name, value in variables.items():
        clean_env.setenv(name, value)
    with pytest.raises(ValueError):
        Settings.from_env()


def test_release_poll_interval_from_the_environment(clean_env):
    assert Settings.from_env().release_poll_seconds == 30.0
    clean_env.setenv("TEAM7_RELEASE_POLL_SECONDS", "0")
    assert Settings.from_env().release_poll_seconds == 0.0
    clean_env.setenv("TEAM7_RELEASE_POLL_SECONDS", "soon")
    with pytest.raises(ValueError):
        Settings.from_env()
