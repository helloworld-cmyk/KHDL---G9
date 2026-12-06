"""pipeline.release on a FAKE data dir (pytest tmp_path) and a moto bucket (in-memory S3, no network).

Release contents are the fake Team 1 files of backend/tests/fake_data.py (FakeCityA/FakeCityB),
so the backend can load what publish wrote. Run from the repository root:
    python -m pytest pipeline/tests
"""
import json

import pytest

from pipeline import release

boto3 = pytest.importorskip("boto3")
moto = pytest.importorskip("moto")

RUN = "20261116T031500Z"


@pytest.fixture
def client(monkeypatch):
    with moto.mock_aws():
        s3 = boto3.client("s3", region_name="us-east-1", aws_access_key_id="test", aws_secret_access_key="test")
        s3.create_bucket(Bucket="serve")
        for name, value in {"S3_ENDPOINT": "http://minio.test:9000", "S3_ACCESS_KEY": "test",
                            "S3_SECRET_KEY": "test"}.items():
            monkeypatch.setenv(name, value)
        monkeypatch.delenv("S3_BUCKET_SERVE", raising=False)
        monkeypatch.setattr(release, "make_client", lambda config: s3)
        yield s3


@pytest.fixture
def data_dir(tmp_path):
    return tmp_path / "data"


def make_workspace(data_dir, run_id, rows=None):
    """<D>/workspace/<run_id> laid out like the repository, plus <D>/raw/<run_id>/sources.json."""
    from backend.tests.fake_data import default_rows, fake_traffic, write_fake_root

    workspace = data_dir / "workspace" / run_id
    write_fake_root(workspace, fake_traffic(rows if rows is not None else default_rows()))
    ml = workspace / "outputs" / "ml"
    ml.mkdir(parents=True)
    (ml / "model_pipeline.joblib").write_bytes(b"not a real model")
    (ml / "model_schema.json").write_text('{"model_version": "hgb-FAKE"}', encoding="utf-8")
    (ml / "train_summary.json").write_text('{"model_version": "hgb-FAKE", "promoted": true}', encoding="utf-8")
    treated = workspace / "datasets" / "FakeCountry" / "FakeCityA" / "treated"
    treated.mkdir(parents=True)
    (treated / "FakeCityA_AADT_2025.geojson").write_text('{"type": "FeatureCollection", "features": []}',
                                                        encoding="utf-8")
    (workspace / "quality_report.json").write_text(json.dumps(
        {"run_id": run_id, "files_checked": 1, "files_rejected": 0, "problems": []}), encoding="utf-8")
    raw = data_dir / "raw" / run_id
    raw.mkdir(parents=True)
    (raw / "sources.json").write_text('{"origin": "mock-web", "sources": []}', encoding="utf-8")
    return workspace


def keys(client, prefix=""):
    return sorted(o["Key"] for o in client.list_objects_v2(Bucket="serve", Prefix=prefix).get("Contents", []))


def read(client, key):
    return json.loads(client.get_object(Bucket="serve", Key=key)["Body"].read())


def no_ack(data_dir, run_id):
    return None


def publish(data_dir, run_id, **kwargs):
    kwargs.setdefault("ack", no_ack)
    return release.publish(data_dir, run_id, **kwargs)


def test_publish_freezes_pushes_points_and_acks_in_order(client, data_dir, monkeypatch):
    make_workspace(data_dir, RUN)
    events = []
    for name in ("put_file", "put_bytes"):
        original = getattr(release.Bucket, name)

        def traced(self, key, *args, _original=original, **kwargs):
            events.append(key)
            return _original(self, key, *args, **kwargs)

        monkeypatch.setattr(release.Bucket, name, traced)
    acked = []
    message = publish(data_dir, RUN, ack=lambda d, r: acked.append((len(events), r)))

    folder = data_dir / "releases" / RUN
    assert message.startswith(f"published release {RUN}")
    assert not (data_dir / "workspace" / RUN).exists() and (folder / "datasets").is_dir()
    # 3B.7: release objects -> manifest.json -> current.json -> ack
    assert events[-2:] == [f"releases/{RUN}/manifest.json", "current.json"]
    assert all(key.startswith(f"releases/{RUN}/") for key in events[:-1])
    assert acked == [(len(events), RUN)]
    # datasets/ stays on disk only
    assert not [k for k in keys(client) if "/datasets/" in k]
    assert f"releases/{RUN}/outputs/ml/model_schema.json" in keys(client)


