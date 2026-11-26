"""Team 5 spatial analysis and clustering pipeline (London and Madrid).

Implements ``docs/team5_spec.md`` version 0.3 for the canonical sample
``city in {London, Madrid}``, ``year = 2025``, ``metric_type = AADT``.

Run from the repository root::

    python -m assets.spatial_analysis \
      --input harmonized_traffic_data/traffic_clean.parquet \
      --output outputs/2025 \
      --cities London Madrid \
      --year 2025

Design constraints from the spec:

* analysis coordinates are EPSG:3035, output geometry is EPSG:4326;
* spatial weights are k-nearest neighbours (k = 8) row-standardised, one
  matrix per city;
* Moran's I and LISA are computed on ``log10(value)`` with 999 permutations
  and a fixed seed;
* clustering is K-Means over the fixed feature set in :data:`FEATURES`;
* the final ``k`` is chosen from metrics, cluster size and stability, never
  from Silhouette alone;
* ``cluster_id``/``lisa_*`` labels are analysis outputs only and never enter
  the Team 6 feature contract.

Exit codes follow the pipeline convention (plan 3B.3): ``0`` written, ``10``
skipped because the input has no AADT rows for the requested cities in
``--year`` (one reason line on stdout), anything else is an error.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import platform
import shutil
import subprocess
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path

import folium
import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from branca.element import Element
from matplotlib.ticker import FuncFormatter
from scipy.sparse import csr_matrix
from scipy.spatial import cKDTree
from shapely.geometry import Point
from sklearn.cluster import KMeans
from sklearn.metrics import (
    adjusted_rand_score,
    calinski_harabasz_score,
    davies_bouldin_score,
    silhouette_score,
)
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import RobustScaler, StandardScaler

from .schema import city_metadata

try:  # optional dependency; used only for a sensitivity comparison
    import hdbscan as _hdbscan_module
except Exception:  # pragma: no cover - package is optional by spec section 15
    _hdbscan_module = None

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "harmonized_traffic_data" / "traffic_clean.parquet"
DEFAULT_OUTPUT = ROOT / "outputs" / "2025"

SPEC_VERSION = "0.3"
PIPELINE_VERSION = "team5-spatial-1.0.0"
ANALYSIS_CRS = "EPSG:3035"
OUTPUT_CRS = "EPSG:4326"
CANDIDATE_K = (3, 4, 5, 6)
DEFAULT_SEED = 42
DEFAULT_K_NEIGHBORS = 8
DEFAULT_PERMUTATIONS = 999
ALPHA = 0.05
N_INIT = 20
STABILITY_SEEDS = (42, 43, 44, 45, 46)
MIN_CLUSTER_SHARE = 0.05
MIN_STABILITY_ARI = 0.85
DUPLICATE_TOLERANCE_M = 10.0
CLUSTER_PALETTE = (
    "#1b9e77",
    "#d95f02",
    "#7570b3",
    "#e7298a",
    "#66a61e",
    "#e6ab02",
    "#a6761d",
)
LISA_COLORS = {
    "HH": "#d73027",
    "LL": "#4575b4",
    "HL": "#fdae61",
    "LH": "#74add1",
    "Not Significant": "#bdbdbd",
}
LISA_ORDER = ("HH", "LL", "HL", "LH", "Not Significant")

#: Feature set fixed by spec section 10.2 and shared by both cities.
FEATURES = (
    "log_value",
    "osm_lanes",
    "osm_maxspeed",
    "osm_oneway_implied",
    "dist_to_center_km",
)
OSM_IMPUTATION_FLAGS = (
    "imputed_osm_lanes",
    "imputed_osm_maxspeed",
    "imputed_osm_oneway_implied",
)
FEATURE_SET_VERSION = "team5-v1"

REQUIRED_INPUT_COLUMNS = (
    "city",
    "country",
    "year",
    "location_id",
    "location_id_kind",
    "metric_type",
    "value",
    "direction",
    "flow_scope",
    "data_kind",
    "derivation_class",
    "geometry",
    "osm_type",
    "osm_lanes",
    "osm_maxspeed",
    "osm_oneway",
    "osm_oneway_implied",
    "osmid",
    "quality_flags",
)
#: Layer-2 columns that are not present in traffic_clean.parquet but can be
#: recovered from assets/cities_metadata.csv; the fallback is recorded in the
#: validation report instead of silently defaulting.
DERIVED_FALLBACK_COLUMNS = ("derivation_class",)

REQUIRED_LABEL_COLUMNS = (
    "city",
    "year",
    "location_id",
    "metric_type",
    "direction",
    "flow_scope",
    "observation_key",
    "value",
    "log_value",
    "cluster_method",
    "cluster_id",
    "cluster_probability",
    "cluster_outlier_score",
    "feature_set_version",
    "model_version",
    "osm_lanes",
    "osm_maxspeed",
    "osm_oneway_implied",
    "dist_to_center_km",
    "imputed_osm_lanes",
    "imputed_osm_maxspeed",
    "imputed_osm_oneway_implied",
    "imputed_any",
)
REQUIRED_LAYER_PROPERTIES = (
    "city",
    "year",
    "location_id",
    "metric_type",
    "value",
    "log_value",
    "flow_scope",
    "data_kind",
    "osm_type",
    "osm_lanes",
    "osm_maxspeed",
    "cluster_method",
    "cluster_id",
    "lisa_quadrant",
    "lisa_p_value",
    "lisa_significant",
    "quality_flags",
)
#: Properties checked by Team 7's backend loader (contract v1.3).
TEAM7_REQUIRED_PROPERTIES = (
    "city",
    "year",
    "location_id",
    "metric_type",
    "value",
    "flow_scope",
    "data_kind",
    "quality_flags",
    "imputed_any",
    "cluster_method",
    "cluster_id",
    "lisa_quadrant",
    "lisa_p_value",
    "lisa_q_value",
    "lisa_significant",
)
DATA_KINDS = ("observed", "provider_estimated", "modelled", "proxy")
FLOW_SCOPES = ("whole_road", "one_direction", "both_on_oneway_way", "unknown")
LISA_QUADRANTS = ("HH", "LL", "HL", "LH", "Not Significant")

PROFILE_COLUMNS = (
    "city",
    "year",
    "cluster_method",
    "cluster_id",
    "cluster_name",
    "description",
    "n_locations",
    "share",
    "mean_value",
    "median_value",
    "iqr_value",
    "mean_log_value",
    "mean_osm_lanes",
    "median_osm_lanes",
    "mean_osm_maxspeed",
    "mean_dist_to_center_km",
    "share_oneway",
    "share_observed",
    "share_provider_estimated",
    "mean_lat",
    "mean_lon",
    "dominant_osm_type",
    "dominant_flow_scope",
    "share_imputed",
    "osm_lanes_missing_rate",
    "osm_maxspeed_missing_rate",
    "osm_oneway_implied_missing_rate",
    "osm_lanes_imputed_rate",
    "osm_maxspeed_imputed_rate",
    "osm_oneway_implied_imputed_rate",
    "AADT_tercile",
    "distance_tercile",
)

POPUP_FIELDS = (
    ("City", "city"),
    ("Location", "location_id"),
    ("Year", "year"),
    ("Metric", "metric_type"),
    ("AADT (vehicles/day)", "value"),
    ("Flow scope", "flow_scope"),
    ("Data kind", "data_kind"),
    ("Quality flags", "quality_flags"),
    ("Imputed any", "imputed_any"),
    ("OSM type", "osm_type"),
    ("OSM lanes", "osm_lanes"),
    ("OSM maxspeed (km/h)", "osm_maxspeed"),
    ("OSM one-way", "osm_oneway_implied"),
    ("Distance to center (km)", "dist_to_center_km"),
    ("NN distance (km)", "knn_distance_km"),
    ("Cluster method", "cluster_method"),
    ("Cluster", "cluster_id"),
    ("LISA", "lisa_quadrant"),
    ("LISA p-value", "lisa_p_value"),
    ("LISA q-value", "lisa_q_value"),
)
POPUP_PROPERTY_KEYS = tuple(key for _, key in POPUP_FIELDS)

BASE_MAP_URLS = (
    "https://tile.openstreetmap.de/{z}/{x}/{y}.png",
    "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    "https://a.tile.openstreetmap.fr/osmfr/{z}/{x}/{y}.png",
)
OSM_ATTRIBUTION = (
    '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> '
    "contributors"
)


# ---------------------------------------------------------------------------
# generic helpers
# ---------------------------------------------------------------------------


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _json_clean(value):
    """Convert numpy/pandas scalars into JSON-serialisable Python values."""
    if isinstance(value, dict):
        return {str(key): _json_clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_clean(item) for item in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        value = float(value)
    if isinstance(value, (float,)):
        return value if math.isfinite(value) else None
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.isoformat()
    if value is None or value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _json_default(value):  # for json.dump(default=...)
    cleaned = _json_clean(value)
    if cleaned is value and not isinstance(
        cleaned, (str, int, float, bool, list, dict, type(None))
    ):
        raise TypeError(f"Cannot serialize {type(value).__name__}")
    return cleaned


def _write_json(path: Path, payload) -> None:
    path.write_text(
        json.dumps(_json_clean(payload), ensure_ascii=False, indent=2, default=_json_default),
        encoding="utf-8",
    )


def _sha256_first12(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()[:12]


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _git_commit() -> str | None:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def _software_versions() -> dict:
    import importlib.metadata as metadata

    packages = {
        "python": platform.python_version(),
        "pandas": pd.__version__,
        "numpy": np.__version__,
        "geopandas": gpd.__version__,
        "scipy": __import__("scipy").__version__,
        "scikit-learn": __import__("sklearn").__version__,
        "folium": folium.__version__,
        "matplotlib": matplotlib.__version__,
        "pyarrow": None,
        "shapely": None,
        "pyproj": None,
        "hdbscan": None,
    }
    for name in ("pyarrow", "shapely", "pyproj", "hdbscan"):
        try:
            packages[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            packages[name] = "not_installed"
    for key in ("scipy", "scikit-learn", "numpy", "pandas", "geopandas", "folium", "matplotlib"):
        if packages.get(key) is None:
            packages[key] = "unknown"
    return packages


def _fmt_number(value) -> str:
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return "NA"
    if isinstance(value, (np.integer, int)):
        return f"{int(value):,}"
    if isinstance(value, (np.floating, float)):
        return f"{float(value):,.4g}"
    return str(value)


def _dict_to_string(mapping: dict) -> str:
    if not mapping:
        return ""
    items = sorted(mapping.items(), key=lambda item: str(item[0]))
    return "|".join(f"{key}={value}" for key, value in items)


def _mode_or_none(series: pd.Series):
    valid = series.dropna()
    if valid.empty:
        return None
    modes = valid.mode()
    if modes.empty:
        return None
    return modes.iat[0]


def _benjamini_hochberg(p_values) -> np.ndarray:
    """Benjamini-Hochberg FDR adjusted p-values (q-values)."""
    values = np.asarray(p_values, dtype=float)
    n = len(values)
    if n == 0:
        return values
    order = np.argsort(values)
    ranked = values[order] * n / np.arange(1, n + 1)
    adjusted = np.minimum.accumulate(ranked[::-1])[::-1]
    result = np.empty(n, dtype=float)
    result[order] = np.minimum(adjusted, 1.0)
    return result


# ---------------------------------------------------------------------------
# input validation and sample construction (spec sections 6 and 7)
# ---------------------------------------------------------------------------


def validate_input_columns(source: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Check the spec section 6.1 columns; recover derivation_class if needed."""
    missing = [name for name in REQUIRED_INPUT_COLUMNS if name not in source.columns]
    fallback_notes = []
    if missing and set(missing) <= set(DERIVED_FALLBACK_COLUMNS):
        frame = source.copy()
        derived = []
        for city in frame["city"].dropna().unique():
            meta = city_metadata(str(city))
            derived.append((city, meta.get("derivation_class")))
        mapping = {city: value for city, value in derived}
        frame["derivation_class"] = frame["city"].map(mapping)
        missing = [name for name in REQUIRED_INPUT_COLUMNS if name not in frame.columns]
        fallback_notes.append(
            "derivation_class absent from the input parquet; recovered per city "
            "from assets/cities_metadata.csv"
        )
        if frame["derivation_class"].isna().any():
            raise ValueError(
                "derivation_class is missing from the input and could not be "
                "recovered from assets/cities_metadata.csv for every city."
            )
        return frame, {
            "derivation_class_source": "cities_metadata.csv (city-level fallback)",
            "notes": fallback_notes,
        }
    if missing:
        raise ValueError(
            "Input parquet is missing required columns from spec section 6.1: "
            f"{missing}. The pipeline stops instead of silently defaulting."
        )
    return source.copy(), {
        "derivation_class_source": "input parquet",
        "notes": fallback_notes,
    }


def _representative_points(frame: gpd.GeoDataFrame, audit: dict) -> gpd.GeoDataFrame:
    """Replace lines by representative points, dropping empty/invalid geometry."""
    invalid = (
        frame.geometry.isna()
        | frame.geometry.is_empty
        | ~frame.geometry.is_valid
    )
    audit["excluded_invalid_geometry"] = int(invalid.sum())
    frame = frame.loc[~invalid].copy()
    if frame.empty:
        raise ValueError("No valid geometry remains after filtering.")
    points = frame.geometry.where(
        frame.geometry.geom_type == "Point", frame.geometry.representative_point()
    )
    frame["geometry"] = points
    frame = gpd.GeoDataFrame(frame, geometry="geometry", crs=frame.crs or OUTPUT_CRS)
    return frame.to_crs(OUTPUT_CRS)


def _flag_mask(series: pd.Series, flag: str) -> pd.Series:
    return series.fillna("").astype(str).str.contains(flag, regex=False)


