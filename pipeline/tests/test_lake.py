"""pipeline.lake on a fake raw folder (pytest tmp_path) and a moto bucket (in-memory S3, no network).

    python -m pytest pipeline/tests
"""
import json
import shutil
from pathlib import Path

import pytest

from pipeline import lake, release

boto3 = pytest.importorskip("boto3")
moto = pytest.importorskip("moto")

RUN = "20261116T031500Z"


@pytest.fixture
def client(monkeypatch):
    with moto.mock_aws():
        s3 = boto3.client("s3", region_name="us-east-1", aws_access_key_id="test", aws_secret_access_key="test")
        s3.create_bucket(Bucket="raw")
        for name, value in {"S3_ENDPOINT": "http://minio.test:9000", "S3_ACCESS_KEY": "test",
                            "S3_SECRET_KEY": "test", "S3_BUCKET": "raw"}.items():
            monkeypatch.setenv(name, value)
        monkeypatch.setattr(release, "make_client", lambda config: s3)
        yield s3


@pytest.fixture
def data_dir(tmp_path):
    data = tmp_path / "data"
    raw = data / "raw" / RUN
    source = raw / "FakeCountry" / "FakeCityA" / "sources" / "src-1"
    source.mkdir(parents=True)
    (source / "payload.json").write_text('{"rows": [1, 2, 3]}', encoding="utf-8")
    (source / "page.html").write_bytes(b"<html>FakeCityA</html>")
    (raw / "sources.json").write_text('{"origin": "mock-web", "sources": []}', encoding="utf-8")
    (raw / "crawl_report.json").write_text("{}", encoding="utf-8")
    (raw / "left.part").write_text("partial", encoding="utf-8")
    return data


def keys(client):
    return sorted(item["Key"] for item in client.list_objects_v2(Bucket="raw").get("Contents", []))


def manifest(client):
    return json.loads(client.get_object(Bucket="raw", Key=f"{RUN}/_manifest.json")["Body"].read())


def test_push_writes_objects_and_manifest(client, data_dir, capsys):
    assert lake.main(["push", "--data-dir", str(data_dir), "--run-id", RUN]) == 0
    expected = [f"{RUN}/FakeCountry/FakeCityA/sources/src-1/page.html",
                f"{RUN}/FakeCountry/FakeCityA/sources/src-1/payload.json",
                f"{RUN}/_manifest.json", f"{RUN}/crawl_report.json", f"{RUN}/sources.json"]
    assert keys(client) == expected
    document = manifest(client)
    assert document["run_id"] == RUN and set(document) == {"run_id", "created_at", "objects"}
    raw = data_dir / "raw" / RUN
    for item in document["objects"]:
        path = raw / item["key"][len(RUN) + 1:]
        assert item["size"] == path.stat().st_size
        assert item["sha256"] == release.sha256_file(path)
    assert "4 objects, 4 new" in capsys.readouterr().out


def test_push_again_changes_nothing(client, data_dir, capsys):
    assert lake.main(["push", "--data-dir", str(data_dir), "--run-id", RUN]) == 0
    first = manifest(client)
    assert lake.main(["push", "--data-dir", str(data_dir), "--run-id", RUN]) == 0
    assert manifest(client) == first
    assert "already on" in capsys.readouterr().out.splitlines()[-1]


def test_push_after_interrupted_push_completes(client, data_dir):
    client.put_object(Bucket="raw", Key=f"{RUN}/sources.json",
                      Body=(data_dir / "raw" / RUN / "sources.json").read_bytes())
    assert lake.main(["push", "--data-dir", str(data_dir), "--run-id", RUN]) == 0
    assert len(manifest(client)["objects"]) == 4


def test_push_refuses_changed_raw_file(client, data_dir, capsys):
    assert lake.main(["push", "--data-dir", str(data_dir), "--run-id", RUN]) == 0
    (data_dir / "raw" / RUN / "sources.json").write_text('{"changed": true}', encoding="utf-8")
    assert lake.main(["push", "--data-dir", str(data_dir), "--run-id", RUN]) == 1
    assert "never changed" in capsys.readouterr().err


