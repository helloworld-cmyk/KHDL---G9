"""Single place for the repository root, artifact paths and API limits.

Every artifact path used by the backend is declared here and nowhere else. If a team moves
its output (for example Team 5 from outputs/2025/ to outputs/spatial/), only this file changes.
"""
from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from assets.config import YEAR_END, YEAR_START

REPO_ROOT = Path(__file__).resolve().parents[1]

# Contract and envelope metadata
CONTRACT_VERSION = "1.8.0"
API_PREFIX = "/api/v1"
API_VERSION = "v1"
DATA_VERSION = "v2"  # version of the harmonized data layers (traffic_paper_v2 / traffic_clean)
UNIT = "vehicles_per_day"

# Query limits
YEAR_MIN = YEAR_START
YEAR_MAX = YEAR_END
DEFAULT_LIMIT = 5000
MAX_LIMIT = 5000  # hard cap, applies to every geometry_mode
# /layers/network-aadt only: a city has 10k-400k edges, the map draws them on a canvas.
NETWORK_MAX_LIMIT = 30000
COVERAGE_MIN_MONTHS = 9  # coverage_ok keeps months_covered is null or >= 9
REQUEST_TIMEOUT_SECONDS = 10.0
PIPELINE_RUNS_DEFAULT_LIMIT = 20
PIPELINE_RUNS_MAX_LIMIT = 200  # plan 3B.6: limit 1-200
# F2 (plan 7.2): K = 25 is the evaluated budget; 2 km between suggested segments (residual
# correlation fades at 1-2 km); n and k are capped to keep the greedy loops short.
PLACEMENT_DEFAULT_K = 25
PLACEMENT_MAX_K = 500
PLACEMENT_MAX_N = 1000
PLACEMENT_MIN_DISTANCE_KM = 2.0

# Pipeline status files (plan 3B.4): at the bucket root under v3.2, at the data root on disk.
PIPELINE_RUN_FILE = "pipeline_run.json"
PIPELINE_HISTORY_FILE = "pipeline_history.jsonl"
CURRENT_POINTER_FILE = "current.json"  # v3.2 pointer to the release being served
# The 12 steps of plan 3B.3, in order. Only mock samples and test fixtures use this list: the API
# serves `steps` as the pipeline wrote them, so a longer list (stage 3 steps) needs no change here.
PIPELINE_STEPS = ("fetch", "lake_push", "parse", "quality_gate", "build", "eda", "temporal", "graph", "spatial",
                  "train", "publish", "reload")

# Vocabulary of layer 2 (harmonized_traffic_data/DATA_DICTIONARY.md)
LOGICAL_KEY = ("city", "location_id", "year", "direction", "metric_type")
FLOW_SCOPES = ("whole_road", "one_direction", "both_on_oneway_way", "unknown")
DATA_KINDS = ("observed", "provider_estimated", "modelled", "proxy")
OSM_MATCH_STATUSES = ("matched", "no_candidate", "not_run")
GEOMETRY_MODES = ("point", "full")
LAYER_TYPES = ("clusters", "lisa", "graph")

# Browser origins allowed by CORS (Team 8 Streamlit dashboard). Override with a comma-separated
# TEAM7_CORS_ORIGINS; a wildcard is rejected by create_app.
DEFAULT_CORS_ORIGINS = ("http://localhost:8501", "http://127.0.0.1:8501")


@dataclass(frozen=True)
class Artifact:
    name: str  # stable identifier used in errors and /health
    team: int
    path: Path  # relative to the repository root
    capability: str  # one of CAPABILITIES
    per_city: bool = False  # path is a folder holding one <city>.parquet per city (F1 network_aadt)


# Team 5 output folder named in the Team 7 spec (section 3.2).
TEAM5_DIR = Path("outputs") / "2025"

REQUIRED_ARTIFACTS = (
    Artifact("traffic_clean", 1, Path("harmonized_traffic_data") / "traffic_clean.parquet", "traffic"),
    Artifact("quality_by_city", 1, Path("harmonized_traffic_data") / "quality_by_city.csv", "traffic"),
    Artifact("cities_metadata", 1, Path("assets") / "cities_metadata.csv", "traffic"),
)