def test_manifest_and_pointer_follow_3b1(client, data_dir):
    from backend.storage import parse_pointer

    make_workspace(data_dir, RUN)
    publish(data_dir, RUN)
    folder = data_dir / "releases" / RUN
    manifest = read(client, f"releases/{RUN}/manifest.json")
    assert manifest == json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    parquet_sha = release.sha256_file(folder / release.PARQUET)
    assert (manifest["release_id"], manifest["run_id"], manifest["status"]) == (RUN, RUN, "success")
    assert (manifest["dataset_version"], manifest["data_version"]) == (parquet_sha, parquet_sha[:12])
    assert manifest["dataset_schema_version"] == "2.0"
    assert manifest["inputs"] == {
        f"raw/{RUN}/sources.json": release.sha256_file(data_dir / "raw" / RUN / "sources.json"),
        "assets/cities_metadata.csv": release.sha256_file(folder / "assets" / "cities_metadata.csv")}
    assert manifest["quality"] == {"files_checked": 1, "files_rejected": 0, "problems": []}
    assert sorted(manifest["artifacts"]) == release.release_files(folder)
    for path, sha in manifest["artifacts"].items():
        assert release.sha256_file(folder / path) == sha
    pointer = read(client, "current.json")
    assert set(pointer) == {"release_id", "release_path", "run_id", "data_version", "dataset_version"}
    parsed = parse_pointer(json.dumps(pointer).encode(), "current.json")  # the backend accepts it
    assert (parsed.release_id, parsed.dataset_version) == (RUN, parquet_sha)


def test_manifest_has_the_fields_of_the_contract_sample(client, data_dir):
    """Same keys in the same order, same JSON types and the same required artifacts as
    contracts/release_manifest.json. pipeline_run.json is copied into the release by push-status
    after publish, so it is required but has no SHA-256 in `artifacts`."""
    sample = json.loads((release.REPO_ROOT / "contracts" / "release_manifest.json").read_text(encoding="utf-8"))
    make_workspace(data_dir, RUN)
    publish(data_dir, RUN)
    manifest = read(client, f"releases/{RUN}/manifest.json")
    assert list(manifest) == list(sample) == list(release.MANIFEST_FIELDS)
    assert {k: type(v) for k, v in manifest.items()} == {k: type(v) for k, v in sample.items()}
    assert manifest["required_artifacts"] == sample["required_artifacts"]
    assert set(manifest["required_artifacts"]) - set(manifest["artifacts"]) == {"pipeline_run.json"}
    assert sample["run_id"] == RUN and set(manifest["inputs"]) == set(sample["inputs"])


def test_backend_serves_the_published_release(client, data_dir, tmp_path, monkeypatch):
    """HG-1.2, backend side: data_fingerprint of /health matches current.json."""
    from fastapi.testclient import TestClient

    from backend import storage
    from backend.config import S3Settings, Settings
    from backend.main import create_app

    make_workspace(data_dir, RUN)
    publish(data_dir, RUN)
    (data_dir / "pipeline_run.json").write_text(json.dumps({
        "run_id": RUN, "started_at": "2026-11-16T03:15:00Z", "finished_at": "2026-11-16T03:21:42Z",
        "status": "success", "release": 1, "release_id": RUN, "steps": [], "new_data": []}), encoding="utf-8")
    release.push_status(data_dir)
    monkeypatch.setattr(storage, "make_client", lambda s3: client)
    settings = Settings(s3=S3Settings(endpoint="http://minio.test:9000", access_key="test", secret_key="test",
                                      cache_dir=tmp_path / "cache"), cors_origins=("http://localhost:8501",),
                        pipeline_status_ttl=0.0)
    with TestClient(create_app(settings)) as api:
        health = api.get("/api/v1/health").json()
    assert health["data_fingerprint"] == read(client, "current.json")["data_version"]
    assert (health["pipeline_status"], health["last_updated"]) == ("success", "2026-11-16T03:21:42Z")