def test_push_refuses_object_with_other_content(client, data_dir):
    client.put_object(Bucket="raw", Key=f"{RUN}/sources.json", Body=b"other")
    assert lake.main(["push", "--data-dir", str(data_dir), "--run-id", RUN]) == 1
    assert f"{RUN}/_manifest.json" not in keys(client)


def test_push_skips_without_bucket(monkeypatch, data_dir, capsys):
    monkeypatch.delenv("S3_BUCKET", raising=False)
    assert lake.main(["push", "--data-dir", str(data_dir), "--run-id", RUN]) == 10
    assert capsys.readouterr().out.strip() == "S3_BUCKET not set"


def test_push_skips_without_raw_folder(client, tmp_path, capsys):
    assert lake.main(["push", "--data-dir", str(tmp_path), "--run-id", RUN]) == 10
    assert "not found" in capsys.readouterr().out
    assert keys(client) == []


def test_bad_run_id_is_an_error(client, data_dir):
    assert lake.main(["push", "--data-dir", str(data_dir), "--run-id", "latest"]) == 1


def test_pull_matches_raw_folder(client, data_dir, tmp_path, capsys):
    assert lake.main(["push", "--data-dir", str(data_dir), "--run-id", RUN]) == 0
    out = tmp_path / "pulled"
    assert lake.main(["pull", "--data-dir", str(data_dir), "--run-id", RUN, "--output", str(out)]) == 0
    assert capsys.readouterr().out.strip().splitlines()[-1] == str(out)
    raw = data_dir / "raw" / RUN
    got = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
    want = sorted(p.relative_to(raw).as_posix() for p in raw.rglob("*") if p.is_file() and p.suffix != ".part")
    assert got == want
    for name in got:
        assert (out / name).read_bytes() == (raw / name).read_bytes()


def test_pull_defaults_to_temporary_folder(client, data_dir, capsys):
    assert lake.main(["push", "--data-dir", str(data_dir), "--run-id", RUN]) == 0
    capsys.readouterr()
    assert lake.main(["pull", "--data-dir", str(data_dir), "--run-id", RUN]) == 0
    folder = Path(capsys.readouterr().out.strip().splitlines()[-1])
    try:
        assert (folder / "sources.json").is_file()
    finally:
        shutil.rmtree(folder)


def test_pull_detects_corrupt_object(client, data_dir, tmp_path, capsys):
    assert lake.main(["push", "--data-dir", str(data_dir), "--run-id", RUN]) == 0
    client.put_object(Bucket="raw", Key=f"{RUN}/sources.json", Body=b"corrupt")
    out = tmp_path / "pulled"
    assert lake.main(["pull", "--data-dir", str(data_dir), "--run-id", RUN, "--output", str(out)]) == 1
    assert "SHA-256" in capsys.readouterr().err
    assert not (out / "sources.json").exists()


def test_pull_unknown_run_is_an_error(client, data_dir, tmp_path, capsys):
    assert lake.main(["pull", "--data-dir", str(data_dir), "--run-id", RUN, "--output", str(tmp_path / "x")]) == 1
    assert "was not pushed" in capsys.readouterr().err


def test_pull_refuses_non_empty_output(client, data_dir, tmp_path):
    assert lake.main(["push", "--data-dir", str(data_dir), "--run-id", RUN]) == 0
    out = tmp_path / "pulled"
    out.mkdir()
    (out / "keep.txt").write_text("x", encoding="utf-8")
    assert lake.main(["pull", "--data-dir", str(data_dir), "--run-id", RUN, "--output", str(out)]) == 1


def test_pull_refuses_key_outside_run(client, data_dir, tmp_path):
    body = {"run_id": RUN, "created_at": "2026-11-16T03:15:00Z",
            "objects": [{"key": f"{RUN}/../escape.txt", "size": 1, "sha256": "0" * 64}]}
    client.put_object(Bucket="raw", Key=f"{RUN}/_manifest.json", Body=json.dumps(body).encode())
    assert lake.main(["pull", "--data-dir", str(data_dir), "--run-id", RUN, "--output", str(tmp_path / "x")]) == 1
    assert not (tmp_path / "escape.txt").exists()
