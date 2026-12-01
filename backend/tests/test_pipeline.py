"""/pipeline/runs and the pipeline fields of /health, with FAKE status files on disk (pytest tmp_path)."""
import pytest
from fastapi.testclient import TestClient

from backend import storage
from backend.config import Settings
from backend.main import create_app
from backend.services.pipeline import PipelineStatusReader
from backend.storage import DiskSource, SourceError
from backend.tests.fake_pipeline import fake_run, history_runs, write_status

API = "/api/v1"
FIELDS = ("last_updated", "pipeline_status", "pipeline_run_id", "new_data")


@pytest.fixture
def data_root(tmp_path):
    return tmp_path / "data"


def _client(root, store, ttl=0.0):
    app = create_app(Settings(root=root, cors_origins=("http://localhost:8501",), pipeline_status_ttl=ttl),
                     load_data=False)
    app.state.store = store
    return TestClient(app, raise_server_exceptions=False)


def _health_fields(client):
    health = client.get(f"{API}/health").json()
    return {name: health[name] for name in FIELDS}


def test_before_any_run_fields_are_null_and_runs_empty(fake_store, data_root):
    with _client(data_root, fake_store) as client:
        assert _health_fields(client) == dict.fromkeys(FIELDS)
        body = client.get(f"{API}/pipeline/runs").json()
    assert (body["data"], body["total"], body["returned"], body["truncated"]) == ([], 0, 0, False)


def test_health_shows_latest_run_and_last_success(fake_store, data_root):
    runs = history_runs()
    write_status(data_root, runs[-1], runs)
    with _client(data_root, fake_store) as client:
        fields = _health_fields(client)
    assert fields["pipeline_status"] == "failed" and fields["pipeline_run_id"] == runs[-1]["run_id"]
    # the failed run changes nothing served: last_updated and new_data stay those of the last success
    assert fields["last_updated"] == runs[2]["finished_at"] and fields["new_data"] == runs[2]["new_data"]


def test_success_not_yet_in_history_is_the_last_success(fake_store, data_root):
    runs = history_runs()
    latest = fake_run("20261118T031500Z", "success", new_data=[("FakeCityA", 2025, 5)])
    write_status(data_root, latest, runs)
    with _client(data_root, fake_store) as client:
        fields = _health_fields(client)
    assert fields["pipeline_status"] == "success" and fields["last_updated"] == latest["finished_at"]
    assert fields["new_data"] == latest["new_data"]


def test_no_success_yet_keeps_last_updated_null(fake_store, data_root):
    run = fake_run("20261116T031500Z", "no_new_data")
    write_status(data_root, run, [run])
    with _client(data_root, fake_store) as client:
        fields = _health_fields(client)
    assert fields == {"last_updated": None, "pipeline_status": "no_new_data",
                      "pipeline_run_id": run["run_id"], "new_data": None}


def test_history_without_pipeline_run_json_keeps_health_null(fake_store, data_root):
    write_status(data_root, None, history_runs())
    with _client(data_root, fake_store) as client:
        assert _health_fields(client) == dict.fromkeys(FIELDS)
        assert client.get(f"{API}/pipeline/runs").json()["total"] == 4


def test_runs_are_newest_first_and_served_as_written(fake_store, data_root):
    runs = history_runs()
    write_status(data_root, runs[-1], runs)
    with _client(data_root, fake_store) as client:
        body = client.get(f"{API}/pipeline/runs", params={"limit": 2}).json()
    assert {"api_version", "data_version", "generated_at", "unit", "data", "total", "returned", "truncated"} == set(body)
    assert [r["run_id"] for r in body["data"]] == [runs[3]["run_id"], runs[2]["run_id"]]
    assert (body["total"], body["returned"], body["truncated"]) == (4, 2, True)
    assert body["data"][1] == runs[2]  # every field as written, model.reason (not in 3B.4) included


def three_sample_runs() -> list[dict]:
    """The three runs of acceptance 2B item 11 / plan 6.9 step 5: success, nothing new, blocked at the gate."""
    runs = [fake_run("20261116T031500Z", "success", new_data=[("FakeCityA", 2025, 70)]),
            fake_run("20261116T034000Z", "no_new_data"),
            fake_run("20261117T031500Z", "failed", failed_step="quality_gate")]
    runs[2]["quality"] = {"files_checked": 1, "files_rejected": 1, "problems": [
        {"file": "FakeCityA_AADT_2025.geojson", "problems": ["negative AADT values: 3 rows"]}]}
    return runs