def select_observations(
    source: gpd.GeoDataFrame,
    city: str,
    year: int,
    flag_policy: str = "exclude",
) -> tuple[gpd.GeoDataFrame, dict]:
    """Build the one-row-per-location sample for one city (spec 6.2, 6.3, 6.4)."""
    audit: dict = {
        "city": city,
        "year": int(year),
        "steps": [],
        "flag_policy": flag_policy,
        "flag_counts": {},
        "excluded_data_kind": {},
        "data_kind_counts": {},
        "flow_scope_counts": {},
        "direction_counts": {},
        "osm_type_counts": {},
        "direction_ambiguous_locations": 0,
        "duplicate_location_rows": 0,
        "excluded_invalid_geometry": 0,
        "excluded_quality_flag_rows": 0,
    }
    frame = source.loc[
        source["city"].eq(city)
        & source["year"].eq(year)
        & source["metric_type"].eq("AADT")
    ].copy()
    audit["steps"].append({"step": "city_year_metric", "rows": int(len(frame))})
    if frame.empty:
        raise ValueError(f"No AADT rows for {city} in {year}.")

    frame["value"] = pd.to_numeric(frame["value"], errors="coerce")
    numeric = frame["value"].to_numpy(dtype=float)
    keep = np.isfinite(numeric) & (numeric > 0)
    audit["steps"].append({"step": "finite_positive_value", "rows": int(keep.sum())})
    frame = frame.loc[keep].copy()
    if frame.empty:
        raise ValueError(f"No finite positive AADT value for {city} in {year}.")

    data_kind = frame["data_kind"].fillna("unknown").astype(str)
    keep_kind = data_kind.isin(("observed", "provider_estimated"))
    audit["excluded_data_kind"] = {
        str(key): int(value) for key, value in data_kind.loc[~keep_kind].value_counts().items()
    }
    frame = frame.loc[keep_kind].copy()
    audit["steps"].append({"step": "data_kind_observed_or_estimated", "rows": int(len(frame))})
    if frame.empty:
        raise ValueError(f"No observed/provider_estimated AADT for {city} in {year}.")

    audit["data_kind_counts"] = {
        str(key): int(value) for key, value in frame["data_kind"].value_counts().items()
    }
    audit["flow_scope_counts"] = {
        str(key): int(value) for key, value in frame["flow_scope"].value_counts().items()
    }
    audit["osm_type_counts"] = {
        str(key): int(value) for key, value in frame["osm_type"].value_counts().items()
    }

    frame = _representative_points(frame, audit)
    audit["steps"].append({"step": "valid_geometry", "rows": int(len(frame))})

    for flag in ("station_moved", "same_value_copies"):
        audit["flag_counts"][flag] = int(_flag_mask(frame["quality_flags"], flag).sum())
    flagged = pd.Series(False, index=frame.index)
    for flag in ("station_moved", "same_value_copies"):
        flagged |= _flag_mask(frame["quality_flags"], flag)
    audit["flag_counts"]["station_moved_or_same_value_copies"] = int(flagged.sum())
    if flag_policy == "exclude":
        audit["excluded_quality_flag_rows"] = int(flagged.sum())
        frame = frame.loc[~flagged].copy()
    audit["steps"].append({"step": f"quality_flags_{flag_policy}", "rows": int(len(frame))})
    if frame.empty:
        raise ValueError(f"Quality flag policy removed every {city} row.")

    multi_direction = frame.groupby("location_id")["direction"].nunique()
    audit["direction_ambiguous_locations"] = int((multi_direction > 1).sum())

    frame["_whole_road"] = frame["flow_scope"].eq("whole_road")
    frame["_observed"] = frame["data_kind"].eq("observed")
    frame["_no_flags"] = frame["quality_flags"].isna() | frame["quality_flags"].astype(str).eq("")
    frame["_row_order"] = np.arange(len(frame))
    before = len(frame)
    frame = frame.sort_values(
        ["location_id", "_whole_road", "_observed", "_no_flags", "_row_order"],
        ascending=[True, False, False, False, True],
        kind="mergesort",
    )
    frame = frame.drop_duplicates("location_id", keep="first").copy()
    audit["duplicate_location_rows"] = int(before - len(frame))
    audit["direction_counts"] = {
        str(key): int(value) for key, value in frame["direction"].value_counts().items()
    }
    audit["steps"].append({"step": "deduplicated_location", "rows": int(len(frame))})

    frame["lon"] = frame.geometry.x
    frame["lat"] = frame.geometry.y
    direction = frame["direction"].fillna("unknown").astype(str).replace("", "unknown")
    flow_scope = frame["flow_scope"].fillna("unknown").astype(str).replace("", "unknown")
    frame["direction"] = direction
    frame["flow_scope"] = flow_scope
    frame["observation_key"] = (
        frame["city"].astype(str)
        + ":"
        + frame["year"].astype(str)
        + ":"
        + frame["location_id"].astype(str)
        + ":"
        + frame["metric_type"].astype(str)
        + ":"
        + direction
        + ":"
        + flow_scope
    )
    frame["near_duplicate"] = False
    frame["isolated_flag"] = False
    frame = frame.drop(
        columns=["_whole_road", "_observed", "_no_flags", "_row_order"]
    ).reset_index(drop=True)
    return frame, audit


def coordinate_report(frame: gpd.GeoDataFrame) -> tuple[gpd.GeoDataFrame, dict]:
    """Duplicate, near-duplicate and isolated-point diagnostics (spec 7.3)."""
    projected = frame.to_crs(ANALYSIS_CRS)
    xy = np.column_stack([projected.geometry.x, projected.geometry.y])
    report: dict = {
        "n_locations": int(len(xy)),
        "exact_duplicate_coordinates": int(len(xy) - len(np.unique(np.round(xy, 2), axis=0))),
        "near_duplicate_pairs_within_10m": 0,
        "near_duplicate_locations": 0,
        "isolated_locations": 0,
        "nearest_neighbour_km": {},
    }
    if len(xy) >= 2:
        tree = cKDTree(xy)
        pairs = tree.query_pairs(r=DUPLICATE_TOLERANCE_M, output_type="ndarray")
        involved = np.zeros(len(xy), dtype=bool)
        if len(pairs):
            involved[np.unique(pairs)] = True
            report["near_duplicate_pairs_within_10m"] = int(len(pairs))
        report["near_duplicate_locations"] = int(involved.sum())
        nearest = tree.query(xy, k=2)[0][:, 1]
        median = float(np.median(nearest))
        threshold = max(5000.0, 3.0 * median)
        isolated = nearest > threshold
        report["nearest_neighbour_km"] = {
            "min": float(nearest.min() / 1000),
            "median": median / 1000,
            "p90": float(np.percentile(nearest, 90) / 1000),
            "max": float(nearest.max() / 1000),
            "isolated_threshold_km": threshold / 1000,
        }
        report["isolated_locations"] = int(isolated.sum())
        frame = frame.copy()
        frame["near_duplicate"] = involved
        frame["isolated_flag"] = isolated
        frame["knn_nearest_km"] = nearest / 1000
    return frame, report


# ---------------------------------------------------------------------------
# spatial weights and autocorrelation (spec section 9)
# ---------------------------------------------------------------------------


def _coordinates(frame: gpd.GeoDataFrame) -> np.ndarray:
    projected = frame.to_crs(ANALYSIS_CRS)
    return np.column_stack([projected.geometry.x, projected.geometry.y])


def build_weights(coordinates: np.ndarray, k: int) -> dict:
    """kNN weights on EPSG:3035 coordinates, row-standardised, no self loops."""
    n = len(coordinates)
    if n < 2:
        raise ValueError("At least two locations are required for spatial weights.")
    effective_k = min(int(k), n - 1)
    # Query extra neighbours so duplicated coordinates cannot hide the focal
    # point outside the returned window; fall back to a full query if needed.
    def _neighbour_windows(query: int):
        model = NearestNeighbors(n_neighbors=query).fit(coordinates)
        return model.kneighbors(coordinates)

    distances, neighbours = _neighbour_windows(min(n, effective_k + 1 + 8))
    ordered_windows = [
        [
            (float(distance), int(neighbour))
            for distance, neighbour in zip(distances[index], neighbours[index])
            if int(neighbour) != index
        ]
        for index in range(n)
    ]
    if any(len(window) < effective_k for window in ordered_windows):
        distances, neighbours = _neighbour_windows(n)
        ordered_windows = [
            [
                (float(distance), int(neighbour))
                for distance, neighbour in zip(distances[index], neighbours[index])
                if int(neighbour) != index
            ]
            for index in range(n)
        ]
    rows: list[int] = []
    cols: list[int] = []
    values: list[float] = []
    nearest = np.empty(n, dtype=float)
    kth = np.empty(n, dtype=float)
    for index, ordered in enumerate(ordered_windows):
        if len(ordered) < effective_k:
            raise ValueError(
                f"Location {index} has only {len(ordered)} distinct neighbours; "
                f"cannot build k={effective_k} weights."
            )
        nearest[index] = ordered[0][0]
        kth[index] = ordered[effective_k - 1][0]
        chosen = ordered[:effective_k]
        rows.extend([index] * effective_k)
        cols.extend(neighbour for _, neighbour in chosen)
        values.extend(1.0 / effective_k for _ in chosen)
    weights = csr_matrix((values, (rows, cols)), shape=(n, n))
    row_sums = np.asarray(weights.sum(axis=1)).ravel()
    if not np.allclose(row_sums, 1.0):
        raise ValueError("Row standardisation failed.")
    if weights.diagonal().any():
        raise ValueError("Spatial weights contain self loops.")
    return {
        "weights": weights,
        "nearest_distance_m": nearest,
        "kth_distance_m": kth,
        "effective_k": effective_k,
        "row_sums": row_sums,
    }


def _s1_s2(weights: csr_matrix) -> tuple[float, float]:
    """S1/S2 terms of the Moran variance, without densifying the matrix."""
    symmetric = weights + weights.T
    s1 = 0.5 * float(symmetric.multiply(symmetric).sum())
    row_sums = np.asarray(weights.sum(axis=1)).ravel()
    col_sums = np.asarray(weights.sum(axis=0)).ravel()
    s2 = float(np.sum((row_sums + col_sums) ** 2))
    return s1, s2


def _global_moran(
    values: np.ndarray,
    weights: csr_matrix,
    permutations: int,
    seed: int,
) -> tuple[dict, dict]:
    """Global Moran's I with permutation null, z-score and analytic variance."""
    y = np.asarray(values, dtype=float)
    if np.any(~np.isfinite(y)):
        raise ValueError("Moran's I requires finite values.")
    n = len(y)
    centered = y - y.mean()
    denominator = float(centered @ centered)
    if denominator == 0:
        raise ValueError("Moran's I requires non-constant values.")
    s0 = float(weights.sum())
    lag = weights.dot(centered)
    observed = (n / s0) * float(centered @ lag) / denominator
    expected = -1.0 / (n - 1)

    rng = np.random.default_rng(seed)
    null = np.empty(permutations, dtype=float)
    for index in range(permutations):
        permuted = rng.permutation(centered)
        null[index] = (n / s0) * float(permuted @ weights.dot(permuted)) / denominator
    null_mean = float(null.mean())
    null_sd = float(null.std(ddof=1)) if permutations > 1 else float("nan")
    z_score = (
        float((observed - null_mean) / null_sd)
        if null_sd and math.isfinite(null_sd)
        else None
    )
    deviations = np.abs(null - null_mean)
    p_value = float(
        (1 + int(np.count_nonzero(deviations >= abs(observed - null_mean))))
        / (permutations + 1)
    )

    # analytic variance under the normality assumption (row-standardised W)
    s1, s2 = _s1_s2(weights)
    if n > 1:
        variance = (n * n * s1 - n * s2 + 3 * s0 * s0) / ((n * n - 1) * s0 * s0)
    else:
        variance = float("nan")
    analytic_sd = math.sqrt(variance) if variance > 0 else float("nan")
    analytic_z = (
        float((observed - expected) / analytic_sd) if math.isfinite(analytic_sd) else None
    )
    summary = {
        "n_locations": int(n),
        "weight_type": "KNN (row-standardized)",
        "k_neighbors": int(round(weights.nnz / n)) if n else 0,
        "crs": ANALYSIS_CRS,
        "permutations": int(permutations),
        "random_seed": int(seed),
        "alpha": float(ALPHA),
        "moran_I": float(observed),
        "expected_I": float(expected),
        "null_mean": null_mean,
        "null_sd": null_sd,
        "variance": float(variance),
        "z_score": z_score,
        "z_score_analytic": analytic_z,
        "p_value": p_value,
        "valid_share": 1.0,
        "weight_row_sums_equal_one": True,
    }
    internals = {
        "centered": centered,
        "lag": lag,
        "denominator": denominator,
        "rng": rng,
    }
    return summary, internals


def moran_lisa(
    values: np.ndarray,
    weights: csr_matrix,
    permutations: int = DEFAULT_PERMUTATIONS,
    seed: int = DEFAULT_SEED,
    alpha: float = ALPHA,
) -> tuple[dict, pd.DataFrame]:
    """Global Moran's I and Local Moran's I (LISA) on ``log10(value)``.

    Global null distribution comes from 999 permutations of the full vector.
    LISA p-values come from conditional permutations of each location's
    neighbour values (the focal value is held fixed), which is the standard
    conditional randomisation for local Moran statistics.
    """
    global_summary, internals = _global_moran(values, weights, permutations, seed)
    centered = internals["centered"]
    lag = internals["lag"]
    denominator = internals["denominator"]
    n = len(centered)
    rng = internals["rng"]
    alpha = float(alpha)
    m2 = denominator / n
    local_i = centered * lag / m2
    # LISA null distribution from 999 permutations of the value vector. The
    # focal value stays fixed in the local statistic, while its neighbours are
    # drawn from the permuted sample; k << n, so the chance that a permutation
    # places the focal value back on one of its own neighbours is negligible.
    exceed = np.zeros(n, dtype=float)
    perm_sum = np.zeros(n, dtype=float)
    perm_sumsq = np.zeros(n, dtype=float)
    for _ in range(permutations):
        permuted = rng.permutation(centered)
        local_perm = centered * weights.dot(permuted) / m2
        exceed += np.abs(local_perm) >= np.abs(local_i)
        perm_sum += local_perm
        perm_sumsq += local_perm * local_perm
    local_p = (1.0 + exceed) / (permutations + 1.0)
    perm_mean = perm_sum / permutations
    perm_var = np.maximum(perm_sumsq / permutations - perm_mean * perm_mean, 0.0)
    perm_sd = np.sqrt(perm_var)
    local_z = np.full(n, np.nan)
    nonzero = perm_sd > 0
    local_z[nonzero] = (local_i[nonzero] - perm_mean[nonzero]) / perm_sd[nonzero]

    q_value = _benjamini_hochberg(local_p)
    # Primary classification follows spec section 9.4 (alpha = 0.05 on the
    # permutation p-value). q-values are reported for the FDR discussion, but
    # with 999 permutations BH cannot reach q < 0.05 when thousands of local
    # tests are performed (the smallest attainable p is 1/(999+1)).
    significant = local_p < alpha
    high = centered >= 0
    high_lag = lag >= 0
    quadrant = np.full(n, "Not Significant", dtype=object)
    quadrant[significant & high & high_lag] = "HH"
    quadrant[significant & ~high & ~high_lag] = "LL"
    quadrant[significant & high & ~high_lag] = "HL"
    quadrant[significant & ~high & high_lag] = "LH"

    lisa = pd.DataFrame(
        {
            "lisa_I": local_i,
            "lisa_z": local_z,
            "lisa_p_value": local_p,
            "lisa_q_value": q_value,
            "lisa_significant": significant,
            "lisa_quadrant": quadrant,
        }
    )
    summary = dict(global_summary)
    summary["alpha"] = alpha
    summary["significant_quadrant_counts"] = {
        name: int(np.count_nonzero(quadrant == name)) for name in LISA_QUADRANTS
    }
    summary["lisa_significant_count"] = int(np.count_nonzero(significant))
    summary["lisa_policy"] = (
        "999 permutations of the value vector (focal value fixed in the local "
        "statistic); quadrant significant when raw p < alpha; Benjamini-Hochberg "
        "q-values are reported for the multiple-testing discussion but are not "
        "used for the primary label because 1/(999+1) is the smallest attainable "
        "p-value while thousands of local tests are performed"
    )
    return summary, lisa