# Optional artifacts consumed by the API. A capability is available only when all of its
# artifacts load. cluster_labels.parquet, global_moran.csv, cluster_profiles.csv and
# outputs/ml/metrics.csv are not served by contract v1, so they are not listed.
BASE_OPTIONAL_ARTIFACTS = (
    Artifact("eda_summary", 2, Path("outputs") / "eda" / "eda_summary.json", "eda"),
    Artifact("temporal_panel", 3, Path("outputs") / "temporal" / "temporal_panel.parquet", "temporal"),
    Artifact("temporal_summary", 3, Path("outputs") / "temporal" / "temporal_summary.json", "temporal"),
    Artifact("temporal_station_trends", 3,
             Path("outputs") / "temporal" / "station_mann_kendall_theil_sen.parquet", "temporal"),
    Artifact("graph_features", 4, Path("outputs") / "graph" / "graph_features.parquet", "graph"),
    Artifact("spatial_layers", 5, TEAM5_DIR / "spatial_layers.geojson", "spatial"),
    Artifact("model_pipeline", 6, Path("outputs") / "ml" / "model_pipeline.joblib", "predict"),
    Artifact("model_schema", 6, Path("outputs") / "ml" / "model_schema.json", "predict"),
)

# Stage 3 artifacts (plan 7.9), named and placed as in plan 7.1, 7.2, 7.3, 7.8, 3B.9. `team` keeps
# the Team 1-6 numbering of the producer: F5 Huy (2), F1 and F2 Mai/Thai (6), city context (1),
# F8 Duy (4).
EXTENSION_ARTIFACTS = (
    Artifact("station_review", 2, Path("outputs") / "quality" / "station_review.parquet", "quality"),
    Artifact("city_review", 2, Path("outputs") / "quality" / "city_review.csv", "quality"),
    Artifact("network_aadt", 6, Path("outputs") / "network_aadt", "network_aadt", per_city=True),
    Artifact("city_year_context", 1, Path("outputs") / "context" / "city_year_context.csv", "context"),
    Artifact("bottleneck_stations", 4, Path("outputs") / "bottleneck" / "vc_stations.parquet", "bottleneck"),
    Artifact("bottleneck_cuts", 4, Path("outputs") / "bottleneck" / "cuts.parquet", "bottleneck"),
    Artifact("bottleneck_nodes", 4, Path("outputs") / "bottleneck" / "nodes.parquet", "bottleneck_nodes"),
    Artifact("placement_allocation", 6, Path("outputs") / "placement" / "allocation.csv", "placement"),
    Artifact("placement_candidates", 6, Path("outputs") / "placement" / "candidates.parquet",
             "placement_candidates"),
)
EXTENSION_CAPABILITIES = ("quality", "network_aadt", "context", "bottleneck", "bottleneck_nodes", "placement",
                          "placement_candidates")

# Capabilities integrated in this API release (plan 7.9, after pipeline-2b; stage 3-4 plan of 28/11:
# F5, F1, city context and F8 served on the release of KH-3.9; F8 M3 nodes from the release of 1/12,
# HG-4.1). Only these are loaded and reported in /health; the endpoints of the others answer 503
# not_integrated. Removing a feature that fails G2 is removing its name here.
INTEGRATED_EXTENSIONS: tuple[str, ...] = ("quality", "network_aadt", "context", "bottleneck", "bottleneck_nodes")

# F1 road types whose 80% interval is flagged khoang_kem_tin_cay on /layers/network-aadt: spatial
# coverage under 75% (PREREG_F1, amendment of 2026-11-28: service 60.50%, trunk_link 68.25%,
# primary_link 70.99%).
NETWORK_AADT_WEAK_INTERVAL_OSM_TYPES = ("service", "trunk_link", "primary_link")

OPTIONAL_ARTIFACTS = BASE_OPTIONAL_ARTIFACTS + tuple(
    a for a in EXTENSION_ARTIFACTS if a.capability in INTEGRATED_EXTENSIONS)
ALL_OPTIONAL_ARTIFACTS = BASE_OPTIONAL_ARTIFACTS + EXTENSION_ARTIFACTS  # tests and integration checks