def test_three_sample_runs_are_served_newest_first_as_written(fake_store, data_root):
    runs = three_sample_runs()
    write_status(data_root, runs[-1], runs)
    with _client(data_root, fake_store) as client:
        body = client.get(f"{API}/pipeline/runs").json()
        fields = _health_fields(client)
    assert body["data"] == list(reversed(runs))
    assert (body["total"], body["returned"], body["truncated"]) == (3, 3, False)
    failed = body["data"][0]
    steps = {step["name"]: step["status"] for step in failed["steps"]}
    assert (failed["failed_step"], steps["quality_gate"], steps["build"], steps["publish"]) == (
        "quality_gate", "failed", "not_run", "not_run")
    assert failed["quality"]["problems"][0]["problems"] == ["negative AADT values: 3 rows"]
    # the dashboard keeps showing the release of the last success while warning about the failure
    assert fields == {"last_updated": runs[0]["finished_at"], "pipeline_status": "failed",
                      "pipeline_run_id": runs[2]["run_id"], "new_data": runs[0]["new_data"]}


def test_history_written_by_pipeline_run_is_served_as_written(fake_store, data_root):
    """HG-2.2: the three runs of plan 6.2 as the real `pipeline run` writes them (step bodies are fake)."""
    flow = pytest.importorskip("pipeline.flow", reason="pipeline/ is not in the backend image")
    from backend.tests.fake_pipeline import pipeline_run_history

    step_names = [step.name for step in flow.build_steps()]
    runs = pipeline_run_history(data_root)
    with _client(data_root, fake_store) as client:
        body = client.get(f"{API}/pipeline/runs").json()
        fields = _health_fields(client)
    assert [(run["status"], run["failed_step"]) for run in runs] == [
        ("success", None), ("no_new_data", None), ("failed", "quality_gate")]
    assert body["data"] == list(reversed(runs))
    assert (body["total"], body["returned"], body["truncated"]) == (3, 3, False)
    assert all([step["name"] for step in run["steps"]] == step_names for run in body["data"])
    success = runs[0]
    assert success["release_id"] == success["run_id"] and success["data"]["fingerprint"]
    assert fields == {"last_updated": success["finished_at"], "pipeline_status": "failed",
                      "pipeline_run_id": runs[2]["run_id"], "new_data": success["new_data"]}


def test_release_folder_on_disk_shows_its_own_run(fake_store, tmp_path):
    """Plan Q21 fallback: TEAM7_DATA_ROOT=data/releases/<id> holds the copy of pipeline_run.json
    of the run that published it, and no pipeline_history.jsonl."""
    run = fake_run("20261116T031500Z", "success", new_data=[("FakeCityA", 2025, 70)])
    folder = tmp_path / "releases" / run["run_id"]
    write_status(folder, run, None)
    with _client(folder, fake_store) as client:
        fields = _health_fields(client)
        body = client.get(f"{API}/pipeline/runs").json()
    assert fields == {"last_updated": run["finished_at"], "pipeline_status": "success",
                      "pipeline_run_id": run["run_id"], "new_data": run["new_data"]}
    assert (body["data"], body["total"]) == ([], 0)


@pytest.mark.parametrize("name", ["pipeline_run.json", "pipeline_history.jsonl"])
def test_contract_samples_of_the_data_group_are_readable(name):
    """contracts/ samples (plan 3B.4, KH-0.1) parse with the API models; skipped until they exist."""
    from backend.config import REPO_ROOT
    from backend.services.pipeline import parse_history, parse_run

    path = REPO_ROOT / "contracts" / name
    if not path.is_file():
        pytest.skip(f"contracts/{name} not delivered yet")
    if name == "pipeline_run.json":
        assert parse_run(path.read_bytes()).run_id
    else:
        runs = parse_history(path.read_bytes())
        assert {"success", "no_new_data", "failed"} <= {run.status for run in runs}