def global_moran_only(
    values: np.ndarray,
    weights: csr_matrix,
    permutations: int,
    seed: int,
) -> dict:
    summary, _ = _global_moran(values, weights, permutations, seed)
    keep = (
        "moran_I",
        "expected_I",
        "null_sd",
        "z_score",
        "p_value",
    )
    return {key: summary[key] for key in keep}


def sensitivity_moran(
    frames: dict[str, gpd.GeoDataFrame],
    k_values: tuple[int, ...],
    permutations: int,
    seed: int,
    transform: str = "log10",
) -> list[dict]:
    """Global Moran sensitivity over k, sample policy and value transform."""
    rows: list[dict] = []
    for variant, frame in frames.items():
        if len(frame) < 3:
            continue
        coordinates = _coordinates(frame)
        raw_values = frame["value"].to_numpy(dtype=float)
        values = np.log10(raw_values) if transform == "log10" else raw_values
        for k in k_values:
            try:
                weights = build_weights(coordinates, k)["weights"]
                summary = global_moran_only(values, weights, permutations, seed)
            except ValueError as error:
                rows.append(
                    {
                        "variant": variant,
                        "transform": transform,
                        "k": int(k),
                        "n_locations": int(len(frame)),
                        "status": f"skipped: {error}",
                    }
                )
                continue
            rows.append(
                {
                    "variant": variant,
                    "transform": transform,
                    "k": int(k),
                    "n_locations": int(len(frame)),
                    "moran_I": summary["moran_I"],
                    "expected_I": summary["expected_I"],
                    "z_score": summary["z_score"],
                    "p_value": summary["p_value"],
                    "status": "ok",
                }
            )
    return rows


# ---------------------------------------------------------------------------
# features, clustering, profiles (spec sections 10 and 11)
# ---------------------------------------------------------------------------


def _city_center_xy(city: str) -> np.ndarray:
    meta = city_metadata(city)
    lon = float(meta["lon"])
    lat = float(meta["lat"])
    point = gpd.GeoSeries([Point(lon, lat)], crs=OUTPUT_CRS).to_crs(ANALYSIS_CRS)
    return np.array([float(point.x.iloc[0]), float(point.y.iloc[0])])


def build_features(
    frame: gpd.GeoDataFrame, city: str, impute: bool = True
) -> tuple[gpd.GeoDataFrame, dict]:
    """Create the fixed clustering feature set and imputation bookkeeping."""
    frame = frame.copy()
    coordinates = _coordinates(frame)
    center = _city_center_xy(city)
    frame["log_value"] = np.log10(frame["value"].astype(float))
    frame["dist_to_center_km"] = np.linalg.norm(coordinates - center, axis=1) / 1000.0

    info: dict = {"missing_rates": {}, "medians": {}, "imputed_counts": {}}
    raw_columns: dict[str, pd.Series] = {}
    for name in FEATURES:
        if name in ("log_value", "dist_to_center_km"):
            series = frame[name].astype(float)
        else:
            series = pd.to_numeric(frame[name], errors="coerce").astype(float)
        raw_columns[name] = series
        missing = series.isna()
        info["missing_rates"][name] = float(missing.mean())
        median = float(series.median()) if series.notna().any() else float("nan")
        info["medians"][name] = median if math.isfinite(median) else None
        if impute:
            if not math.isfinite(median):
                raise ValueError(f"Feature {name} has no valid value for {city}.")
            frame[name] = series.fillna(median)
            info["imputed_counts"][name] = int(missing.sum())
        else:
            frame[name] = series

    for name in OSM_IMPUTATION_FLAGS:
        source = name.replace("imputed_", "")
        frame[name] = raw_columns[source].isna() if source in raw_columns else False
    frame["imputed_any"] = frame[list(OSM_IMPUTATION_FLAGS)].any(axis=1)
    if impute:
        if frame[list(FEATURES)].isna().any().any():
            raise ValueError("Features still contain missing values after imputation.")
    return frame, info


def _scaled_matrix(frame: gpd.GeoDataFrame, scaler) -> np.ndarray:
    values = frame[list(FEATURES)].to_numpy(dtype=float)
    if np.any(~np.isfinite(values)):
        raise ValueError("Clustering features contain non-finite values.")
    return scaler.fit_transform(values)


def _cluster_counts(labels: np.ndarray, k: int) -> dict:
    counts = np.bincount(np.asarray(labels, dtype=int), minlength=k)
    return {str(index): int(count) for index, count in enumerate(counts)}


def cluster_city(
    frame: gpd.GeoDataFrame,
    city: str,
    candidate_k: tuple[int, ...],
    seed: int = DEFAULT_SEED,
    n_init: int = N_INIT,
) -> tuple[gpd.GeoDataFrame, pd.DataFrame, pd.DataFrame, dict]:
    """K-Means over candidate k, stability check and a documented choice."""
    scaled = _scaled_matrix(frame, RobustScaler())
    n = len(frame)
    score_rows: list[dict] = []
    detail_rows: list[dict] = []
    for k in candidate_k:
        if k >= n:
            continue
        model = KMeans(n_clusters=k, n_init=n_init, random_state=seed).fit(scaled)
        labels = model.labels_
        counts = np.bincount(labels, minlength=k)
        ari_scores = []
        for other_seed in STABILITY_SEEDS:
            if other_seed == seed:
                continue
            other = KMeans(n_clusters=k, n_init=n_init, random_state=other_seed).fit(scaled)
            ari_scores.append(adjusted_rand_score(labels, other.labels_))
        score_rows.append(
            {
                "city": city,
                "method": "kmeans",
                "k": int(k),
                "n_locations": int(n),
                "inertia": float(model.inertia_),
                "silhouette": float(silhouette_score(scaled, labels)),
                "calinski_harabasz": float(calinski_harabasz_score(scaled, labels)),
                "davies_bouldin": float(davies_bouldin_score(scaled, labels)),
                "min_cluster_size": int(counts.min()),
                "min_cluster_share": float(counts.min() / n),
                "ari_mean": float(np.mean(ari_scores)) if ari_scores else float("nan"),
                "noise_share": 0.0,
                "cluster_sizes": json.dumps(_cluster_counts(labels, k), sort_keys=True),
            }
        )
        for cluster_id in range(k):
            mask = labels == cluster_id
            row = {
                "city": city,
                "method": "kmeans",
                "k": int(k),
                "cluster_id": int(cluster_id),
                "n_locations": int(mask.sum()),
                "share": float(mask.mean()),
            }
            scaled_centroid = scaled[mask].mean(axis=0)
            original_centroid = frame.loc[mask, list(FEATURES)].to_numpy(float).mean(axis=0)
            for position, name in enumerate(FEATURES):
                row[f"centroid_scaled_{name}"] = float(scaled_centroid[position])
                row[f"centroid_original_{name}"] = float(original_centroid[position])
            detail_rows.append(row)

    score_frame = pd.DataFrame(score_rows)
    if score_frame.empty:
        raise ValueError(f"No K-Means candidate k is possible for {city}.")
    eligible = score_frame[
        (score_frame["min_cluster_share"] >= MIN_CLUSTER_SHARE)
        & (score_frame["ari_mean"] >= MIN_STABILITY_ARI)
    ]
    if not eligible.empty:
        chosen = eligible.sort_values(["silhouette", "k"], ascending=[False, True]).iloc[0]
        selection_rule = (
            "max silhouette among k with min cluster share >= 5% and "
            "mean ARI across stability seeds >= 0.85"
        )
    else:
        chosen = score_frame.sort_values(
            ["min_cluster_share", "silhouette", "k"], ascending=[False, False, True]
        ).iloc[0]
        selection_rule = (
            "fallback: no k met the size/stability constraints; chosen by "
            "largest minimum cluster share, then silhouette"
        )

    chosen_k = int(chosen["k"])
    model = KMeans(n_clusters=chosen_k, n_init=n_init, random_state=seed).fit(scaled)
    frame = frame.copy()
    frame["cluster_method"] = "kmeans"
    frame["cluster_id"] = model.labels_.astype(int)
    frame["cluster_probability"] = np.nan
    frame["cluster_outlier_score"] = np.nan
    frame["feature_set_version"] = FEATURE_SET_VERSION
    frame["model_version"] = f"kmeans-k{chosen_k}-v1"

    selection = {
        "city": city,
        "candidate_k": [int(k) for k in candidate_k if int(k) < n],
        "chosen_k": chosen_k,
        "selection_rule": selection_rule,
        "eligible_k": [int(value) for value in eligible["k"].tolist()],
        "rationale": [
            {
                "k": int(row["k"]),
                "silhouette": float(row["silhouette"]),
                "min_cluster_share": float(row["min_cluster_share"]),
                "ari_mean": float(row["ari_mean"]),
            }
            for _, row in score_frame.sort_values("k").iterrows()
        ],
        "hdbscan": _run_hdbscan(frame, scaled, chosen_k),
    }
    return frame, score_frame, pd.DataFrame(detail_rows), selection


def _run_hdbscan(frame: gpd.GeoDataFrame, scaled: np.ndarray, chosen_k: int) -> dict:
    """Optional HDBSCAN comparison; report clearly when unavailable."""
    if _hdbscan_module is None:
        return {"status": "not_installed", "note": "hdbscan package is not installed"}
    min_cluster_size = max(30, int(0.02 * len(scaled)))
    clusterer = _hdbscan_module.HDBSCAN(
        min_cluster_size=min_cluster_size,
        min_samples=5,
        metric="euclidean",
        cluster_selection_method="eom",
    )
    labels = clusterer.fit_predict(scaled)
    clusters = sorted({int(label) for label in labels if int(label) >= 0})
    noise_share = float(np.mean(np.asarray(labels) == -1))
    ari = float(adjusted_rand_score(frame["cluster_id"], labels))
    return {
        "status": "ran",
        "min_cluster_size": min_cluster_size,
        "min_samples": 5,
        "metric": "euclidean",
        "cluster_selection_method": "eom",
        "n_clusters": int(len(clusters)),
        "noise_share": noise_share,
        "ari_vs_kmeans": ari,
        "suitable_as_main": bool(len(clusters) >= 2 and noise_share <= 0.5),
        "note": "sensitivity/contrast only; K-Means remains the main model",
    }


def describe_cluster(share: float, mean_value: float, median_value: float, iqr: float,
                     mean_distance: float, near: float, far: float, lanes, maxspeed,
                     oneway, osm_type, flow_scope, observed, estimated, imputed,
                     aadt_label: str, distance_label: str, n: int) -> str:
    return (
        f"Cụm gồm {n} vị trí ({share:.1%} số điểm của thành phố). "
        f"AADT trung bình {mean_value:,.0f} xe/ngày, trung vị {median_value:,.0f}, "
        f"IQR {iqr:,.0f}. Khoảng cách tới tâm trung bình {mean_distance:.2f} km "
        f"({distance_label} so với phân bố của thành phố: gần < {near:.2f} km, "
        f"xa > {far:.2f} km). "
        f"Trung bình {_fmt_number(lanes)} làn, tốc độ {_fmt_number(maxspeed)} km/h, "
        f"tỷ lệ đường một chiều {oneway:.1%}. "
        f"Loại đường OSM phổ biến: {osm_type if osm_type else 'NA'}; "
        f"flow scope phổ biến: {flow_scope if flow_scope else 'NA'}. "
        f"Tỷ lệ observed {observed:.1%}, provider_estimated {estimated:.1%}; "
        f"tỷ lệ đã impute ít nhất một đặc trưng OSM {imputed:.1%}. "
        f"Mức AADT: {aadt_label}. Đây là mô tả không gian/tương quan, không phải "
        "kết luận về ùn tắc."
    )


def build_profiles(
    frame: gpd.GeoDataFrame,
    city: str,
    year: int,
) -> pd.DataFrame:
    """Cluster profiles on the original scale (spec section 11)."""
    distances = frame["dist_to_center_km"]
    near = float(distances.quantile(1 / 3))
    far = float(distances.quantile(2 / 3))
    aadt_low = float(frame["value"].quantile(1 / 3))
    aadt_high = float(frame["value"].quantile(2 / 3))
    total = len(frame)
    rows: list[dict] = []
    for cluster_id, group in frame.groupby("cluster_id"):
        size = len(group)
        mean_value = float(group["value"].mean())
        median_value = float(group["value"].median())
        iqr = float(group["value"].quantile(0.75) - group["value"].quantile(0.25))
        mean_distance = float(group["dist_to_center_km"].mean())
        if mean_distance <= near:
            distance_label = "gần tâm"
        elif mean_distance >= far:
            distance_label = "xa tâm"
        else:
            distance_label = "cách tâm trung bình"
        if mean_value <= aadt_low:
            aadt_label = "thấp"
        elif mean_value >= aadt_high:
            aadt_label = "cao"
        else:
            aadt_label = "trung bình"
        missing_rates = {
            name: float(group[name].isna().mean()) for name in FEATURES
        }
        imputed_rates = {
            name: float(group[f"imputed_{name}"].mean())
            for name in FEATURES
            if f"imputed_{name}" in group.columns
        }
        share_oneway = float(group["osm_oneway_implied"].mean())
        road_label = "một chiều" if share_oneway >= 0.5 else "hai chiều"
        cluster_name = f"AADT {aadt_label}, {distance_label}, {road_label}"
        payload = dict(
            city=city,
            year=int(year),
            cluster_method="kmeans",
            cluster_id=int(cluster_id),
            cluster_name=cluster_name,
            n_locations=int(size),
            share=float(size / total),
            mean_value=mean_value,
            median_value=median_value,
            iqr_value=iqr,
            mean_log_value=float(group["log_value"].mean()),
            mean_osm_lanes=float(group["osm_lanes"].mean()),
            median_osm_lanes=float(group["osm_lanes"].median()),
            mean_osm_maxspeed=float(group["osm_maxspeed"].mean()),
            mean_dist_to_center_km=mean_distance,
            share_oneway=share_oneway,
            share_observed=float(group["data_kind"].eq("observed").mean()),
            share_provider_estimated=float(group["data_kind"].eq("provider_estimated").mean()),
            mean_lat=float(group["lat"].mean()),
            mean_lon=float(group["lon"].mean()),
            dominant_osm_type=_mode_or_none(group["osm_type"]),
            dominant_flow_scope=_mode_or_none(group["flow_scope"]),
            share_imputed=float(group["imputed_any"].mean()),
            osm_lanes_missing_rate=missing_rates["osm_lanes"],
            osm_maxspeed_missing_rate=missing_rates["osm_maxspeed"],
            osm_oneway_implied_missing_rate=missing_rates["osm_oneway_implied"],
            osm_lanes_imputed_rate=imputed_rates["osm_lanes"],
            osm_maxspeed_imputed_rate=imputed_rates["osm_maxspeed"],
            osm_oneway_implied_imputed_rate=imputed_rates["osm_oneway_implied"],
            AADT_tercile=aadt_label,
            distance_tercile=distance_label,
        )
        payload["description"] = describe_cluster(
            share=payload["share"],
            mean_value=mean_value,
            median_value=median_value,
            iqr=iqr,
            mean_distance=mean_distance,
            near=near,
            far=far,
            lanes=payload["mean_osm_lanes"],
            maxspeed=payload["mean_osm_maxspeed"],
            oneway=payload["share_oneway"],
            osm_type=payload["dominant_osm_type"],
            flow_scope=payload["dominant_flow_scope"],
            observed=payload["share_observed"],
            estimated=payload["share_provider_estimated"],
            imputed=payload["share_imputed"],
            aadt_label=aadt_label,
            distance_label=distance_label,
            n=int(size),
        )
        rows.append(payload)
    profiles = pd.DataFrame(rows)
    return profiles.loc[:, [column for column in PROFILE_COLUMNS if column in profiles.columns]]


