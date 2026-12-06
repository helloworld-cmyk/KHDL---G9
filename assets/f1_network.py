"""Apply the registered F1 CQR model to N0 road edges.

Run from the repository root::

    python -m assets.f1_network --cities Vienna Zurich Hamburg Oslo
"""
from __future__ import annotations

import argparse
from pathlib import Path

import geopandas as gpd
import joblib
import numpy as np
import pandas as pd

from assets.f1_cqr import DEFAULT_OUTPUT_DIR, predict_intervals


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_NETWORK_DIR = ROOT / "data" / "network"
# Model preprocessing expands categorical features into a dense array.
PREDICTION_BATCH_SIZE = 20_000
OUTPUT_COLUMNS = [
    "edge_id", "osm_type", "trong_pham_vi", "predicted_aadt", "q10", "q90",
    "model_version", "data_version",
]
# Edge line as WKB in EPSG:4326, so the backend can draw the layer without N0.
GEOMETRY_COLUMN = "geometry"
# PREREG_F1, amendment of 5/12: the point model and the quantile models are fitted apart, so the
# point can fall outside [q10, q90]. A road type of a city where more than this share of in-scope
# edges does so is flagged do_tin_cay_thap, and every point is clipped into its interval.
LOW_CONFIDENCE_COLUMN = "do_tin_cay_thap"
LOW_CONFIDENCE_SHARE = 0.05
FEATURE_COLUMNS = [
    "city", "year", "direction", "flow_scope", "osm_type", "osm_lanes",
    "osm_maxspeed", "lon", "lat", "osm_oneway_implied",
]


def edge_features(edges: gpd.GeoDataFrame, city: str) -> pd.DataFrame:
    """Map the N0 edge schema to the exact ten features used by the pipeline."""
    required = {"edge_id", "osm_type", "lanes", "maxspeed", "oneway", "geometry"}
    missing = required - set(edges.columns)
    if missing:
        raise ValueError(f"N0 edges are missing columns: {sorted(missing)}")
    if edges.crs is None:
        raise ValueError("N0 edge geometry has no CRS")
    if edges["edge_id"].isna().any() or edges["edge_id"].duplicated().any():
        raise ValueError("N0 edge_id must be present and unique")

    # Midpoints must be computed in a metric CRS; interpolating in lon/lat biases them.
    midpoint = edges.geometry.to_crs(3035).interpolate(0.5, normalized=True).to_crs(4326)
    coords = gpd.GeoSeries(midpoint, crs=4326)
    return pd.DataFrame({
        "city": city,
        "year": 2025,
        "direction": "Unknown",
        "flow_scope": "unknown",
        "osm_type": edges["osm_type"].astype("string").fillna("Unknown").astype(str).to_numpy(),
        "osm_lanes": pd.to_numeric(edges["lanes"], errors="coerce").to_numpy(),
        "osm_maxspeed": pd.to_numeric(edges["maxspeed"], errors="coerce").to_numpy(),
        "lon": coords.x.to_numpy(),
        "lat": coords.y.to_numpy(),
        "osm_oneway_implied": edges["oneway"].to_numpy(),
    }, index=edges.index)[FEATURE_COLUMNS]


def low_confidence_groups(out: pd.DataFrame) -> np.ndarray:
    """True for in-scope edges of a road type whose points fall outside [q10, q90] on more than
    LOW_CONFIDENCE_SHARE of its in-scope edges (checked before clipping)."""
    in_scope = out["trong_pham_vi"].fillna(False).astype(bool)
    outside = (out["predicted_aadt"] < out["q10"]) | (out["predicted_aadt"] > out["q90"])
    share = outside[in_scope].groupby(out.loc[in_scope, "osm_type"]).mean()
    flagged = set(share[share > LOW_CONFIDENCE_SHARE].index)
    return (in_scope & out["osm_type"].isin(flagged)).to_numpy(dtype=bool)


def predict_city(city: str, network_dir: Path, output_dir: Path,
                 bundle: dict) -> pd.DataFrame:
    """Create one output row per N0 edge, leaving unsupported classes null."""
    edge_path = network_dir / f"{city.casefold()}_edges.parquet"
    if not edge_path.is_file():
        raise FileNotFoundError(f"N0 edge file is missing: {edge_path}")
    edges = gpd.read_parquet(edge_path)
    features = edge_features(edges, city)
    if len(features) <= PREDICTION_BATCH_SIZE:
        predictions = predict_intervals(bundle, features)
    else:
        predictions = pd.concat([
            predict_intervals(bundle, features.iloc[start:start + PREDICTION_BATCH_SIZE])
            for start in range(0, len(features), PREDICTION_BATCH_SIZE)
        ])
    out = pd.DataFrame({
        "edge_id": edges["edge_id"].astype(str).to_numpy(),
        "osm_type": features["osm_type"].to_numpy(),
        **{col: predictions[col].to_numpy() for col in OUTPUT_COLUMNS[2:]},
    })[OUTPUT_COLUMNS]
    out[LOW_CONFIDENCE_COLUMN] = low_confidence_groups(out)
    out["predicted_aadt"] = out["predicted_aadt"].clip(lower=out["q10"], upper=out["q90"])
    out[GEOMETRY_COLUMN] = edges.geometry.to_crs(4326).to_wkb().to_numpy()
    if len(out) != len(edges) or out["edge_id"].duplicated().any():
        raise AssertionError("F1 output must contain exactly one row per unique N0 edge")
    unsupported = ~out["trong_pham_vi"].fillna(False)
    if out.loc[unsupported, ["predicted_aadt", "q10", "q90"]].notna().any().any():
        raise AssertionError("Out-of-scope edge predictions and bounds must be null")
    output_dir.mkdir(parents=True, exist_ok=True)
    out.to_parquet(output_dir / f"{city.casefold()}.parquet", index=False)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cities", nargs="+", default=["Vienna", "Zurich", "Hamburg", "Oslo"])
    parser.add_argument("--network-dir", type=Path, default=DEFAULT_NETWORK_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--bundle", type=Path, default=DEFAULT_OUTPUT_DIR / "cqr_model.joblib")
    args = parser.parse_args(argv)
    bundle = joblib.load(args.bundle)
    reports = []
    for city in args.cities:
        out = predict_city(city, args.network_dir, args.output_dir, bundle)
        reports.append({
            "city": city, "n_edges": len(out),
            "n_in_scope": int(out["trong_pham_vi"].sum()),
            "n_out_of_scope": int((~out["trong_pham_vi"]).sum()),
            "model_version": bundle["model_version"],
            "data_version": bundle["data_version"],
        })
        print(reports[-1], flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