def test_release_id_is_served_and_null_without_a_release(fake_store, data_root):
    runs = history_runs()
    write_status(data_root, runs[-1], runs)
    with _client(data_root, fake_store) as client:
        body = client.get(f"{API}/pipeline/runs").json()
    by_id = {run["run_id"]: run for run in body["data"]}
    assert by_id[runs[0]["run_id"]]["release_id"] == runs[0]["run_id"]  # success published a release
    assert by_id[runs[1]["run_id"]]["release_id"] is None  # no_new_data publishes none
    assert by_id[runs[3]["run_id"]]["release_id"] is None  # failed publishes none


def test_mock_sample_lists_the_twelve_steps_of_3b3():
    import json
    from pathlib import Path

    from backend.config import PIPELINE_STEPS
    from backend.schemas import PipelineRunsResponse

    sample = json.loads((Path(__file__).resolve().parents[1] / "mock_samples" / "pipeline_runs.json")
                        .read_text(encoding="utf-8"))
    sample.pop("_note")
    runs = PipelineRunsResponse.model_validate(sample).data
    assert len(PIPELINE_STEPS) == 12 and "publish" in PIPELINE_STEPS
    assert all(tuple(step.name for step in run.steps) == PIPELINE_STEPS for run in runs)
    by_status = {run.status: run for run in runs}
    assert [run.status for run in runs] == ["failed", "no_new_data", "success"]  # newest first
    assert by_status["success"].release_id == by_status["success"].run_id
    assert by_status["no_new_data"].release_id is None
    failed = by_status["failed"]
    assert failed.release_id is None and failed.failed_step == "quality_gate" and failed.error
    assert failed.data is None and failed.model is None and failed.quality.files_rejected == 1
    statuses = [step.status for step in failed.steps]
    stop = PIPELINE_STEPS.index("quality_gate")
    assert statuses[stop] == "failed" and set(statuses[stop + 1:]) == {"not_run"}


@pytest.mark.parametrize("limit,status", [(0, 400), (201, 400), (200, 200), (1, 200)])
def test_runs_limit_is_1_to_200(fake_store, data_root, limit, status):
    with _client(data_root, fake_store) as client:
        response = client.get(f"{API}/pipeline/runs", params={"limit": limit})
    assert response.status_code == status
    if status == 400:
        assert response.json()["error"]["code"] == "invalid_filter"


@pytest.mark.parametrize("bad_line", ["{not json", '{"run_id": "x", "started_at": "2026-11-16T03:15:00Z", "status": "done"}',
                                      '{"run_id": "x", "status": "success"}'])
def test_invalid_history_is_503_and_health_still_answers(fake_store, data_root, bad_line):
    runs = history_runs()
    write_status(data_root, runs[-1], runs[:1])
    with (data_root / "pipeline_history.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(bad_line + "\n")
    with _client(data_root, fake_store) as client:
        response = client.get(f"{API}/pipeline/runs")
        health = client.get(f"{API}/health")
    error = response.json()["error"]
    assert response.status_code == 503 and error["code"] == "artifact_unavailable"
    assert (error["details"]["file"], error["details"]["reason"]) == ("pipeline_history.jsonl", "invalid_schema")
    assert error["details"]["message"].startswith("line 2")
    assert health.status_code == 200 and {k: health.json()[k] for k in FIELDS} == dict.fromkeys(FIELDS)


def test_unreadable_status_file_is_503(fake_store, data_root, monkeypatch):
    def broken(self, key):
        raise SourceError(f"{key}: disk error")

    monkeypatch.setattr(DiskSource, "read", broken)
    with _client(data_root, fake_store) as client:
        response = client.get(f"{API}/pipeline/runs")
    assert response.status_code == 503 and response.json()["error"]["details"]["reason"] == "unreadable"


def test_status_reads_are_reused_for_ttl_seconds(data_root):
    first, second = fake_run("20261116T031500Z", "success"), fake_run("20261117T031500Z", "failed",
                                                                      failed_step="build")
    write_status(data_root, first, [first])
    cached, fresh = (PipelineStatusReader(storage.DiskSource(data_root), ttl) for ttl in (3600.0, 0.0))
    assert cached.latest().run_id == fresh.latest().run_id == first["run_id"]
    write_status(data_root, second, [first, second])
    assert cached.latest().run_id == first["run_id"] and fresh.latest().run_id == second["run_id"]