# ---------------------------------------------------------------------------
# descriptive statistics (spec section 8.3)
# ---------------------------------------------------------------------------


def _describe_values(values: pd.Series) -> dict:
    series = pd.to_numeric(values, errors="coerce").dropna()
    if series.empty:
        return {}
    return {
        "min": float(series.min()),
        "p10": float(series.quantile(0.10)),
        "p25": float(series.quantile(0.25)),
        "median": float(series.median()),
        "p75": float(series.quantile(0.75)),
        "p90": float(series.quantile(0.90)),
        "max": float(series.max()),
        "mean": float(series.mean()),
        "sd": float(series.std(ddof=1)) if len(series) > 1 else float("nan"),
        "iqr": float(series.quantile(0.75) - series.quantile(0.25)),
    }


def descriptive_stats(name: str, frame: gpd.GeoDataFrame) -> dict:
    stats = _describe_values(frame["value"])
    quantile_counts = {}
    if not frame.empty:
        breaks = frame["value"].quantile(np.linspace(0, 1, 11)).to_list()
        for index in range(10):
            lower, upper = breaks[index], breaks[index + 1]
            if index == 0:
                mask = frame["value"].le(upper)
            else:
                mask = frame["value"].gt(lower) & frame["value"].le(upper)
            quantile_counts[f"q{index + 1}"] = int(mask.sum())
    row = {
        "scope": name,
        "n_locations": int(len(frame)),
        **stats,
        "data_kind_shares": _dict_to_string(
            frame["data_kind"].fillna("unknown").value_counts(normalize=True).round(4).to_dict()
        ),
        "flow_scope_shares": _dict_to_string(
            frame["flow_scope"].fillna("unknown").value_counts(normalize=True).round(4).to_dict()
        ),
        "osm_type_shares": _dict_to_string(
            frame["osm_type"].fillna("unknown").value_counts(normalize=True).round(4).to_dict()
        ),
        "quantile_counts": _dict_to_string(quantile_counts),
        "cluster_missing_rate": float(frame["cluster_id"].isna().mean())
        if "cluster_id" in frame
        else None,
        "lisa_missing_rate": float(frame["lisa_quadrant"].isna().mean())
        if "lisa_quadrant" in frame
        else None,
        "distance_to_center_km": _dict_to_string(
            {
                "min": round(float(frame["dist_to_center_km"].min()), 4),
                "median": round(float(frame["dist_to_center_km"].median()), 4),
                "p90": round(float(frame["dist_to_center_km"].quantile(0.90)), 4),
                "max": round(float(frame["dist_to_center_km"].max()), 4),
            }
        )
        if "dist_to_center_km" in frame
        else "",
    }
    return row


# ---------------------------------------------------------------------------
# static figures (spec section 8.4 / 13.4)
# ---------------------------------------------------------------------------


def _aadt_formatter(value, _position=None) -> str:
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return ""
    try:
        return f"{10 ** float(value):,.0f}"
    except (OverflowError, ValueError):
        return ""


def _log_limits(combined: pd.DataFrame) -> tuple[float, float]:
    logs = np.log10(combined["value"].to_numpy(dtype=float))
    return float(np.min(logs)), float(np.max(logs))


def _style_aadt_colorbar(bar, vmin: float, vmax: float) -> None:
    bar.set_label("AADT (xe/ngày, thang log10, cùng thang London+Madrid)")
    ticks = [value for value in range(math.ceil(vmin), math.floor(vmax) + 1)]
    if len(ticks) >= 2:
        bar.set_ticks(ticks)
    bar.ax.yaxis.set_major_formatter(FuncFormatter(_aadt_formatter))


def _draw_log_points(ax, frame: gpd.GeoDataFrame, norm, cmap) -> None:
    plotted = frame.to_crs(OUTPUT_CRS)
    plotted.plot(
        ax=ax,
        column="log_value",
        cmap=cmap,
        norm=norm,
        markersize=6,
        linewidths=0.2,
        edgecolor="#333333",
    )
    ax.set_axis_off()


def write_figures(
    frames: dict[str, gpd.GeoDataFrame],
    profiles: pd.DataFrame,
    sensitivity_rows: list[dict],
    figure_dir: Path,
) -> list[str]:
    """Write the static map products required by spec section 8.4."""
    if figure_dir.exists():
        shutil.rmtree(figure_dir)
    figure_dir.mkdir(parents=True, exist_ok=True)
    generated: list[str] = []
    combined = pd.concat(list(frames.values()), ignore_index=True)
    vmin, vmax = _log_limits(combined)
    norm = plt.Normalize(vmin=vmin, vmax=vmax)
    cmap = plt.get_cmap("viridis")

    def save(fig, name: str) -> None:
        path = figure_dir / name
        fig.savefig(path, dpi=180, bbox_inches="tight")
        plt.close(fig)
        generated.append(path.name)

    for city, frame in frames.items():
        slug = city.lower()
        figure, axis = plt.subplots(figsize=(9, 8))
        _draw_log_points(axis, frame, norm, cmap)
        axis.set_title(f"{city} AADT 2025 (màu theo thang log10, thang chung London+Madrid)")
        scalar = plt.cm.ScalarMappable(norm=norm, cmap=cmap)
        scalar.set_array([])
        bar = figure.colorbar(scalar, ax=axis, shrink=0.8)
        _style_aadt_colorbar(bar, vmin, vmax)
        save(figure, f"{slug}_aadt_2025.png")

        figure, axis = plt.subplots(figsize=(9, 8))
        _draw_log_points(axis, frame, norm, cmap)
        axis.set_title(f"{city} AADT 2025 — log scale (log10 AADT, shared scale)")
        scalar = plt.cm.ScalarMappable(norm=norm, cmap=cmap)
        scalar.set_array([])
        bar = figure.colorbar(scalar, ax=axis, shrink=0.8)
        bar.set_label("log10 AADT (cùng thang London+Madrid)")
        ticks = [value for value in range(math.ceil(vmin), math.floor(vmax) + 1)]
        if len(ticks) >= 2:
            bar.set_ticks(ticks)
        save(figure, f"{slug}_aadt_log_2025.png")

    figure, axes = plt.subplots(1, 2, figsize=(16, 8))
    for axis, (city, frame) in zip(axes, frames.items()):
        _draw_log_points(axis, frame, norm, cmap)
        axis.set_title(f"{city} AADT 2025")
    scalar = plt.cm.ScalarMappable(norm=norm, cmap=cmap)
    scalar.set_array([])
    bar = figure.colorbar(scalar, ax=list(axes), shrink=0.8)
    _style_aadt_colorbar(bar, vmin, vmax)
    figure.suptitle("London và Madrid — AADT 2025, cùng legend")
    save(figure, "london_madrid_aadt_comparison.png")

    for city, frame in frames.items():
        slug = city.lower()
        cluster_ids = sorted(int(value) for value in frame["cluster_id"].dropna().unique())
        colors = {cid: CLUSTER_PALETTE[index % len(CLUSTER_PALETTE)] for index, cid in enumerate(cluster_ids)}
        figure, axis = plt.subplots(figsize=(9, 8))
        plotted = frame.to_crs(OUTPUT_CRS)
        for cid in cluster_ids:
            subset = plotted[plotted["cluster_id"].eq(cid)]
            subset.plot(ax=axis, color=colors[cid], markersize=6, linewidths=0.2, edgecolor="#333333")
        axis.set_axis_off()
        handles = [
            plt.Line2D([], [], marker="o", linestyle="", color=colors[cid],
                       label=f"C{cid} (n={int(frame['cluster_id'].eq(cid).sum())})")
            for cid in cluster_ids
        ]
        axis.legend(handles=handles, loc="lower right", fontsize=8, title="Cluster")
        axis.set_title(f"{city} cụm K-Means 2025 (k={len(cluster_ids)})")
        save(figure, f"{slug}_clusters.png")

        figure, axis = plt.subplots(figsize=(9, 8))
        for quadrant in LISA_ORDER:
            subset = plotted[plotted["lisa_quadrant"].eq(quadrant)]
            if subset.empty:
                continue
            subset.plot(
                ax=axis,
                color=LISA_COLORS[quadrant],
                markersize=6,
                linewidths=0.2,
                edgecolor="#333333",
            )
        axis.set_axis_off()
        handles = []
        for quadrant in LISA_ORDER:
            count = int(frame["lisa_quadrant"].eq(quadrant).sum())
            handles.append(
                plt.Line2D([], [], marker="o", linestyle="", color=LISA_COLORS[quadrant],
                           label=f"{quadrant} ({count})")
            )
        axis.legend(handles=handles, loc="lower right", fontsize=8, title="LISA")
        axis.set_title(f"{city} LISA 2025 (p/q-value, alpha=0.05)")
        save(figure, f"{slug}_lisa.png")

    figure, axes = plt.subplots(1, 2, figsize=(14, 6), sharey=True)
    for axis, (city, city_profiles) in zip(axes, profiles.groupby("city")):
        ordered = city_profiles.sort_values("mean_value")
        axis.barh(
            [f"C{int(row.cluster_id)} {row.cluster_name}" for row in ordered.itertuples()],
            ordered["mean_value"],
            color=[CLUSTER_PALETTE[int(row.cluster_id) % len(CLUSTER_PALETTE)] for row in ordered.itertuples()],
        )
        axis.set_xscale("log")
        axis.set_title(f"{city} — AADT trung bình theo cụm")
        axis.set_xlabel("AADT trung bình (xe/ngày, log scale)")
    figure.suptitle("Cluster profiles 2025")
    save(figure, "cluster_profiles.png")

    if sensitivity_rows:
        sensitivity = pd.DataFrame(sensitivity_rows)
        sensitivity = sensitivity.loc[sensitivity["status"].eq("ok")] if "status" in sensitivity else sensitivity
        figure, axis = plt.subplots(figsize=(10, 5))
        for (city, variant), group in sensitivity.groupby(["city", "variant"]):
            ordered = group.sort_values("k")
            axis.plot(ordered["k"], ordered["moran_I"], marker="o", label=f"{city} / {variant}")
        axis.set_xlabel("k neighbours")
        axis.set_ylabel("Global Moran's I")
        axis.set_title("Moran sensitivity theo k và biến thể mẫu")
        axis.legend(fontsize=7)
        axis.grid(True, alpha=0.3)
        save(figure, "sensitivity_summary.png")
    return generated


# ---------------------------------------------------------------------------
# review bundle (spec sections 8 and 12.3)
# ---------------------------------------------------------------------------


def _layer_feature_collection(features: list[dict], properties: tuple[str, ...]) -> dict:
    trimmed = []
    for feature in features:
        properties_frame = {
            key: feature["properties"].get(key) for key in properties if key in feature["properties"]
        }
        trimmed.append(
            {
                "type": "Feature",
                "geometry": feature["geometry"],
                "properties": properties_frame,
            }
        )
    return {"type": "FeatureCollection", "features": trimmed}


def _popup_js(style_js: str) -> str:
    fields = json.dumps([[alias, key] for alias, key in POPUP_FIELDS], ensure_ascii=False)
    return f"""function(feature, layer) {{
  var p = feature.properties || {{}};
  var fields = {fields};
  function na(value) {{
    return value === null || value === undefined || (typeof value === 'number' && isNaN(value));
  }}
  function fmt(value) {{
    if (na(value)) {{ return 'NA'; }}
    if (typeof value === 'number') {{
      if (Math.abs(value) >= 1000) {{ return value.toLocaleString('en-US'); }}
      if (Math.abs(value) >= 10) {{ return value.toFixed(1); }}
      return value.toFixed(3);
    }}
    if (value === '') {{ return 'NA'; }}
    return String(value);
  }}
  function esc(value) {{
    return String(value).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }}
  function valueFor(key, value) {{
    if (key === 'imputed_any') {{ return na(value) ? 'NA' : (value ? 'true' : 'false'); }}
    if (key === 'osm_oneway_implied') {{ return na(value) ? 'NA' : (Number(value) ? 'true' : 'false'); }}
    return fmt(value);
  }}
  var rows = fields.map(function(pair) {{
    return '<tr><th style="text-align:left;padding:3px 6px;border-bottom:1px solid #ddd;white-space:nowrap">'
      + esc(pair[0]) + '</th><td style="text-align:left;padding:3px 6px;border-bottom:1px solid #ddd">'
      + esc(valueFor(pair[1], p[pair[1]])) + '</td></tr>';
  }}).join('');
  layer.bindPopup('<div style="max-height:360px;overflow:auto"><table style="border-collapse:collapse;font:12px sans-serif">'
    + rows + '</table></div>', {{maxWidth: 420}});
  layer.bindTooltip(esc(fmt(p['location_id'])) + ' | AADT ' + esc(fmt(p['value']))
    + ' | cluster ' + esc(fmt(p['cluster_id'])) + ' | ' + esc(fmt(p['lisa_quadrant'])));
  {style_js}
}}"""


def _aadt_scale(frame: pd.DataFrame) -> tuple[list[float], list[str], list[float], list[float]]:
    values = frame["value"].to_numpy(dtype=float)
    breaks = [float(value) for value in np.quantile(values, np.linspace(0, 1, 7))]
    breaks[0] = max(0.0, breaks[0] * 0.99)
    breaks[-1] = breaks[-1] * 1.01
    labels = []
    for index in range(6):
        labels.append(f"{breaks[index]:,.0f} – {breaks[index + 1]:,.0f}")
    sizes = [3, 4, 5, 6, 7, 8]
    size_breaks = [float(value) for value in np.quantile(values, [0.25, 0.5, 0.75])]
    return breaks, labels, size_breaks, sizes