CAPABILITIES = ("traffic", "eda", "temporal", "spatial", "graph", "predict") + EXTENSION_CAPABILITIES


def _cors_origins_from_env() -> tuple[str, ...]:
    raw = os.environ.get("TEAM7_CORS_ORIGINS")
    if not raw:
        return DEFAULT_CORS_ORIGINS
    return tuple(origin.strip() for origin in raw.split(",") if origin.strip())


S3_ENV = ("S3_ENDPOINT", "S3_ACCESS_KEY", "S3_SECRET_KEY")


@dataclass(frozen=True)
class S3Settings:
    """Plan v3.2 (3B.1): the backend serves the release that object `current.json` of bucket
    `serve` points to. Artifacts are downloaded once into cache_dir/<release_id>/ (releases are
    immutable) and read from there; pipeline status files are read from the bucket root."""

    endpoint: str
    access_key: str = field(repr=False)
    secret_key: str = field(repr=False)
    bucket: str = "serve"
    region: str = "us-east-1"  # MinIO ignores it; botocore needs one
    cache_dir: Path = Path(tempfile.gettempdir()) / "team7-serve-cache"

    @classmethod
    def from_env(cls) -> S3Settings | None:
        """None when S3_ENDPOINT is unset; ValueError when only part of S3_* is set."""
        values = {name: os.environ.get(name, "").strip() for name in S3_ENV}
        if not any(values.values()):
            return None
        missing = [name for name, value in values.items() if not value]
        if missing:
            raise ValueError(f"set all of {', '.join(S3_ENV)} to read bucket serve; missing {', '.join(missing)}")
        cache = os.environ.get("TEAM7_CACHE_DIR", "").strip()
        return cls(endpoint=values["S3_ENDPOINT"], access_key=values["S3_ACCESS_KEY"],
                   secret_key=values["S3_SECRET_KEY"], bucket=os.environ.get("S3_BUCKET_SERVE", "").strip() or "serve",
                   **({"cache_dir": Path(cache)} if cache else {}))


@dataclass(frozen=True)
class Settings:
    """Runtime settings. Tests pass another root to point at fixtures or at a missing folder.

    s3 None: data and pipeline status files are read from `root` on disk (repo root by default).
    s3 set: they come from MinIO (plan v3.2) and `root` is not used.
    """

    root: Path = REPO_ROOT
    required: tuple[Artifact, ...] = REQUIRED_ARTIFACTS
    optional: tuple[Artifact, ...] = OPTIONAL_ARTIFACTS
    cors_origins: tuple[str, ...] = field(default_factory=_cors_origins_from_env)
    s3: S3Settings | None = None
    pipeline_status_ttl: float = 10.0  # seconds a read of the pipeline status files is reused
    release_poll_seconds: float = 0.0  # S3 only: how often current.json is checked for a new release; 0 = never

    @classmethod
    def from_env(cls) -> Settings:
        """Settings of the running server: S3_* (plan v3.2) or TEAM7_DATA_ROOT, else the repo root."""
        s3 = S3Settings.from_env()
        data_root = os.environ.get("TEAM7_DATA_ROOT", "").strip()
        if s3 is not None and data_root:
            raise ValueError("set either S3_* (bucket serve) or TEAM7_DATA_ROOT (folder on disk), not both")
        poll = os.environ.get("TEAM7_RELEASE_POLL_SECONDS", "").strip() or "30"
        try:
            release_poll_seconds = max(float(poll), 0.0)
        except ValueError:
            raise ValueError(f"TEAM7_RELEASE_POLL_SECONDS must be a number of seconds, got {poll!r}") from None
        return cls(root=Path(data_root) if data_root else REPO_ROOT, s3=s3,
                   release_poll_seconds=release_poll_seconds)

    def path(self, artifact: Artifact) -> Path:
        return self.root / artifact.path

    def artifact(self, name: str) -> Artifact:
        for artifact in self.required + self.optional:
            if artifact.name == name:
                return artifact
        raise KeyError(name)

    def capability_artifacts(self, capability: str) -> tuple[Artifact, ...]:
        return tuple(a for a in self.required + self.optional if a.capability == capability)