def test_ack_failure_keeps_the_release_served(client, data_dir, caplog):
    make_workspace(data_dir, RUN)
    message = publish(data_dir, RUN, ack=lambda d, r: "traffic_crawl ack exited 2: boom")
    assert message.endswith("ack failed") and read(client, "current.json")["release_id"] == RUN
    assert "next run will select these sources again" in caplog.text


def test_retention_failure_keeps_the_run_published(client, data_dir, monkeypatch, caplog):
    make_workspace(data_dir, RUN)

    def broken(*args):
        raise PermissionError("releases/old is in use")

    monkeypatch.setattr(release, "apply_retention", broken)
    message = publish(data_dir, RUN, ack=lambda d, r: None)
    assert message.endswith("retention failed") and read(client, "current.json")["release_id"] == RUN
    assert "old releases are removed by the next publish" in caplog.text


def test_without_minio_the_release_stays_on_disk_and_push_sends_it(client, data_dir, monkeypatch):
    make_workspace(data_dir, RUN)
    monkeypatch.delenv("S3_ENDPOINT")
    with pytest.raises(release.ReleaseError, match="S3_ENDPOINT.*pipeline.release push"):
        publish(data_dir, RUN)
    assert (data_dir / "releases" / RUN / "manifest.json").is_file() and keys(client) == []

    monkeypatch.setenv("S3_ENDPOINT", "http://minio.test:9000")
    message = release.push(data_dir, RUN)
    assert "rollback --release-id" in message
    assert f"releases/{RUN}/manifest.json" in keys(client) and "current.json" not in keys(client)


def test_publish_again_after_a_failed_upload_reuses_the_frozen_release(client, data_dir, monkeypatch):
    make_workspace(data_dir, RUN)
    original = release.Bucket.put_file

    def broken(self, key, path):
        raise release.ReleaseError("connection reset")

    monkeypatch.setattr(release.Bucket, "put_file", broken)
    with pytest.raises(release.ReleaseError, match="current.json is unchanged"):
        publish(data_dir, RUN)
    assert "current.json" not in keys(client)
    monkeypatch.setattr(release.Bucket, "put_file", original)
    assert publish(data_dir, RUN).startswith(f"published release {RUN}")
    assert read(client, "current.json")["release_id"] == RUN


def test_release_id_gets_a_suffix_when_taken(client, data_dir):
    client.put_object(Bucket="serve", Key=f"releases/{RUN}/manifest.json", Body=b"{}")
    make_workspace(data_dir, RUN)
    publish(data_dir, RUN)
    assert read(client, "current.json")["release_id"] == f"{RUN}-2"
    assert read(client, "current.json")["run_id"] == RUN


@pytest.mark.parametrize("name", ["harmonized_traffic_data/quality_by_city.csv", "outputs/ml/train_summary.json"])
def test_missing_required_artifact_fails_before_anything_is_pushed(client, data_dir, name):
    workspace = make_workspace(data_dir, RUN)
    (workspace / name).unlink()
    with pytest.raises(release.ReleaseError, match=name):
        publish(data_dir, RUN)
    assert keys(client) == [] and workspace.is_dir()


@pytest.mark.parametrize("body", ["[]", "{not json", '{"run_id": "20261116T031500Z", "files_checked": 1}'])
def test_malformed_quality_report_fails_before_anything_is_pushed(client, data_dir, body):
    workspace = make_workspace(data_dir, RUN)
    (workspace / "quality_report.json").write_text(body, encoding="utf-8")
    with pytest.raises(release.ReleaseError, match="quality_report.json"):
        publish(data_dir, RUN)
    assert keys(client) == [] and workspace.is_dir() and not (data_dir / "releases").exists()