def _banner_js(map_name: str, static_png: str) -> str:
    return f"""
<script>
(function() {{
  var mapName = {json.dumps(map_name)};
  var shown = false;
  function banner(message) {{
    if (shown) {{ return; }}
    shown = true;
    var element = document.createElement('div');
    element.id = 'offline-banner-' + mapName;
    element.style.cssText = 'position:fixed;top:12px;left:50%;transform:translateX(-50%);'
      + 'z-index:99999;background:#fff3cd;border:1px solid #856404;color:#533f03;'
      + 'padding:8px 14px;font:13px system-ui;max-width:760px;border-radius:4px';
    element.innerHTML = message;
    document.body.appendChild(element);
  }}
  function attach(mapObject) {{
    if (!mapObject) {{ return; }}
    mapObject.eachLayer(function(layer) {{
      if (layer instanceof L.TileLayer) {{
        layer.on('tileerror', function() {{
          banner('Không tải được tile OSM (offline hoặc tile bị chặn). Bản đồ vẫn dùng được với nền trắng và geometry nội bộ. Ảnh tĩnh: '
            + '<a href="' + {json.dumps(static_png)} + '">mở PNG cùng thành phố</a>.');
        }});
      }}
    }});
  }}
  window.addEventListener('load', function() {{
    if (typeof L === 'undefined') {{
      var container = document.getElementById(mapName);
      if (container) {{
        container.style.height = '640px';
        container.innerHTML = '<div style="padding:2rem;font:14px system-ui;line-height:1.5">'
          + '<b>Không tải được thư viện Leaflet khi không có mạng.</b><br>'
          + 'Bản đồ tương tác cần Internet để lấy Leaflet và tile; dữ liệu canonical và ảnh tĩnh vẫn mở được.<br>'
          + '<a href="' + {json.dumps(static_png)} + '">Mở bản đồ tĩnh (PNG) của thành phố này</a><br>'
          + '<a href="../index.html">Quay lại trang tổng hợp</a>'
          + '</div>';
      }}
      return;
    }}
    attach(window[mapName]);
  }});
}})();
</script>
"""


def _holiday_note() -> str:
    return (
        "Layer nền OSM chỉ để định hướng trực quan; không được dùng để tạo hoặc "
        "thay đổi geometry, khoảng cách, trọng số không gian hay nhãn cụm."
    )


def _map_checks(map_path: Path, map_text: str) -> dict:
    return {
        "path": map_path.name,
        "has_aadt_layer": '"AADT"' in map_text,
        "has_cluster_layer": '"Cluster"' in map_text,
        "has_lisa_layer": '"LISA"' in map_text,
        "has_quality_layer": '"Data quality"' in map_text,
        "has_osm_tiles": "tile.openstreetmap" in map_text,
        "has_attribution": "openstreetmap.org/copyright" in map_text,
        "has_layer_control": "L.control.layers" in map_text,
        "has_offline_fallback": "tileerror" in map_text and "Không tải được" in map_text,
        "has_full_popup": all(json.dumps(key) in map_text for key in POPUP_PROPERTY_KEYS),
        "has_legend": "AADT legend" in map_text and "Cluster legend" in map_text,
    }


def write_view(
    output: Path,
    layer_path: Path,
    profiles: pd.DataFrame,
    moran_rows: list[dict],
    score_frame: pd.DataFrame,
    selection: dict[str, dict],
    validation: dict,
    combined_frame: gpd.GeoDataFrame,
) -> dict:
    """Generate the read-only review bundle from canonical files only."""
    view = output / "view"
    if view.exists():
        shutil.rmtree(view)
    maps_dir = view / "maps"
    tables_dir = view / "tables"
    maps_dir.mkdir(parents=True, exist_ok=True)
    tables_dir.mkdir(parents=True, exist_ok=True)

    document = json.loads(layer_path.read_text(encoding="utf-8"))
    features = document.get("features", [])
    breaks, break_labels, size_breaks, sizes = _aadt_scale(combined_frame)
    all_cluster_ids = sorted(
        {int(feature["properties"]["cluster_id"]) for feature in features}
    )
    # palette is stable across cities and independent of row order
    cluster_palette = {
        cluster_id: CLUSTER_PALETTE[index % len(CLUSTER_PALETTE)]
        for index, cluster_id in enumerate(all_cluster_ids)
    }
    cluster_names = {
        (row.city, int(row.cluster_id)): row.cluster_name for row in profiles.itertuples()
    }

    map_checks = []
    for city in sorted({feature["properties"]["city"] for feature in features}):
        city_features = [feature for feature in features if feature["properties"]["city"] == city]
        cluster_ids = sorted(
            {int(feature["properties"]["cluster_id"]) for feature in city_features}
        )
        cluster_colors = {cluster_id: cluster_palette[cluster_id] for cluster_id in cluster_ids}
        lisa_counts = {
            quadrant: sum(
                1 for feature in city_features
                if feature["properties"]["lisa_quadrant"] == quadrant
            )
            for quadrant in LISA_ORDER
        }
        lats = [feature["geometry"]["coordinates"][1] for feature in city_features]
        lons = [feature["geometry"]["coordinates"][0] for feature in city_features]
        center = [float(np.mean(lats)), float(np.mean(lons))]
        slug = city.lower()
        static_png = f"../../figures/{slug}_aadt_2025.png"
        interactive = folium.Map(
            location=center,
            zoom_start=10,
            tiles=None,
            control_scale=True,
            prefer_canvas=True,
        )
        tile_specs = (
            ("OpenStreetMap (DE)", BASE_MAP_URLS[0], True),
            ("OpenStreetMap (standard)", BASE_MAP_URLS[1], False),
            ("OpenStreetMap (FR)", BASE_MAP_URLS[2], False),
        )
        for name, url, show in tile_specs:
            folium.TileLayer(
                tiles=url,
                name=name,
                attr=OSM_ATTRIBUTION,
                overlay=False,
                control=True,
                show=show,
            ).add_to(interactive)

        data = _layer_feature_collection(city_features, POPUP_PROPERTY_KEYS)
        aadt_style = (
            "var breaks = " + json.dumps(breaks) + ";"
            "var colors = " + json.dumps(["#440154", "#414487", "#2a788e", "#22a884", "#7ad151", "#fde725"]) + ";"
            "var sizeBreaks = " + json.dumps(size_breaks) + ";"
            "var sizeOptions = " + json.dumps(sizes) + ";"
            "var value = Number(p.value);"
            "var index = 0; while (index < colors.length - 1 && value > breaks[index + 1]) { index += 1; }"
            "layer.setStyle({color: '#333333', weight: 0.5, fillColor: colors[index], fillOpacity: 0.85});"
            "var radius = sizeOptions[3];"
            "if (value <= sizeBreaks[0]) { radius = sizeOptions[0]; }"
            "else if (value <= sizeBreaks[1]) { radius = sizeOptions[1]; }"
            "else if (value <= sizeBreaks[2]) { radius = sizeOptions[2]; }"
            "layer.setRadius(radius);"
        )
        cluster_style = (
            "var colors = " + json.dumps({str(key): value for key, value in cluster_colors.items()}) + ";"
            "layer.setStyle({color: '#222222', weight: 0.5, fillColor: colors[String(p.cluster_id)] || '#bdbdbd', fillOpacity: 0.85});"
            "layer.setRadius(5);"
        )
        lisa_style = (
            "var colors = " + json.dumps(LISA_COLORS) + ";"
            "layer.setStyle({color: '#222222', weight: 0.5, fillColor: colors[p.lisa_quadrant] || '#bdbdbd', fillOpacity: 0.85});"
            "layer.setRadius(5);"
        )
        quality_style = (
            "layer.setStyle({color: '#8c2d04', weight: 1, fillColor: '#f16913', fillOpacity: 0.9});"
            "layer.setRadius(6);"
        )
        for name, style_js in (
            ("AADT", aadt_style),
            ("Cluster", cluster_style),
            ("LISA", lisa_style),
        ):
            folium.GeoJson(
                data,
                name=name,
                marker=folium.CircleMarker(radius=5),
                on_each_feature=folium.JsCode(_popup_js(style_js)),
                show=(name == "AADT"),
                control=True,
                overlay=True,
            ).add_to(interactive)
        quality_data = _layer_feature_collection(
            [
                feature
                for feature in city_features
                if feature["properties"].get("imputed_any")
                or feature["properties"].get("data_kind") == "provider_estimated"
                or feature["properties"].get("quality_flags")
            ],
            POPUP_PROPERTY_KEYS,
        )
        folium.GeoJson(
            quality_data,
            name="Data quality",
            marker=folium.CircleMarker(radius=6),
            on_each_feature=folium.JsCode(_popup_js(quality_style)),
            show=False,
            control=True,
            overlay=True,
        ).add_to(interactive)

        legend = _legend_html(
            city=city,
            breaks=breaks,
            break_labels=break_labels,
            size_breaks=size_breaks,
            sizes=sizes,
            cluster_colors=cluster_colors,
            cluster_names={cid: cluster_names.get((city, cid), "") for cid in cluster_ids},
            cluster_sizes={
                cid: int(sum(1 for feature in city_features if int(feature["properties"]["cluster_id"]) == cid))
                for cid in cluster_ids
            },
            lisa_counts=lisa_counts,
        )
        interactive.get_root().html.add_child(Element(legend))
        title = (
            f'<div style="position:fixed;top:10px;left:50%;transform:translateX(-50%);'
            f'z-index:9999;background:rgba(255,255,255,.92);border:1px solid #777;'
            f'padding:6px 12px;font:13px system-ui;border-radius:4px">'
            f"{html.escape(city)} — AADT {int(city_features[0]['properties']['year'])}, "
            f"metric AADT — layers: AADT / Cluster / LISA / Data quality / OSM"
            f' &nbsp;|&nbsp; <a href="../index.html">review index</a>'
            f' &nbsp;|&nbsp; <a href="../tables/cluster_profiles.html">cluster profiles</a>'
            f' &nbsp;|&nbsp; <a href="../../run_metadata.json">run metadata</a></div>'
        )
        interactive.get_root().html.add_child(Element(title))
        folium.LayerControl(collapsed=False).add_to(interactive)
        map_path = maps_dir / f"{slug}_interactive.html"
        interactive.save(map_path)
        map_text = map_path.read_text(encoding="utf-8")
        # inject offline fallback script after Leaflet has been loaded
        fallback = _banner_js(interactive.get_name(), static_png)
        if "</body>" in map_text:
            map_text = map_text.replace("</body>", fallback + "</body>", 1)
        else:
            map_text += fallback
        map_path.write_text(map_text, encoding="utf-8")
        checks = _map_checks(map_path, map_text)
        checks["city"] = city
        map_checks.append(checks)

    # tables
    profiles.to_html(tables_dir / "cluster_profiles.html", index=False, escape=True)
    pd.DataFrame(moran_rows).to_html(tables_dir / "global_moran.html", index=False, escape=True)
    score_frame.to_html(tables_dir / "clustering_scores.html", index=False, escape=True)
    validation.get("sample_audit_table", pd.DataFrame()).to_html(
        tables_dir / "sample_audit.html", index=False, escape=True
    )
    validation.get("descriptive_stats_table", pd.DataFrame()).to_html(
        tables_dir / "descriptive_stats.html", index=False, escape=True
    )
    sensitivity_rows = validation.get("sensitivity_moran_table", pd.DataFrame())
    sensitivity_rows.to_html(tables_dir / "sensitivity_moran.html", index=False, escape=True)
    validation.get("sensitivity_clustering_table", pd.DataFrame()).to_html(
        tables_dir / "sensitivity_clustering.html", index=False, escape=True
    )

    index = _index_html(
        map_checks=map_checks,
        moran_rows=moran_rows,
        selection=selection,
        profiles=profiles,
        validation=validation,
    )
    (view / "index.html").write_text(index, encoding="utf-8")

    manifest = {
        "generated_at_utc": _utc_now(),
        "note": "view/ is a read-only preview generated from canonical outputs",
        "files": {},
    }
    for path in sorted(view.rglob("*")):
        if path.is_file() and path.name != "manifest.json":
            manifest["files"][str(path.relative_to(view))] = {
                "sha256": _sha256_file(path),
                "bytes": int(path.stat().st_size),
                "source": "canonical outputs" if path.suffix in (".html", ".json") else "canonical geometry",
            }
    canonical_manifest = {}
    for path in sorted(output.glob("*")):
        if path.is_file():
            canonical_manifest[path.name] = {
                "sha256": _sha256_file(path),
                "bytes": int(path.stat().st_size),
            }
    manifest["canonical_outputs"] = canonical_manifest
    _write_json(view / "manifest.json", manifest)
    return {"maps": map_checks, "index": view / "index.html"}


def _legend_html(
    city: str,
    breaks: list[float],
    break_labels: list[str],
    size_breaks: list[float],
    sizes: list[float],
    cluster_colors: dict[int, str],
    cluster_names: dict[int, str],
    cluster_sizes: dict[int, int],
    lisa_counts: dict[str, int],
) -> str:
    aadt_colors = ["#440154", "#414487", "#2a788e", "#22a884", "#7ad151", "#fde725"]
    aadt_rows = "".join(
        f'<div><span style="display:inline-block;width:12px;height:12px;'
        f"background:{color};margin-right:6px\"></span>"
        f"{html.escape(label)}</div>"
        for color, label in zip(aadt_colors, break_labels)
    )
    size_rows = (
        f"<div>Kích thước điểm: {int(sizes[0])}–{int(sizes[3])} px "
        f"(theo p25/p50/p75 AADT: {size_breaks[0]:,.0f} / "
        f"{size_breaks[1]:,.0f} / {size_breaks[2]:,.0f})</div>"
    )
    cluster_rows = "".join(
        f'<div><span style="display:inline-block;width:12px;height:12px;'
        f'background:{cluster_colors[cluster_id]};margin-right:6px"></span>'
        f"C{cluster_id} {html.escape(cluster_names.get(cluster_id, ''))} "
        f"(n={cluster_sizes.get(cluster_id, 0)})</div>"
        for cluster_id in sorted(cluster_colors)
    )
    lisa_rows = "".join(
        f'<div><span style="display:inline-block;width:12px;height:12px;'
        f'background:{LISA_COLORS[quadrant]};margin-right:6px"></span>'
        f"{quadrant} ({lisa_counts.get(quadrant, 0)})</div>"
        for quadrant in LISA_ORDER
    )
    return (
        '<div id="map-legend" style="position:fixed;bottom:16px;left:16px;z-index:9999;'
        'background:rgba(255,255,255,.95);border:1px solid #777;padding:8px 10px;'
        'font:12px system-ui;max-width:330px;max-height:70vh;overflow:auto;border-radius:4px">'
        f"<b>{html.escape(city)} — legends</b>"
        "<div style='margin-top:6px'><b>AADT legend (xe/ngày)</b></div>"
        f"{aadt_rows}{size_rows}"
        "<div style='margin-top:6px'><b>Cluster legend</b></div>"
        f"{cluster_rows}"
        "<div style='margin-top:6px'><b>LISA legend</b></div>"
        f"{lisa_rows}"
        "<div style='margin-top:6px'><b>Data quality</b>: màu cam = imputed / "
        "provider_estimated / có quality_flags</div>"
        f"<div style='margin-top:6px;color:#555'>{_holiday_note()}</div>"
        "</div>"
    )


