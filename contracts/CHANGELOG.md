# Contract changelog

- 2026-11-20: `plan_v3.2.md` (Duy) merged into the v4.0 plan; sample files `pipeline_run.json`, `pipeline_history.jsonl`, `current.json`, `release_manifest.json` added.
- 2026-11-22: rows for `model_schema.json`, `train_summary.json` (AI team samples) added to the README.
- 2026-11-23: LA-1.0: one backend Dockerfile (`backend/Dockerfile`, HG-1.4) — `docker-compose.yml` builds the backend from it and runs `mock-web` (MI-2.1); `requirements.txt` + `backend/requirements.txt` with `scikit-learn==1.7.0` is the single backend install list.
- 2026-11-23: sample `quality_report.json` added (output of `pipeline.quality_gate`).
- 2026-11-24: `release_manifest.json`: `pipeline_run.json` removed from `artifacts`, kept in `required_artifacts`. The run record is written after `publish` and copied into the release by `push-status`; the manifest is frozen before publish and releases are immutable, so it has no SHA-256 (DU-1.1 review, matches `pipeline/release.py`). README: the manifest is written by `pipeline.release publish` and read by `pipeline.release`, not by the backend.
