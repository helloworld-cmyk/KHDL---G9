# F1 network AADT and CQR

## Current model

The point prediction uses the active pipeline model in `outputs/ml/`. The CQR
interval layer fits two `HistGradientBoostingRegressor` pipelines at quantiles
0.1 and 0.9. It reserves a deterministic 20% of training locations for CQR
calibration and excludes the fixed `test_locations.csv` locations from both
fit and calibration. The remaining 80% of training locations fit the quantile
models. All years for a location stay on the same side.

The conformal score is `max(q10_raw - log10(AADT), log10(AADT) - q90_raw)`.
The registered finite-sample 80% quantile expands the log10 interval. The
interval limits are converted to vehicles/day with `10**bound`; the pipeline's
Duan factor is applied only to the point estimate.

`model_version` includes the pipeline model version, data fingerprint, and CQR
revision. Network predictions use year 2025, `direction="Unknown"`, and
`flow_scope="unknown"`. `osm_oneway_implied` is encoded like the training data.
Only road types with at least 30 unique training locations are in scope; missing
or unknown road types and unsupported classes have null predictions and bounds.

## Reproduce fixed-holdout validation

From the repository root, using Python 3.11 and the project environment:

```powershell
python -m assets.f1_cqr
```

This writes:

- `cqr_model.joblib`: fitted point and quantile models with CQR calibration;
- `cqr_fixed_test_predictions.parquet`: predictions and actual labels for the
  fixed test locations;
- `danh_gia.csv`: MAE log10 and empirical coverage overall and by road type;
- `cqr_validation.json`: model, data, split, and calibration details.

## Reproduce spatial and LOCO validation

After fixed-holdout CQR has created `cqr_model.joblib` and `danh_gia.csv`, run:

```powershell
python -m assets.f1_cv
```

This excludes all fixed-test locations from every fit, regenerates deterministic
Team 6 style 5 km EPSG:3035 folds for the current pipeline training stations,
and fits a point model plus lower/upper quantile models in each spatial and
leave-one-city-out fold. It appends fold-level and pooled MAE log10, empirical
coverage, interval width, and road-class scope/counts to `danh_gia.csv`; the
OOF rows are written to the generated `cqr_spatial_loco_oof.parquet`.

Current registered-model CV result on 49,633 train-side rows / 16,247
locations: spatial MAE log10 `0.2501`, coverage `78.45%`; LOCO MAE log10
`0.2923`, coverage `73.37%`. Several in-scope classes miss nominal coverage,
including spatial `service` `60.50%` and `trunk_link` `68.25%`, and LOCO
`service` `38.15%`, `trunk_link` `51.09%`, and `trunk` `60.84%`. These are
reported as observed; q-hat and the 30-station threshold were not retuned.
Coverage varies materially by city, so these results do not establish that F1
has passed G2.

Current fixed-holdout result: overall coverage is 79.39% (target 80%) and MAE
log10 is 0.2419 over 12,249 rows from 4,062 held-out locations. Coverage varies
by road class; `trunk_link` is 42.9% over 29 test locations, `service` 70.1%
over 49, and `living_street` 70.6% over 33. These results are reported as
observed; q-hat and scope threshold were not retuned after scoring. Complete
class results are in `danh_gia.csv`.

Parquet/model outputs are generated artifacts and are not committed. Keep the
small metrics CSV and validation metadata with the reviewed code.

`assets.f1_cqr.predict_intervals(bundle, frame)` accepts the ten model features
and returns `predicted_aadt`, `q10`, `q90`, `trong_pham_vi`, `model_version`, and
`data_version`. `trong_pham_vi=False` forces the three prediction values to null.
The network export reads N0 GeoParquet, computes each edge midpoint in EPSG:3035,
and maps edge tags to the pipeline features. Reproduce the four initial city
exports after N0 is available with:

```powershell
python -m assets.f1_network --cities Vienna Zurich Hamburg Oslo
```

This writes `vienna.parquet`, `zurich.parquet`, `hamburg.parquet`, and `oslo.parquet` on the shared $N_0$ network:
- **Vienna:** 51,161 edges (50,280 in scope)
- **Zurich:** 24,558 edges (24,384 in scope)
- **Hamburg:** 76,572 edges (76,187 in scope)
- **Oslo:** 104,389 edges (104,333 in scope)

Total: **256,680** edges (255,184 in scope; 1,496 out-of-scope edges set to null). Each output file has one row per unique N0 `edge_id` and exactly the registered 8-column schema. The outputs were compared with the shared N0 network received from Drive and the `edge_id` sets matched 100%. Downstream joins for F8 M3 and map visualization match strictly on `(city, edge_id)`. These parquet files are generated artifacts and are not committed.