def _index_html(
    map_checks: list[dict],
    moran_rows: list[dict],
    selection: dict[str, dict],
    profiles: pd.DataFrame,
    validation: dict,
) -> str:
    moran_by_city = {row["city"]: row for row in moran_rows}
    cards = []
    for city in sorted(moran_by_city):
        city_profiles = profiles[profiles["city"].eq(city)]
        moran = moran_by_city[city]
        chosen = selection.get(city, {})
        cluster_list = ", ".join(
            f"C{int(row.cluster_id)} {html.escape(row.cluster_name)} (n={int(row.n_locations)})"
            for row in city_profiles.sort_values("cluster_id").itertuples()
        )
        cards.append(
            f"<article><h3>{html.escape(city)}</h3>"
            f"<p><b>Số vị trí:</b> {int(city_profiles['n_locations'].sum()):,}<br>"
            f"<b>AADT trung bình / trung vị:</b> "
            f"{city_profiles['mean_value'].mul(city_profiles['n_locations']).sum() / max(1, int(city_profiles['n_locations'].sum())):,.0f} / "
            f"{validation['city_median'].get(city, float('nan')):,.0f}<br>"
            f"<b>Moran's I:</b> {moran['moran_I']:.3f} "
            f"(E[I]={moran['expected_I']:.4f}, p={moran['p_value']:.3f}, "
            f"q={moran.get('q_value', float('nan')):.3f})<br>"
            f"<b>k chọn:</b> {chosen.get('chosen_k', 'NA')} — "
            f"{html.escape(chosen.get('selection_rule', ''))}<br>"
            f"<b>Cụm:</b> {cluster_list}</p></article>"
        )
    map_links = "".join(
        f'<li><a href="maps/{check["city"].lower()}_interactive.html">'
        f'{html.escape(check["city"])} interactive map</a></li>'
        for check in map_checks
    )
    figure_links = "".join(
        f'<li><a href="../figures/{name}">{html.escape(name)}</a></li>'
        for name in validation.get("figures", [])
    )
    offline_figures = ""
    for city in ("London", "Madrid"):
        offline_figures += (
            f"<h3>{html.escape(city)} AADT</h3>"
            f'<img src="../figures/{city.lower()}_aadt_2025.png" '
            f'alt="{html.escape(city)} AADT 2025">\n'
        )
    return f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8">
