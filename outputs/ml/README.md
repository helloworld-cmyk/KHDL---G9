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

The split is grouped by `city + location_id`, with seed 42 and 20% held out for
testing. All years for one location remain in the same split.

## Artifacts

- `model_pipeline.joblib`: fitted preprocessing/model pipeline, ordered feature
  names, `log10` target transform, and smearing factor. This is generated locally
  and must not be committed. Send it to the backend team through the agreed file
  sharing channel for `/predict` integration.
- `model_schema.json`: committed contract for the model version, training data
  fingerprint, train time, ten input fields, and their training domains. Categorical
  `allowed` values and numeric `min`/`max` bounds are generated from the training
  split; the form and backend use them to validate and flag out-of-domain inputs.
- `metrics.json` and `test_predictions.csv`: local training report and held-out
  predictions used for review and reload checks. Do not commit generated run output.

The model uses ten inputs: `city`, `year`, `direction`, `flow_scope`, `osm_type`,
`osm_lanes`, `osm_maxspeed`, `osm_oneway_implied`, `lon`, and `lat`. Optional
numeric inputs are imputed by the fitted pipeline; optional categories are mapped
to `Unknown`.

OSM attributes reflect the date of the OSM download, which may differ from the
traffic count year. Predictions are associations learned from observed counts, not
causal effects. The model is evaluated on new locations in cities represented in
training; this does not establish performance in a completely unseen city.
