"""Single place for the repository root, artifact paths and API limits.

Every artifact path used by the backend is declared here and nowhere else. If a team moves
its output (for example Team 5 from outputs/2025/ to outputs/spatial/), only this file changes.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from assets.config import YEAR_END, YEAR_START

REPO_ROOT = Path(__file__).resolve().parents[1]

# Contract and envelope metadata
CONTRACT_VERSION = "1.3.0"
API_PREFIX = "/api/v1"
API_VERSION = "v1"
DATA_VERSION = "v2"  # version of the harmonized data layers (traffic_paper_v2 / traffic_clean)
UNIT = "vehicles_per_day"

# Query limits
YEAR_MIN = YEAR_START
YEAR_MAX = YEAR_END
DEFAULT_LIMIT = 5000
MAX_LIMIT = 5000  # hard cap, applies to every geometry_mode
COVERAGE_MIN_MONTHS = 9  # coverage_ok keeps months_covered is null or >= 9
REQUEST_TIMEOUT_SECONDS = 10.0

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
    capability: str  # traffic | eda | temporal | spatial | graph | predict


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
OPTIONAL_ARTIFACTS = (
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

CAPABILITIES = ("traffic", "eda", "temporal", "spatial", "graph", "predict")


def _cors_origins_from_env() -> tuple[str, ...]:
    raw = os.environ.get("TEAM7_CORS_ORIGINS")
    if not raw:
        return DEFAULT_CORS_ORIGINS
    return tuple(origin.strip() for origin in raw.split(",") if origin.strip())


@dataclass(frozen=True)
class Settings:
    """Runtime settings. Tests pass another root to point at fixtures or at a missing folder."""

    root: Path = REPO_ROOT
    required: tuple[Artifact, ...] = REQUIRED_ARTIFACTS
    optional: tuple[Artifact, ...] = OPTIONAL_ARTIFACTS
    cors_origins: tuple[str, ...] = field(default_factory=_cors_origins_from_env)

    def path(self, artifact: Artifact) -> Path:
        return self.root / artifact.path

    def artifact(self, name: str) -> Artifact:
        for artifact in self.required + self.optional:
            if artifact.name == name:
                return artifact
        raise KeyError(name)

    def capability_artifacts(self, capability: str) -> tuple[Artifact, ...]:
        return tuple(a for a in self.required + self.optional if a.capability == capability)