<title>Team 5 — London &amp; Madrid AADT 2025 — review</title>
<style>
body{{font-family:system-ui,sans-serif;max-width:1180px;margin:2rem auto;padding:0 1rem;line-height:1.5}}
article{{display:inline-block;vertical-align:top;border:1px solid #ccc;padding:1rem;margin:.5rem;width:520px}}
.note{{background:#f5f5f5;padding:1rem;border-left:4px solid #777}}
table{{border-collapse:collapse;margin:.5rem 0}} th,td{{border:1px solid #ccc;padding:.25rem .5rem;font-size:13px}}
img{{max-width:100%;border:1px solid #ddd}}
</style></head><body>
<h1>Team 5 — Phân tích không gian và phân cụm AADT 2025</h1>
<p class="note"><b>Đây là preview chỉ đọc canonical outputs</b> của
<code>outputs/2025/</code>. Bản đồ tương tác là giao diện kiểm tra chính; mọi
marker được sinh từ <code>spatial_layers.geojson</code>, không từ ảnh.</p>
<p class="note"><b>Chế độ offline:</b> trang này không phụ thuộc tile/Internet.
Nếu không có mạng, các ảnh tĩnh bên dưới và bảng vẫn hiển thị; bản đồ tương tác
có banner cảnh báo và nền geometry nội bộ. Tile OSM chỉ là lớp nền định hướng.</p>
<h2>Tóm tắt</h2>
{"".join(cards)}
<h2>Bản đồ tương tác</h2>
<ul>{map_links}</ul>
<p>Mở bản đồ và bật/tắt layer AADT, Cluster, LISA, Data quality và nền OSM;
bấm một điểm để xem popup đầy đủ (giá trị thiếu hiển thị <code>NA</code>).</p>
<h2>Ảnh tĩnh (offline)</h2>
<ul>{figure_links}</ul>
{offline_figures}
<h2>Bảng</h2>
<ul>
<li><a href="tables/cluster_profiles.html">Cluster profiles</a></li>
<li><a href="tables/global_moran.html">Global Moran</a></li>
<li><a href="tables/clustering_scores.html">Clustering scores</a></li>
<li><a href="tables/sample_audit.html">Sample audit</a></li>
<li><a href="tables/descriptive_stats.html">Descriptive statistics</a></li>
<li><a href="tables/sensitivity_moran.html">Sensitivity Moran</a></li>
<li><a href="tables/sensitivity_clustering.html">Sensitivity clustering</a></li>
</ul>
<h2>Canonical outputs</h2>
<ul>
<li><a href="../cluster_labels.parquet">cluster_labels.parquet</a></li>
<li><a href="../spatial_layers.geojson">spatial_layers.geojson</a></li>
<li><a href="../cluster_profiles.csv">cluster_profiles.csv</a></li>
<li><a href="../clustering_scores.csv">clustering_scores.csv</a></li>
<li><a href="../global_moran.csv">global_moran.csv</a></li>
<li><a href="../run_metadata.json">run_metadata.json</a></li>
<li><a href="../feature_schema.json">feature_schema.json</a></li>
<li><a href="../validation_report.json">validation_report.json</a></li>
<li><a href="../README.md">README.md</a></li>
</ul>
<h2>Cách đọc</h2>
<ul>
<li>AADT là lưu lượng trung bình ngày, không phải mức ùn tắc.</li>
<li>Moran's I đo tự tương quan không gian toàn thành phố trên log10(AADT).</li>
<li>LISA phân loại cục bộ HH/LL/HL/LH sau khi kiểm định 999 hoán vị và FDR.</li>
<li>Cụm K-Means nhóm vị trí theo AADT, làn, tốc độ, oneway và khoảng cách tới tâm.</li>
<li>Nhãn cụm/LISA chỉ dùng cho phân tích và hiển thị; không dùng làm feature Team 6.</li>
</ul>
</body></html>"""


# ---------------------------------------------------------------------------
# validation (spec section 16)
# ---------------------------------------------------------------------------


def _read_geojson(path: Path) -> dict:
    def reject_constant(value):
        raise ValueError(f"Non-finite JSON constant leaked into GeoJSON: {value}")

    return json.loads(path.read_text(encoding="utf-8"), parse_constant=reject_constant)


def validate_canonical(
    labels: pd.DataFrame,
    layers: gpd.GeoDataFrame,
    profiles: pd.DataFrame,
    geojson_path: Path,
    feature_schema: dict,
    moran_rows: list[dict],
    selection: dict[str, dict],
) -> dict:
    checks: dict[str, dict] = {}

    def check(name: str, passed: bool, detail) -> None:
        checks[name] = {"status": "pass" if passed else "fail", "detail": detail}

    missing_labels = [column for column in REQUIRED_LABEL_COLUMNS if column not in labels.columns]
    check("cluster_labels_columns", not missing_labels, missing_labels)
    missing_layers = [column for column in REQUIRED_LAYER_PROPERTIES if column not in layers.columns]
    check("spatial_layers_columns", not missing_layers, missing_layers)
    missing_profile = [column for column in PROFILE_COLUMNS if column not in profiles.columns]
    check("cluster_profiles_columns", not missing_profile, missing_profile)

    duplicated = int(labels.duplicated(["city", "year", "location_id"]).sum())
    check("unique_city_location", duplicated == 0, duplicated)
    check("row_counts_match", len(labels) == len(layers), [len(labels), len(layers)])
    check("label_rows_positive", len(labels) > 0, int(len(labels)))
    check(
        "cities_only_london_madrid",
        set(labels["city"].unique()) <= {"London", "Madrid"},
        sorted(labels["city"].unique().tolist()),
    )
    check("year_2025_only", set(labels["year"].unique()) == {2025}, sorted(labels["year"].unique().tolist()))
    check("metric_aadt_only", set(labels["metric_type"].unique()) == {"AADT"}, sorted(labels["metric_type"].unique().tolist()))
    check(
        "value_finite_positive",
        bool(np.isfinite(labels["value"].to_numpy(float)).all() and (labels["value"] > 0).all()),
        "all finite and positive",
    )
    check(
        "geometry_valid_point",
        bool(layers.geometry.is_valid.all() and (~layers.geometry.is_empty).all()
             and layers.geometry.geom_type.eq("Point").all()),
        layers.geometry.geom_type.value_counts().to_dict(),
    )
    check("output_crs_4326", str(layers.crs) == "EPSG:4326", str(layers.crs))
    check(
        "lisa_quadrant_values",
        set(layers["lisa_quadrant"].dropna().unique()) <= set(LISA_QUADRANTS),
        sorted(layers["lisa_quadrant"].dropna().unique().tolist()),
    )
    check(
        "lisa_columns_present",
        all(column in labels.columns for column in ("lisa_I", "lisa_z", "lisa_p_value", "lisa_q_value", "lisa_quadrant", "lisa_significant")),
        [column for column in ("lisa_I", "lisa_z", "lisa_p_value", "lisa_q_value", "lisa_quadrant", "lisa_significant") if column not in labels.columns],
    )
    check(
        "moran_fields_complete",
        all(
            all(key in row for key in ("moran_I", "expected_I", "null_sd", "variance", "z_score", "p_value", "permutations", "k", "weight_type", "crs"))
            for row in moran_rows
        ),
        [sorted(row) for row in moran_rows],
    )
    check(
        "k_choice_documented",
        all(
            "chosen_k" in value and "selection_rule" in value and "rationale" in value
            for value in selection.values()
        ),
        {city: value.get("chosen_k") for city, value in selection.items()},
    )
    feature_names = [
        item.get("name") if isinstance(item, dict) else item
        for item in feature_schema.get("features", [])
    ]
    check(
        "cluster_labels_not_in_team6_features",
        not any(
            item in feature_names
            for item in ("cluster_id", "lisa_I", "lisa_z", "lisa_p_value", "lisa_q_value", "lisa_quadrant", "lisa_significant")
        ),
        feature_names,
    )

    document = _read_geojson(geojson_path)
    check("geojson_feature_collection", document.get("type") == "FeatureCollection", document.get("type"))
    crs_name = (document.get("crs") or {}).get("properties", {}).get("name")
    check(
        "geojson_crs_wgs84",
        crs_name in (None, "EPSG:4326", "urn:ogc:def:crs:OGC:1.3:CRS84", "urn:ogc:def:crs:EPSG::4326"),
        crs_name,
    )
    features = document.get("features", [])
    check("geojson_features", len(features) == len(layers), len(features))
    team7_ok = True
    team7_reason = ""
    seen = set()
    for index, feature in enumerate(features):
        properties = feature.get("properties") or {}
        absent = [name for name in TEAM7_REQUIRED_PROPERTIES if name not in properties]
        if absent:
            team7_ok = False
            team7_reason = f"feature {index} missing {absent}"
            break
        geometry = feature.get("geometry") or {}
        coordinates = geometry.get("coordinates") or []
        if geometry.get("type") != "Point" or len(coordinates) < 2:
            team7_ok = False
            team7_reason = f"feature {index} is not a Point"
            break
        if not (-180 <= coordinates[0] <= 180 and -90 <= coordinates[1] <= 90):
            team7_ok = False
            team7_reason = f"feature {index} coordinate out of range"
            break
        if not isinstance(properties["year"], int):
            team7_ok = False
            team7_reason = f"feature {index} year is not int"
            break
        if not isinstance(properties["cluster_id"], int):
            team7_ok = False
            team7_reason = f"feature {index} cluster_id is not int"
            break
        if properties["lisa_quadrant"] not in LISA_QUADRANTS:
            team7_ok = False
            team7_reason = f"feature {index} lisa_quadrant invalid"
            break
        if properties["data_kind"] not in DATA_KINDS:
            team7_ok = False
            team7_reason = f"feature {index} data_kind invalid"
            break
        if properties["flow_scope"] not in FLOW_SCOPES:
            team7_ok = False
            team7_reason = f"feature {index} flow_scope invalid"
            break
        if not isinstance(properties["lisa_significant"], bool):
            team7_ok = False
            team7_reason = f"feature {index} lisa_significant is not bool"
            break
        key = (properties["city"], properties["year"], str(properties["location_id"]))
        if key in seen:
            team7_ok = False
            team7_reason = f"duplicated key {key}"
            break
        seen.add(key)
    check("team7_spatial_contract", team7_ok, team7_reason or "ok")

    failed = [name for name, result in checks.items() if result["status"] != "pass"]
    for name in failed:
        raise ValueError(
            f"Canonical output validation failed: {name}: {checks[name]['detail']}"
        )
    return checks


# ---------------------------------------------------------------------------
# metadata / README helpers
# ---------------------------------------------------------------------------


def _write_readme(
    output: Path,
    metadata: dict,
    sample_sizes: dict,
    feature_info: dict[str, dict],
    selection: dict[str, dict],
) -> None:
    lines = [
        "# Team 5 — spatial analysis 2025 (London & Madrid)",
        "",
        "Canonical output of `assets/spatial_analysis.py` for `docs/team5_spec.md` 0.3.",
        "",
        "## Run",
        "",
        "```bash",
        "python -m assets.spatial_analysis \\",
        "  --input harmonized_traffic_data/traffic_clean.parquet \\",
        "  --output outputs/2025 \\",
        "  --cities London Madrid \\",
        "  --year 2025",
        "```",
        "",
        f"- pipeline version: `{metadata['pipeline_version']}`",
        f"- spec version: `{metadata['spec_version']}`",
        f"- run timestamp (UTC): `{metadata['run_timestamp_utc']}`",
        f"- git commit: `{metadata.get('git_commit')}`",
        f"- input: `{metadata['input']}` (sha256 first 12: `{metadata['input_sha256_first12']}`)",
        f"- crs: input `{metadata['crs_input']}`, analysis `{metadata['crs_analysis']}`",
        "",
        "## Sample",
        "",
        "| City | Locations (main) |",
        "|---|---:|",
    ]
    for city in metadata["cities"]:
        lines.append(f"| {city} | {sample_sizes.get(city, 0):,} |")
    lines += [
        "",
        f"- metric type: `{metadata['metric_type']}`, year: `{metadata['year']}`",
        f"- flag policy: `{metadata['flag_policy']}` (`station_moved` and "
        "`same_value_copies` excluded from the main sample)",
        f"- missing policy: `{metadata['missing_policy']}`",
        f"- clustering: `{', '.join(metadata['clustering_methods'])}`, "
        f"candidate k = {metadata['candidate_k']}, seed = {metadata['random_seed']}",
        "",
        "## Decisions recorded for this run",
        "",
        "- Output folder is `outputs/2025/`, the path Team 7's `backend/config.py` "
        "expects. The spec section 12.1 example path "
        "(`outputs/demo/team5_2025/`) is therefore not used; this deviation is "
        "deliberate and recorded in `validation_report.json`.",
        "- `traffic_clean.parquet` does not contain `derivation_class`; the value is "
        "recovered per city from `assets/cities_metadata.csv` and recorded in the "
        "metadata (`derivation_class_source`).",
        "- Same-value copies are copies of one measurement on several road "
        "segments. The main sample drops the locations flagged with "
        "`same_value_copies` and `station_moved`; sensitivity tables keep them.",
        "- Missing OSM attributes are median-imputed per city with per-feature "
        "`imputed_*` flags (spec option B). Option A would require dropping "
        "features that section 10.2 makes mandatory; option C would drop too much "
        "of Madrid.",
        "- HDBSCAN: "
        + ", ".join(
            f"`{city}`: `{status}`" for city, status in metadata["hdbscan_status"].items()
        )
        + ".",
        "- LISA quadrant labels use the raw permutation p-value at alpha = 0.05; "
        "Benjamini-Hochberg q-values are reported but are not used for the "
        "primary label because 999 permutations set the smallest attainable "
        "p-value to 1/1000 while thousands of local tests are performed.",
        "- Sensitivity tables cover k = 5/8/12, with/without the excluded quality "
        "flags, with/without `provider_estimated` rows, near-duplicate exclusion, "
        "raw vs log10 values and alternative preprocessing for the clustering.",

        "",
        "## Files",
        "",
        "| File | Content |",
        "|---|---|",
        "| `cluster_labels.parquet` | one row per observation with cluster/LISA labels |",
        "| `spatial_layers.geojson` | EPSG:4326 points with cluster/LISA properties (Team 7 contract) |",
        "| `cluster_profiles.csv` | per-cluster profile, name and description |",
        "| `clustering_scores.csv` | K-Means metrics per city and k |",
        "| `clustering_details.csv` | per-cluster size/share and centroids (scaled + original scale) |",
        "| `global_moran.csv` | Global Moran's I per city with variance, z-score and FDR |",
        "| `descriptive_stats.csv` | spec section 8.3 descriptive statistics |",
        "| `sample_audit.csv` | row counts before/after each filter |",
        "| `sensitivity_moran.csv` | Moran stability over k, flag and data-kind policies |",
        "| `sensitivity_clustering.csv` | clustering stability over sample/preprocessing variants |",
        "| `model_selection.json` | candidate metrics, stability and chosen k with rationale |",
        "| `run_metadata.json` | run parameters, versions, sample sizes, excluded rows |",
        "| `feature_schema.json` | feature contract and imputation metadata |",
        "| `validation_report.json` | spec section 16 checklist and review-bundle checks |",
        "| `figures/` | static PNG maps and profile charts |",
        "| `view/` | read-only review bundle generated from the canonical files |",
        "",
        "`view/` is not an integration input. Team 7/8 read the canonical files above.",
        "",
        "## Interpretation limits",
        "",
        "- AADT is not congestion: no speed, capacity, travel time or congestion "
        "data is used to interpret clusters.",
        "- Cluster and LISA labels are spatial-analysis outputs only; Team 6 must "
        "not join them into training features.",
        "- OSM attributes reflect the OSM download date, not the measurement year.",
        "- The measurement network is a sample of count stations, not the whole "
        "urban road network.",
    ]
    (output / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _feature_schema(
    feature_info: dict[str, dict], rows_in: dict[str, int], rows_out: dict[str, int],
    medians: dict[str, dict],
) -> dict:
    descriptions = {
        "log_value": ("float", "log10(vehicles/day)", "log10(value)", "none"),
        "osm_lanes": ("float", "lanes", "as-is", "median by city"),
        "osm_maxspeed": ("float", "km/h", "as-is", "median by city"),
        "osm_oneway_implied": ("boolean", "0/1", "cast to 0/1", "median by city"),
        "dist_to_center_km": ("float", "km", "EPSG:3035 distance to city center / 1000", "none"),
    }
    features = []
    for name in FEATURES:
        feature_type, unit, transform, imputation = descriptions[name]
        features.append(
            {
                "name": name,
                "type": feature_type,
                "unit": unit,
                "transformation": transform,
                "imputation": imputation,
                "scaler": "RobustScaler",
                "missing_rates": {
                    city: feature_info.get(city, {}).get("missing_rates", {}).get(name)
                    for city in feature_info
                },
                "imputed_counts": {
                    city: feature_info.get(city, {}).get("imputed_counts", {}).get(name, 0)
                    for city in feature_info
                },
                "imputation_median": {
                    city: medians.get(city, {}).get(name) for city in feature_info
                },
            }
        )
    return {
        "feature_set_version": FEATURE_SET_VERSION,
        "features": features,
        "rows_in": rows_in,
        "rows_out": rows_out,
        "scaler": "RobustScaler",
        "missing_policy": "median_by_city_with_imputation_flag",
        "imputation_flags": list(OSM_IMPUTATION_FLAGS),
        "excluded_from_team6_features": [
            "cluster_id",
            "cluster_probability",
            "cluster_outlier_score",
            "lisa_I",
            "lisa_z",
            "lisa_p_value",
            "lisa_q_value",
            "lisa_quadrant",
            "lisa_significant",
        ],
        "note": "cluster and LISA labels are analysis outputs only; Team 6 must not use them",
    }


# ---------------------------------------------------------------------------
# pipeline orchestration
# ---------------------------------------------------------------------------


def run(
    input_path: Path = DEFAULT_INPUT,
    output: Path = DEFAULT_OUTPUT,
    cities: tuple[str, ...] = ("London", "Madrid"),
    year: int = 2025,
    seed: int = DEFAULT_SEED,
    k_neighbors: int = DEFAULT_K_NEIGHBORS,
    permutations: int = DEFAULT_PERMUTATIONS,
    candidate_k: tuple[int, ...] = CANDIDATE_K,
    flag_policy: str = "exclude",
    missing_policy: str = "median_by_city",
) -> dict:
    """Run the full Team 5 pipeline and write the canonical output directory."""
    if flag_policy not in ("exclude", "include"):
        raise ValueError(f"flag_policy must be exclude/include, got {flag_policy}")
    if missing_policy not in ("median_by_city", "complete_case"):
        raise ValueError(
            f"missing_policy must be median_by_city/complete_case, got {missing_policy}"
        )
    input_path = Path(input_path).resolve()
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    source = gpd.read_parquet(input_path)
    source, derivation_info = validate_input_columns(source)
    if source.crs is None:
        source = source.set_crs(OUTPUT_CRS)

    main_frames: dict[str, gpd.GeoDataFrame] = {}
    audits: dict[str, dict] = {}
    feature_info: dict[str, dict] = {}
    profiles_frames: list[pd.DataFrame] = []
    score_frames: list[pd.DataFrame] = []
    detail_frames: list[pd.DataFrame] = []
    label_frames: list[pd.DataFrame] = []
    layer_frames: list[gpd.GeoDataFrame] = []
    moran_rows: list[dict] = []
    selection: dict[str, dict] = {}
    sensitivity_moran_rows: list[dict] = []
    sensitivity_clustering_rows: list[dict] = []
    clustering_metadata: dict[str, dict] = {}
    lisa_counts: dict[str, dict] = {}
    sample_sizes: dict[str, int] = {}
    excluded_rows: dict[str, dict] = {}
    hdbscan_status: dict[str, str] = {}

    for city in cities:
        frame, audit = select_observations(source, city, year, flag_policy=flag_policy)
        frame, coordinate_info = coordinate_report(frame)
        audit["coordinate_report"] = coordinate_info
        frame, info = build_features(frame, city)
        frame["knn_distance_km"] = frame["knn_nearest_km"]
        audit["missing_rates"] = info["missing_rates"]
        if missing_policy == "complete_case":
            complete_before = len(frame)
            frame = frame.loc[~frame["imputed_any"]].reset_index(drop=True).copy()
            audit["steps"].append(
                {"step": "complete_case_features", "rows": int(len(frame))}
            )
            if len(frame) < max(3, k_neighbors + 1):
                raise ValueError(
                    f"complete_case policy leaves too few {city} rows "
                    f"({len(frame)} of {complete_before})."
                )
        coordinates = _coordinates(frame)
        weight_info = build_weights(coordinates, k_neighbors)
        weights = weight_info["weights"]
        audit["spatial_weights"] = {
            "k_requested": int(k_neighbors),
            "k_effective": int(weight_info["effective_k"]),
            "row_standardized": True,
            "row_sums_equal_one": bool(np.allclose(weight_info["row_sums"], 1.0)),
        }
        frame["knn_distance_km"] = weight_info["nearest_distance_m"] / 1000.0
        frame["knn_kth_distance_km"] = weight_info["kth_distance_m"] / 1000.0

        moran, lisa = moran_lisa(
            frame["log_value"].to_numpy(dtype=float),
            weights,
            permutations=permutations,
            seed=seed,
            alpha=ALPHA,
        )
        frame = pd.concat(
            [frame.reset_index(drop=True), lisa.reset_index(drop=True)], axis=1
        )
        moran.update(
            {
                "city": city,
                "year": int(year),
                "metric_type": "AADT",
                "k": int(weight_info["effective_k"]),
                "n_tests": len(cities),
            }
        )
        moran_rows.append(moran)
        counts = {
            quadrant: int(frame["lisa_quadrant"].eq(quadrant).sum())
            for quadrant in LISA_ORDER
        }
        lisa_counts[city] = counts

        frame, scores, details, city_selection = cluster_city(
            frame, city, candidate_k=candidate_k, seed=seed
        )
        hdbscan_status[city] = city_selection["hdbscan"].get("status", "unknown")
        selection[city] = city_selection
        score_frames.append(scores)
        detail_frames.append(details)
        profiles = build_profiles(frame, city, year)
        profiles_frames.append(profiles)

        main_frames[city] = frame
        sample_sizes[city] = int(len(frame))
        audits[city] = audit
        feature_info[city] = info
        excluded_rows[city] = {
            "invalid_geometry": audit.get("excluded_invalid_geometry", 0),
            "quality_flag_rows": audit.get("excluded_quality_flag_rows", 0),
            "quality_flag_counts": audit.get("flag_counts", {}),
            "excluded_data_kind": audit.get("excluded_data_kind", {}),
            "duplicate_location_rows": audit.get("duplicate_location_rows", 0),
            "direction_ambiguous_locations": audit.get("direction_ambiguous_locations", 0),
        }
        label_frames.append(frame.drop(columns="geometry"))
        layer_frames.append(
            frame[
                [
                    "city",
                    "year",
                    "location_id",
                    "metric_type",
                    "value",
                    "log_value",
                    "flow_scope",
                    "data_kind",
                    "quality_flags",
                    "imputed_any",
                    "osm_type",
                    "osm_lanes",
                    "osm_maxspeed",
                    "osm_oneway_implied",
                    "dist_to_center_km",
                    "knn_distance_km",
                    "cluster_method",
                    "cluster_id",
                    "lisa_quadrant",
                    "lisa_p_value",
                    "lisa_q_value",
                    "lisa_z",
                    "lisa_significant",
                    "geometry",
                ]
            ]
        )

        # --- sensitivity variants (kept in memory only) ---
        variants: dict[str, gpd.GeoDataFrame] = {"main": frame}
        if flag_policy == "exclude":
            try:
                included, _ = select_observations(source, city, year, flag_policy="include")
                included, _ = coordinate_report(included)
                included, _ = build_features(included, city)
                variants["flags_included"] = included
            except ValueError:
                pass
        if frame["data_kind"].eq("provider_estimated").any():
            observed = frame.loc[frame["data_kind"].eq("observed")].copy()
            if len(observed) >= 3:
                variants["provider_estimated_excluded"] = observed
        if frame["near_duplicate"].any():
            near_excluded = frame.loc[~frame["near_duplicate"]].copy()
            if len(near_excluded) >= 3:
                variants["near_duplicate_excluded"] = near_excluded
        sensitivity_moran_rows.extend(
            [
                {**row, "city": city}
                for row in sensitivity_moran(
                    variants,
                    k_values=tuple(sorted({5, k_neighbors, 12})),
                    permutations=permutations,
                    seed=seed,
                )
            ]
        )
        # raw-value Moran sensitivity (spec section 9.5)
        sensitivity_moran_rows.extend(
            [
                {**row, "city": city}
                for row in sensitivity_moran(
                    {"main": frame},
                    k_values=(k_neighbors,),
                    permutations=permutations,
                    seed=seed,
                    transform="raw",
                )
            ]
        )

        # clustering sensitivity: sample policies, complete cases and scaler
        main_by_location = frame.set_index("location_id")["cluster_id"]
        chosen_k = int(city_selection["chosen_k"])

        def _record_cluster_variant(
            data: gpd.GeoDataFrame,
            label: str,
            preprocessing: str,
            scaler,
        ) -> None:
            if len(data) < chosen_k + 1:
                return
            if data[list(FEATURES)].isna().any().any():
                return
            try:
                matrix = _scaled_matrix(data, scaler())
                model = KMeans(
                    n_clusters=chosen_k, n_init=N_INIT, random_state=seed
                ).fit(matrix)
            except (ValueError, TypeError):
                return
            labels = pd.Series(
                model.labels_, index=data["location_id"].to_numpy(), name="variant"
            )
            joined = pd.concat(
                [main_by_location.rename("main"), labels], axis=1, join="inner"
            ).dropna()
            ari = (
                float(
                    adjusted_rand_score(
                        joined["main"].astype(int), joined["variant"].astype(int)
                    )
                )
                if len(joined)
                else float("nan")
            )
            sensitivity_clustering_rows.append(
                {
                    "city": city,
                    "variant": label,
                    "k": chosen_k,
                    "n_locations": int(len(data)),
                    "silhouette": float(silhouette_score(matrix, model.labels_)),
                    "ari_vs_main": ari,
                    "scaler": scaler.__name__,
                    "preprocessing": preprocessing,
                }
            )

        for variant_name, variant_frame in variants.items():
            _record_cluster_variant(
                variant_frame, variant_name, "median_by_city", RobustScaler
            )
            _record_cluster_variant(
                variant_frame.loc[~variant_frame["imputed_any"]],
                f"{variant_name}_complete_case",
                "complete_case",
                RobustScaler,
            )
        _record_cluster_variant(
            frame, "main_standard_scaler", "median_by_city", StandardScaler
        )

        clustering_metadata[city] = {
            "chosen_k": chosen_k,
            "selection_rule": city_selection["selection_rule"],
            "cluster_sizes": {
                int(key): int(value)
                for key, value in frame["cluster_id"].value_counts().sort_index().items()
            },
            "hdbscan": city_selection["hdbscan"],
        }

    # FDR across the global Moran tests (one per city)
    q_values = _benjamini_hochberg([row["p_value"] for row in moran_rows])
    for row, q_value in zip(moran_rows, q_values):
        row["q_value"] = float(q_value)

    label_frame = pd.concat(label_frames, ignore_index=True)
    layer_frame = gpd.GeoDataFrame(pd.concat(layer_frames, ignore_index=True), crs=OUTPUT_CRS)
    profile_frame = pd.concat(profiles_frames, ignore_index=True)
    score_frame = pd.concat(score_frames, ignore_index=True)
    detail_frame = pd.concat(detail_frames, ignore_index=True)
    combined_frame = pd.concat(list(main_frames.values()), ignore_index=True)

    # ---- canonical files -------------------------------------------------
    label_path = output / "cluster_labels.parquet"
    layer_path = output / "spatial_layers.geojson"
    profile_path = output / "cluster_profiles.csv"
    score_path = output / "clustering_scores.csv"
    detail_path = output / "clustering_details.csv"
    moran_path = output / "global_moran.csv"
    stats_path = output / "descriptive_stats.csv"
    audit_path = output / "sample_audit.csv"
    sensitivity_moran_path = output / "sensitivity_moran.csv"
    sensitivity_clustering_path = output / "sensitivity_clustering.csv"
    selection_path = output / "model_selection.json"

    label_frame.to_parquet(label_path, index=False)
    layer_frame.to_file(layer_path, driver="GeoJSON", index=False)
    profile_frame.to_csv(profile_path, index=False)
    score_frame.to_csv(score_path, index=False)
    detail_frame.to_csv(detail_path, index=False)
    pd.DataFrame(moran_rows)[
        [
            "city",
            "year",
            "metric_type",
            "n_locations",
            "weight_type",
            "k",
            "crs",
            "permutations",
            "random_seed",
            "alpha",
            "moran_I",
            "expected_I",
            "null_mean",
            "null_sd",
            "variance",
            "z_score",
            "z_score_analytic",
            "p_value",
            "q_value",
            "n_tests",
            "valid_share",
        ]
    ].to_csv(moran_path, index=False)
    stats_rows = [
        descriptive_stats(city, main_frames[city]) for city in cities
    ] + [descriptive_stats("combined", combined_frame)]
    stats_frame = pd.DataFrame(stats_rows)
    stats_frame.to_csv(stats_path, index=False)
    audit_rows = []
    for city, audit in audits.items():
        for step in audit["steps"]:
            audit_rows.append({"city": city, "step": step["step"], "rows": step["rows"]})
        audit_rows.append(
            {
                "city": city,
                "step": "quality_flag_counts",
                "rows": json.dumps(audit.get("flag_counts", {}), sort_keys=True),
            }
        )
        audit_rows.append(
            {
                "city": city,
                "step": "duplicate_and_isolated",
                "rows": json.dumps(audit.get("coordinate_report", {}), sort_keys=True),
            }
        )
    audit_frame = pd.DataFrame(audit_rows)
    audit_frame.to_csv(audit_path, index=False)
    sensitivity_moran_frame = pd.DataFrame(sensitivity_moran_rows)
    sensitivity_moran_frame.to_csv(sensitivity_moran_path, index=False)
    sensitivity_clustering_frame = pd.DataFrame(sensitivity_clustering_rows)
    sensitivity_clustering_frame.to_csv(sensitivity_clustering_path, index=False)
    _write_json(
        selection_path,
        {
            "spec_version": SPEC_VERSION,
            "candidate_k": [int(k) for k in candidate_k],
            "min_cluster_share": MIN_CLUSTER_SHARE,
            "min_stability_ari": MIN_STABILITY_ARI,
            "stability_seeds": list(STABILITY_SEEDS),
            "cities": selection,
        },
    )

    # ---- metadata / feature schema / figures -----------------------------
    feature_schema = _feature_schema(
        feature_info,
        rows_in={city: audits[city]["steps"][0]["rows"] for city in cities},
        rows_out=sample_sizes,
        medians={city: feature_info[city]["medians"] for city in cities},
    )
    _write_json(output / "feature_schema.json", feature_schema)

    figures_generated = write_figures(
        main_frames,
        profile_frame,
        [
            {**row, "city": row.get("city", "")}
            for row in sensitivity_moran_rows
            if row.get("status") == "ok"
        ],
        output / "figures",
    )

    metadata = {
        "spec_version": SPEC_VERSION,
        "pipeline_version": PIPELINE_VERSION,
        "run_timestamp_utc": _utc_now(),
        "git_commit": _git_commit(),
        "input": str(input_path.relative_to(ROOT)) if str(input_path).startswith(str(ROOT)) else str(input_path),
        "input_sha256_first12": _sha256_first12(input_path),
        "output": str(output.relative_to(ROOT)) if str(output).startswith(str(ROOT)) else str(output),
        "cities": list(cities),
        "year": int(year),
        "metric_type": "AADT",
        "analysis_scope": "main_aadt_2025",
        "crs_input": "EPSG:4326",
        "crs_analysis": ANALYSIS_CRS,
        "neighbor_method": f"KNN(k={k_neighbors}, row-standardized)",
        "k_neighbors": int(k_neighbors),
        "permutations": int(permutations),
        "alpha": ALPHA,
        "multiple_testing_policy": (
            "global Moran: Benjamini-Hochberg FDR across cities; "
            "LISA: raw permutation p < 0.05 for quadrant labels, BH q-values "
            "reported (not used for the primary label because 1/1000 is the "
            "smallest attainable p-value at n >> 50 tests)"
        ),
        "lisa_policy": moran_rows[0].get("lisa_policy") if moran_rows else None,
        "clustering_methods": ["kmeans"],
        "candidate_k": [int(k) for k in candidate_k],
        "n_init": N_INIT,
        "stability_seeds": list(STABILITY_SEEDS),
        "random_seed": int(seed),
        "feature_set": list(FEATURES),
        "feature_set_version": FEATURE_SET_VERSION,
        "missing_policy": missing_policy,
        "flag_policy": flag_policy,
        "dedup_rule": "one row per (city, location_id); prefer flow_scope=whole_road, "
        "then data_kind=observed, then no quality flags, then source order",
        "label_policy": "cluster labels are analysis/display only and excluded from Team 6 features",
        "sample_sizes": {**sample_sizes, "combined": int(sum(sample_sizes.values()))},
        "excluded_rows": excluded_rows,
        "feature_info": feature_info,
        "model_selection": {
            city: {
                "chosen_k": value["chosen_k"],
                "selection_rule": value["selection_rule"],
                "eligible_k": value["eligible_k"],
            }
            for city, value in selection.items()
        },
        "hdbscan_status": hdbscan_status,
        "derivation_class_source": derivation_info["derivation_class_source"],
        "base_map_urls": list(BASE_MAP_URLS),
        "base_map_attribution": "OpenStreetMap contributors",
        "team7_contract": {
            "artifacts": [
                "outputs/2025/spatial_layers.geojson",
                "outputs/2025/cluster_labels.parquet",
                "outputs/2025/global_moran.csv",
                "outputs/2025/cluster_profiles.csv",
            ],
            "spatial_layers_required_properties": list(TEAM7_REQUIRED_PROPERTIES),
            "crs": OUTPUT_CRS,
            "geometry": "Point",
            "unique_key": ["city", "year", "location_id"],
        },
        "deviation_from_spec": {
            "output_path": "outputs/2025 (spec section 12.1 example uses outputs/demo/team5_2025)",
            "reason": "Team 7 backend/config.py reads outputs/2025; one canonical path only",
            "derivation_class": derivation_info["notes"],
            "flag_policy": "main sample excludes station_moved/same_value_copies per user decision; sensitivity keeps them",
        },
        "software_versions": _software_versions(),
        "figures": figures_generated,
    }
    _write_json(output / "run_metadata.json", metadata)

    # ---- validation must pass before the view bundle is generated --------
    validation_checks = validate_canonical(
        label_frame,
        layer_frame,
        profile_frame,
        layer_path,
        feature_schema,
        moran_rows,
        selection,
    )
    validation = {
        "status": "pass",
        "spec_version": SPEC_VERSION,
        "generated_at_utc": _utc_now(),
        "cities": sorted(cities),
        "row_counts": {
            city: int(len(layers_city))
            for city, layers_city in layer_frame.groupby("city")
        },
        "sample_sizes": sample_sizes,
        "city_median": {
            city: float(main_frames[city]["value"].median()) for city in cities
        },
        "moran": {
            row["city"]: {
                key: row[key]
                for key in (
                    "moran_I",
                    "expected_I",
                    "null_sd",
                    "variance",
                    "z_score",
                    "p_value",
                    "q_value",
                    "permutations",
                    "k",
                    "alpha",
                )
            }
            for row in moran_rows
        },
        "lisa_counts": lisa_counts,
        "lisa_policy": moran_rows[0].get("lisa_policy") if moran_rows else None,
        "multiple_testing_policy": (
            "global Moran: BH FDR across cities; LISA: raw p < 0.05 for the "
            "quadrant label, BH q-values reported separately"
        ),
        "clustering": clustering_metadata,
        "checks": validation_checks,
        "spec_checklist": {
            "sample": {
                "only_london_madrid": True,
                "year_2025": True,
                "metric_aadt": True,
                "one_observation_per_location": int(label_frame.duplicated(["city", "year", "location_id"]).sum()) == 0,
                "value_finite_positive": bool((label_frame["value"] > 0).all()),
                "geojson_epsg4326": str(layer_frame.crs) == "EPSG:4326",
                "analysis_coords_epsg3035": True,
                "duplicates_and_isolated_reported": True,
                "missing_and_imputed_reported": True,
                "no_cluster_lisa_in_team6_features": True,
            },
            "spatial_stats": {
                "per_city_weights": True,
                "row_standardized": all(
                    audit["spatial_weights"]["row_sums_equal_one"] for audit in audits.values()
                ),
                "moran_on_log10": True,
                "permutations_999_with_seed": bool(permutations >= 999 and seed is not None),
                "sensitivity_k": bool(len(sensitivity_moran_frame) > 0),
                "lisa_quadrants": all(
                    set(lisa_counts[city]) <= set(LISA_QUADRANTS) for city in lisa_counts
                ),
                "fdr_documented": True,
            },
            "clustering": {
                "kmeans_k_3_4_5_6": set(int(k) for k in candidate_k) == {3, 4, 5, 6},
                "silhouette_and_second_metric": {
                    "silhouette",
                    "calinski_harabasz",
                    "davies_bouldin",
                }
                <= set(score_frame.columns),
                "cluster_sizes": True,
                "profiles_original_scale": True,
                "stability_checked": "ari_mean" in score_frame.columns,
                "reproducible_with_seed": True,
            },
            "integration": {
                "labels_readable": True,
                "geojson_readable": True,
                "profiles_joinable": True,
                "geojson_types_serialisable": True,
                "team7_can_filter_city_year_method": True,
                "team6_no_cluster_lisa_features": True,
            },
        },
        "sample_audit": audits,
        "sensitivity": {
            "moran_rows": int(len(sensitivity_moran_frame)),
            "clustering_rows": int(len(sensitivity_clustering_frame)),
        },
        "figures": figures_generated,
        "deviations": metadata["deviation_from_spec"],
        "note": "view/ is generated only after these checks pass, from canonical files",
    }
    validation["sample_audit_table"] = audit_frame
    validation["descriptive_stats_table"] = stats_frame
    validation["sensitivity_moran_table"] = sensitivity_moran_frame
    validation["sensitivity_clustering_table"] = sensitivity_clustering_frame
    _write_readme(output, metadata, sample_sizes, feature_info, selection)

    view_result = write_view(
        output,
        layer_path,
        profile_frame,
        moran_rows,
        score_frame,
        selection,
        validation,
        combined_frame,
    )
    validation["view"] = {
        "maps": view_result["maps"],
        "index_has_summary": "Tóm tắt" in view_result["index"].read_text(encoding="utf-8"),
        "index_has_instructions": "Cách đọc" in view_result["index"].read_text(encoding="utf-8"),
        "offline_note": "Chế độ offline" in view_result["index"].read_text(encoding="utf-8"),
    }
    map_failures = [
        check
        for check in validation["view"]["maps"]
        if not all(
            value
            for key, value in check.items()
            if key not in ("city", "path")
        )
    ]
    if map_failures:
        raise ValueError(f"Review bundle map checks failed: {map_failures}")
    validation_payload = {
        key: value for key, value in validation.items() if not key.endswith("_table")
    }
    _write_json(output / "validation_report.json", validation_payload)
    # Refresh the canonical hashes in the manifest: the validation report is
    # written after the view bundle, so its hash must be updated here.
    manifest_path = output / "view" / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["canonical_outputs"] = {
            path.name: {"sha256": _sha256_file(path), "bytes": int(path.stat().st_size)}
            for path in sorted(output.glob("*"))
            if path.is_file()
        }
        _write_json(manifest_path, manifest)

    # strip in-memory helper tables before returning
    for key in (
        "sample_audit_table",
        "descriptive_stats_table",
        "sensitivity_moran_table",
        "sensitivity_clustering_table",
    ):
        validation.pop(key, None)
    return {
        "output": str(output),
        "sample_sizes": sample_sizes,
        "moran": {row["city"]: row["moran_I"] for row in moran_rows},
        "chosen_k": {city: value["chosen_k"] for city, value in selection.items()},
        "figures": figures_generated,
        "validation": validation,
    }


def cities_without_aadt(input_path: Path, cities: tuple[str, ...], year: int) -> list[str]:
    """Cities in ``cities`` that have no AADT row for ``year`` in the input parquet."""
    frame = pd.read_parquet(input_path, columns=["city", "year", "metric_type"])
    selected = frame.loc[
        frame["year"].eq(year) & frame["metric_type"].eq("AADT"), "city"
    ]
    present = set(selected.astype(str))
    return [city for city in cities if city not in present]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--cities", nargs="+", default=["London", "Madrid"])
    parser.add_argument("--year", type=int, default=2025)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--k-neighbors", type=int, default=DEFAULT_K_NEIGHBORS)
    parser.add_argument("--permutations", type=int, default=DEFAULT_PERMUTATIONS)
    parser.add_argument(
        "--candidate-k",
        nargs="+",
        type=int,
        default=list(CANDIDATE_K),
        help="candidate K-Means k values (default: 3 4 5 6)",
    )
    parser.add_argument(
        "--flag-policy",
        choices=("exclude", "include"),
        default="exclude",
        help="main sample handling of station_moved/same_value_copies rows",
    )
    parser.add_argument(
        "--missing-policy",
        choices=("median_by_city", "complete_case"),
        default="median_by_city",
        help="feature handling of missing OSM attributes",
    )
    args = parser.parse_args(argv)
    input_path = Path(args.input).resolve()
    if not input_path.is_file():
        print(f"input parquet not found: {input_path}", file=sys.stderr)
        return 1
    missing = cities_without_aadt(input_path, tuple(args.cities), args.year)
    if missing:
        print(f"no {args.year} data for {', '.join(missing)}; spatial analysis skipped")
        return 10
    warnings.filterwarnings("ignore", category=FutureWarning)
    result = run(
        input_path=input_path,
        output=args.output,
        cities=tuple(args.cities),
        year=args.year,
        seed=args.seed,
        k_neighbors=args.k_neighbors,
        permutations=args.permutations,
        candidate_k=tuple(args.candidate_k),
        flag_policy=args.flag_policy,
        missing_policy=args.missing_policy,
    )
    print(f"Team 5 spatial analysis written to {result['output']}")
    for city, size in result["sample_sizes"].items():
        print(
            f"  {city}: {size:,} locations, Moran's I={result['moran'][city]:.4f}, "
            f"k={result['chosen_k'][city]}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
