# contracts

Sample files with illustrative values. Field names and types follow KE_HOACH_V4_0 section 3B.

| File | Written by | Read by |
|---|---|---|
| `pipeline_run.json` | Data team (`pipeline run`) to `data/` and bucket `serve`; `pipeline.release push-status` also adds a copy to the release the run published | Backend `/health`, `/pipeline/runs`; dashboard pipeline screen |
| `pipeline_history.jsonl` | Data team (`pipeline run`, append only) to `data/` and bucket `serve` | Backend `/pipeline/runs`; dashboard pipeline screen |
| `quality_report.json` | Data team (`pipeline.quality_gate`) as `<W>/quality_report.json`; `problems` lists only rejected files, path relative to `<W>` | `pipeline run` (copied without `run_id` into the `quality` part of `pipeline_run.json`) |
| `current.json` | Data team (`pipeline.release publish`, `rollback`) to bucket `serve` | Backend, to locate the release being served |
| `release_manifest.json` | Data team (`pipeline.release publish`, before the release is pushed) as `releases/<release_id>/manifest.json`. `pipeline_run.json` is in `required_artifacts` but has no SHA-256 in `artifacts`: `push-status` copies it into the release after publish, and the manifest is never rewritten | `pipeline.release` (manifest check, `rollback`) |
| `model_schema.json` | AI team (`assets.train_traffic_model`) as `outputs/ml/model_schema.json` | Backend `/model/schema`, `/predict`; dashboard prediction form |
| `train_summary.json` | AI team (`assets.train_traffic_model`) as `outputs/ml/train_summary.json` | `pipeline run` (copied into the `model` part of `pipeline_run.json`) |
| `plan_v3.2.md` | Duy | Reference only; merged into the v4.0 plan |