def without_minio_publish(data_dir, monkeypatch, run_id=RUN):
    """publish while MinIO is down, then what pipeline run records for that run (core/runner.py)."""
    make_workspace(data_dir, run_id)
    monkeypatch.delenv("S3_ENDPOINT")
    with pytest.raises(release.ReleaseError):
        publish(data_dir, run_id)
    monkeypatch.setenv("S3_ENDPOINT", "http://minio.test:9000")
    record = {"run_id": run_id, "started_at": "2026-11-16T03:15:00Z", "status": "failed", "release_id": None,
              "failed_step": "publish", "error": "MinIO is required"}
    (data_dir / "pipeline_run.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    (data_dir / "pipeline_history.jsonl").write_text(json.dumps(record) + "\n", encoding="utf-8")
    return record


def test_push_adds_the_record_of_the_run_to_the_release(client, data_dir, monkeypatch):
    record = without_minio_publish(data_dir, monkeypatch)
    release.push_status(data_dir)  # MinIO back: the run says failed, so push-status copies nothing
    assert f"releases/{RUN}/pipeline_run.json" not in keys(client)
    release.push(data_dir, RUN)
    assert read(client, f"releases/{RUN}/pipeline_run.json") == record
    assert json.loads((data_dir / "releases" / RUN / "pipeline_run.json").read_text(encoding="utf-8")) == record
    assert "current.json" not in keys(client)


def test_push_takes_the_record_from_the_history_when_a_later_run_replaced_it(client, data_dir, monkeypatch):
    record = without_minio_publish(data_dir, monkeypatch)
    later = {"run_id": "20261117T031500Z", "status": "no_new_data", "release_id": None}
    (data_dir / "pipeline_run.json").write_text(json.dumps(later), encoding="utf-8")
    with (data_dir / "pipeline_history.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(later) + "\n")
    release.push(data_dir, RUN)
    assert read(client, f"releases/{RUN}/pipeline_run.json") == record


def test_push_without_a_record_of_the_run_still_pushes_the_release(client, data_dir, monkeypatch, caplog):
    without_minio_publish(data_dir, monkeypatch)
    (data_dir / "pipeline_run.json").unlink()
    (data_dir / "pipeline_history.jsonl").unlink()
    release.push(data_dir, RUN)
    assert f"releases/{RUN}/manifest.json" in keys(client)
    assert f"releases/{RUN}/pipeline_run.json" not in keys(client)
    assert f"no record of run {RUN}" in caplog.text


def test_push_rejects_a_manifest_that_is_not_json(client, data_dir, monkeypatch):
    without_minio_publish(data_dir, monkeypatch)
    (data_dir / "releases" / RUN / "manifest.json").write_text("{broken", encoding="utf-8")
    with pytest.raises(release.ReleaseError, match="manifest.json: not valid JSON"):
        release.push(data_dir, RUN)


def test_push_refuses_a_modified_release(client, data_dir, monkeypatch):
    make_workspace(data_dir, RUN)
    monkeypatch.delenv("S3_ENDPOINT")
    with pytest.raises(release.ReleaseError):
        publish(data_dir, RUN)
    monkeypatch.setenv("S3_ENDPOINT", "http://minio.test:9000")
    with (data_dir / "releases" / RUN / "assets" / "cities_metadata.csv").open("a", encoding="utf-8") as handle:
        handle.write("\n")
    with pytest.raises(release.ReleaseError, match="modified"):
        release.push(data_dir, RUN)


def two_releases(data_dir):
    first, second = RUN, "20261117T031500Z"
    make_workspace(data_dir, first)
    publish(data_dir, first)
    from backend.tests.fake_data import default_rows

    rows = default_rows()
    rows[0]["value"] = 4321.0  # another traffic_clean.parquet, so another data_version
    make_workspace(data_dir, second, rows)
    publish(data_dir, second)
    return first, second


def test_rollback_points_current_json_back_without_touching_releases(client, data_dir):
    first, second = two_releases(data_dir)
    before = {o["Key"]: o["ETag"] for o in client.list_objects_v2(Bucket="serve", Prefix="releases/")["Contents"]}
    message = release.rollback(first)
    after = {o["Key"]: o["ETag"] for o in client.list_objects_v2(Bucket="serve", Prefix="releases/")["Contents"]}
    pointer = read(client, "current.json")
    assert before == after
    assert pointer == release.pointer_for(read(client, f"releases/{first}/manifest.json"))
    assert f"was {second}" in message


@pytest.mark.parametrize("damage", ["manifest", "artifact", "changed"])
def test_rollback_refuses_an_incomplete_release(client, data_dir, damage):
    first, second = two_releases(data_dir)
    key = f"releases/{first}/" + ("manifest.json" if damage == "manifest" else release.REQUIRED_ARTIFACTS[1])
    if damage == "changed":  # same size, other content
        size = client.head_object(Bucket="serve", Key=key)["ContentLength"]
        client.put_object(Bucket="serve", Key=key, Body=b"x" * size)
    else:
        client.delete_object(Bucket="serve", Key=key)
    with pytest.raises(release.ReleaseError, match="current.json is unchanged" if damage != "manifest" else None):
        release.rollback(first)
    assert read(client, "current.json")["release_id"] == second


def test_rollback_rejects_a_path_like_release_id(client):
    with pytest.raises(release.ReleaseError, match="release_id"):
        release.rollback("../current")


def test_backend_restarted_after_rollback_serves_that_release(client, data_dir, tmp_path, monkeypatch):
    """HG-2.1, acceptance 13 of 2B: after rollback and a backend restart, /health has that release's data."""
    from fastapi.testclient import TestClient

    from backend import storage
    from backend.config import S3Settings, Settings
    from backend.main import create_app

    first, second = two_releases(data_dir)
    monkeypatch.setattr(storage, "make_client", lambda s3: client)
    settings = Settings(s3=S3Settings(endpoint="http://minio.test:9000", access_key="test", secret_key="test",
                                      cache_dir=tmp_path / "cache"), cors_origins=("http://localhost:8501",))

    def served_fingerprint():  # one backend start
        with TestClient(create_app(settings)) as api:
            return api.get("/api/v1/health").json()["data_fingerprint"]

    versions = {r: read(client, f"releases/{r}/manifest.json")["data_version"] for r in (first, second)}
    assert versions[first] != versions[second]
    assert served_fingerprint() == versions[second]
    release.rollback(first)
    assert served_fingerprint() == versions[first]


def test_next_run_after_rollback_starts_from_the_newest_published_release(client, data_dir, tmp_path):
    """HG-2.1, acceptance 13b of 2B: rollback only changes what is served; the next run still copies
    datasets/ and outputs/ml/ of the newest published release (3B.1), so round 2 data is kept."""
    from pipeline.core.context import RunContext
    from pipeline.core.workspace import prepare_workspace

    first, second = RUN, "20261117T031500Z"
    make_workspace(data_dir, first)
    publish(data_dir, first)
    workspace = make_workspace(data_dir, second)
    round_2 = workspace / "datasets" / "FakeCountry" / "FakeCityB" / "treated" / "FakeCityB_AADT_2025.geojson"
    round_2.parent.mkdir(parents=True)
    round_2.write_text('{"type": "FeatureCollection", "features": []}', encoding="utf-8")
    (workspace / "outputs" / "ml" / "model_schema.json").write_text('{"model_version": "hgb-ROUND2"}',
                                                                    encoding="utf-8")
    publish(data_dir, second)
    (data_dir / "pipeline_history.jsonl").write_text("".join(
        json.dumps({"run_id": r, "status": "success", "release_id": r}) + "\n" for r in (first, second)),
        encoding="utf-8")

    release.rollback(first)
    assert read(client, "current.json")["release_id"] == first
    nxt = "20261118T031500Z"
    prepare_workspace(RunContext(data_dir, nxt, data_dir / "workspace" / nxt, "http://127.0.0.1:8765"))
    copied = data_dir / "workspace" / nxt
    assert (copied / round_2.relative_to(workspace)).is_file()
    assert json.loads((copied / "outputs" / "ml" / "model_schema.json").read_text(encoding="utf-8")) == {
        "model_version": "hgb-ROUND2"}


def test_push_status_pushes_both_files_and_copies_the_run_into_its_release(client, data_dir):
    make_workspace(data_dir, RUN)
    publish(data_dir, RUN)
    run = {"run_id": RUN, "started_at": "2026-11-16T03:15:00Z", "status": "success", "release_id": RUN}
    (data_dir / "pipeline_run.json").write_text(json.dumps(run), encoding="utf-8")
    history = (json.dumps(run) + "\n").encode("utf-8")
    (data_dir / "pipeline_history.jsonl").write_bytes(history)
    code, message = release.push_status(data_dir)
    assert message == (f"pushed pipeline_history.jsonl, pipeline_run.json to the root of s3://serve; "
                       f"copied pipeline_run.json into release {RUN}")
    assert code == 0 and read(client, "pipeline_run.json") == run
    assert client.get_object(Bucket="serve", Key="pipeline_history.jsonl")["Body"].read() == history  # as written
    assert read(client, f"releases/{RUN}/pipeline_run.json") == run
    assert json.loads((data_dir / "releases" / RUN / "pipeline_run.json").read_text(encoding="utf-8")) == run


def test_push_status_of_a_failed_run_changes_no_release(client, data_dir):
    make_workspace(data_dir, RUN)
    publish(data_dir, RUN)
    failed = {"run_id": "20261117T031500Z", "started_at": "2026-11-17T03:15:00Z", "status": "failed",
              "release_id": None, "failed_step": "quality_gate"}
    (data_dir / "pipeline_run.json").write_text(json.dumps(failed), encoding="utf-8")
    code, _ = release.push_status(data_dir)
    assert code == 0 and read(client, "pipeline_run.json") == failed
    assert read(client, "current.json")["release_id"] == RUN
    assert not [k for k in keys(client) if k.endswith("/pipeline_run.json")]


def test_push_status_adds_a_copy_an_earlier_push_status_missed(client, data_dir, monkeypatch):
    """publish worked, its push-status did not (MinIO down), then the next run replaced
    <D>/pipeline_run.json: the copy comes from the history line of the run."""
    make_workspace(data_dir, RUN)
    publish(data_dir, RUN)
    first = {"run_id": RUN, "started_at": "2026-11-16T03:15:00Z", "status": "success", "release_id": RUN}
    (data_dir / "pipeline_run.json").write_text(json.dumps(first), encoding="utf-8")
    (data_dir / "pipeline_history.jsonl").write_text(json.dumps(first) + "\n", encoding="utf-8")
    monkeypatch.delenv("S3_ENDPOINT")
    with pytest.raises(release.ReleaseError):
        release.push_status(data_dir)
    monkeypatch.setenv("S3_ENDPOINT", "http://minio.test:9000")
    second = {"run_id": "20261117T031500Z", "status": "no_new_data", "release_id": None}
    (data_dir / "pipeline_run.json").write_text(json.dumps(second), encoding="utf-8")
    with (data_dir / "pipeline_history.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(second) + "\n")
    code, message = release.push_status(data_dir)
    assert code == 0 and message.endswith(f"copied pipeline_run.json into release {RUN}")
    assert read(client, "pipeline_run.json") == second
    assert read(client, f"releases/{RUN}/pipeline_run.json") == first
    assert json.loads((data_dir / "releases" / RUN / "pipeline_run.json").read_text(encoding="utf-8")) == first
    # once there, a copy is never replaced
    before = client.head_object(Bucket="serve", Key=f"releases/{RUN}/pipeline_run.json")["ETag"]
    assert release.push_status(data_dir)[1].endswith("to the root of s3://serve")
    assert client.head_object(Bucket="serve", Key=f"releases/{RUN}/pipeline_run.json")["ETag"] == before


def test_push_status_without_files_is_skipped(client, data_dir):
    data_dir.mkdir()
    assert release.push_status(data_dir)[0] == release.EXIT_SKIPPED


def test_retention_keeps_served_newest_baseline_and_previous(client, data_dir):
    runs = ["20261116T031500Z", "20261117T031500Z", "20261118T031500Z", "20261119T031500Z"]
    for run_id in runs:
        make_workspace(data_dir, run_id)
        publish(data_dir, run_id)
    on_bucket = {k.split("/")[1] for k in keys(client, "releases/")}
    on_disk = {p.name for p in (data_dir / "releases").iterdir()}
    assert on_bucket == on_disk == {runs[0], runs[2], runs[3]}  # baseline, previous, newest (served)


def test_retention_keeps_the_baseline_of_this_data_dir(client, data_dir):
    """The bucket outlives <D>: a release left by an earlier data dir is older than the baseline."""
    foreign = "20261101T000000Z"
    client.put_object(Bucket="serve", Key=f"releases/{foreign}/manifest.json", Body=b"{}")
    runs = ["20261116T031500Z", "20261117T031500Z", "20261118T031500Z", "20261119T031500Z"]
    for run_id in runs:
        make_workspace(data_dir, run_id)
        publish(data_dir, run_id)
    on_bucket = {k.split("/")[1] for k in keys(client, "releases/")}
    on_disk = {p.name for p in (data_dir / "releases").iterdir()}
    assert on_bucket == on_disk == {runs[0], runs[2], runs[3]}  # baseline, previous, newest (served)


def test_retention_never_removes_a_release_waiting_for_push(client, data_dir, monkeypatch):
    runs = ["20261116T031500Z", "20261117T031500Z", "20261118T031500Z", "20261119T031500Z"]
    make_workspace(data_dir, runs[0])
    publish(data_dir, runs[0])
    make_workspace(data_dir, runs[1])
    monkeypatch.delenv("S3_ENDPOINT")
    with pytest.raises(release.ReleaseError):
        publish(data_dir, runs[1])  # frozen on disk, not pushed
    monkeypatch.setenv("S3_ENDPOINT", "http://minio.test:9000")
    for run_id in runs[2:]:
        make_workspace(data_dir, run_id)
        publish(data_dir, run_id)
    assert (data_dir / "releases" / runs[1] / "manifest.json").is_file()


def test_ack_runs_the_3b3_command(data_dir, monkeypatch):
    import subprocess
    import sys

    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, "", "")

    assert "not found" in release.run_ack(data_dir, RUN)  # no raw folder: nothing to acknowledge
    (data_dir / "raw" / RUN).mkdir(parents=True)
    monkeypatch.setattr(release.subprocess, "run", fake_run)
    assert release.run_ack(data_dir, RUN) is None
    assert calls == [[sys.executable, "-m", "traffic_crawl", "ack", "--input", str(data_dir / "raw" / RUN),
                      "--state-dir", str(data_dir / "crawl")]]


def test_main_exit_codes_and_last_stdout_line(client, data_dir, capsys, monkeypatch):
    monkeypatch.setattr(release, "run_ack", no_ack)
    make_workspace(data_dir, RUN)
    assert release.main(["publish", "--data-dir", str(data_dir), "--run-id", RUN]) == 0
    assert capsys.readouterr().out.strip().splitlines()[-1].startswith(f"published release {RUN}")
    data_dir.joinpath("pipeline_run.json").unlink(missing_ok=True)
    assert release.main(["push-status", "--data-dir", str(data_dir / "empty")]) == 10
    assert release.main(["rollback", "--release-id", "20991231T000000Z"]) == 1
    assert "not on the bucket" in capsys.readouterr().err
    assert release.main(["publish", "--data-dir", str(data_dir), "--run-id", "latest"]) == 1
