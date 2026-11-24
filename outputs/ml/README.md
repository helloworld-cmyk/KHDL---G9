# Model pipeline artifacts

The pipeline model estimates observed AADT (vehicles/day) for a road/location-year
record. It is a regression model, not a forecast of future traffic. Training filters
to valid observed AADT labels and fits `HistGradientBoostingRegressor` on
`log10(AADT)`. Predictions are converted back to vehicles/day with a Duan smearing
factor estimated from the training split.

## Train

From the repository root, using the project's Python environment:

```powershell
python -m assets.train_traffic_model `
  --data harmonized_traffic_data/traffic_clean.parquet `
  --output-dir outputs/ml
```

`pipeline run` passes its run ID to this command; `model_version` is then
`hgb-<pipeline_run_id>`. A standalone invocation without `--run-id` uses its UTC
training start time as the run ID.

The first split is grouped by `city + location_id`, with seed 42 and 20% held out
for testing. `test_locations.csv` fixes the holdout; `train_locations.csv` records
the original train side so later runs can identify genuinely new locations. New
locations are assigned by SHA-256 of `"<city>::<location_id>"`: remainder 0 after
division by 5 goes to test, otherwise train. All years for a location remain on
the same side. Both split files are generated locally and travel with the workspace
or release; do not commit them.

The model is promoted only when its MAE is strictly lower than the currently served
model's MAE on this same fixed holdout. The per-run decision and metrics are written
to `train_summary.json`. A run without promotion keeps the current model and schema.

## Artifacts

- `model_pipeline.joblib`: fitted preprocessing/model pipeline, ordered feature
  names, `log10` target transform, and smearing factor. This is generated locally
  and must not be committed. Send it to the backend team through the agreed file
  sharing channel for `/predict` integration.
- `model_schema.json`: committed contract for the model version, training data
  fingerprint, train time, ten input fields, and their training domains. Categorical
  `allowed` values and numeric `min`/`max` bounds are generated from the training
  split; the form and backend use them to validate and flag out-of-domain inputs.
- `metrics.json`, `test_predictions.csv`, and `train_summary.json`: local training
  report, held-out predictions, and promotion decision. Do not commit generated run
  output. `test_predictions.csv` predictions correspond to the active model.
- `predictions.parquet`: active-model predictions for every valid label row, keyed by
  `city, location_id, year, direction, metric_type`, with `flow_scope`,
  `actual_aadt`, `predicted_aadt` (smearing applied), `split` (`train`/`test` from the
  fixed holdout), `model_version`, and `data_version`. Generated each run; do not commit.

## MLflow

When `MLFLOW_TRACKING_URI` is set, each training run logs its parameters, metrics
(`mae_new`, `rmse_new`, `r2_log10_new`, `r2_original_new`, `baseline_mae`,
`mae_current`), tags (`model_version`, `data_version`, `promoted`, `reason`), the
candidate `model_pipeline.joblib`, and the active `model_schema.json` to the
experiment `MLFLOW_EXPERIMENT_NAME` (default `aadt-model`). The run ID is written to
`mlflow_run_id` in `train_summary.json`. Without the variable, or if the tracking
server is unreachable, training continues and `mlflow_run_id` stays `null`.

The model uses ten inputs: `city`, `year`, `direction`, `flow_scope`, `osm_type`,
`osm_lanes`, `osm_maxspeed`, `osm_oneway_implied`, `lon`, and `lat`. Optional
numeric inputs are imputed by the fitted pipeline; optional categories are mapped
to `Unknown`.

### Q39: missing `direction`

On the fixed test set (12,249 rows), MAE with the actual `direction` values was
5,875.15 vehicles/day; with `direction` set to `Unknown`, MAE was 5,875.87
vehicles/day, an increase of 0.0123%. This is below the plan's 5% threshold for
grouping direction values, so the feature and request schema remain unchanged.
This measurement uses the active model after the promotion decision, including
when a newly trained candidate is rejected.

OSM attributes reflect the date of the OSM download, which may differ from the
traffic count year. Predictions are associations learned from observed counts, not
causal effects. The model is evaluated on new locations in cities represented in
training; this does not establish performance in a completely unseen city.
