"""Pydantic request/response models of contract v1 (changes are logged in CHANGELOG_CONTRACT.md).

Missing values are always null, never 0. A NullableFloat turns NaN/Inf into None when the model
is built, so no model ever holds NaN (pydantic's model_dump(mode="json") would keep it);
required floats reject NaN/Inf. Models marked PROVISIONAL follow the Team 7 spec until the
owning team delivers its real format.
"""
from __future__ import annotations

import math
from datetime import datetime
from typing import Annotated, Any, Generic, Literal, Optional, TypeVar, Union

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from .config import API_VERSION, DATA_VERSION, UNIT, YEAR_MAX, YEAR_MIN


def _finite_or_none(value: Any) -> Any:
    # Runs before float validation and ge/le constraints, so a NaN rate becomes null
    # instead of failing "greater than or equal to 0".
    return None if isinstance(value, float) and not math.isfinite(value) else value


NullableFloat = Annotated[Optional[float], BeforeValidator(_finite_or_none)]
FiniteFloat = Annotated[float, Field(allow_inf_nan=False)]

DataKind = Literal["observed", "provider_estimated", "modelled", "proxy"]
FlowScope = Literal["whole_road", "one_direction", "both_on_oneway_way", "unknown"]
GeometryMode = Literal["point", "full"]
LayerType = Literal["clusters", "lisa", "graph"]
OsmMatchStatus = Literal["matched", "no_candidate", "not_run"]
Unit = Literal["vehicles_per_day"]

T = TypeVar("T")


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid", ser_json_inf_nan="null")


# ---------------------------------------------------------------- envelope


class Envelope(ApiModel, Generic[T]):
    api_version: str = Field(default=API_VERSION, examples=["v1"])
    data_version: str = Field(default=DATA_VERSION, examples=["v2"],
                              description="Version of the harmonized data layers")
    generated_at: datetime = Field(description="UTC time the response was generated")
    unit: Unit = Field(default=UNIT, description="Unit of every traffic value in the response")
    data: T


class PagedEnvelope(Envelope[T], Generic[T]):
    """Envelope for queries capped by `limit` (extension of the spec, see changelog)."""

    total: int = Field(ge=0, description="Records matching the filters before `limit` was applied")
    returned: int = Field(ge=0, description="Records in `data`")
    truncated: bool = Field(description="True when total > returned")


# ---------------------------------------------------------------- pipeline (plan 3B.4)

PipelineStatus = Literal["success", "failed", "no_new_data"]
StepStatus = Literal["success", "failed", "skipped", "not_run"]


class PipelineFileModel(BaseModel):
    """Objects of pipeline_run.json / pipeline_history.jsonl (plan 3B.4), written by the Data group.

    The 3B.4 fields are type-checked; any other field is kept and served as written.
    """

    model_config = ConfigDict(extra="allow", ser_json_inf_nan="null")


class PipelineStep(PipelineFileModel):
    name: str = Field(examples=["fetch"])
    status: StepStatus
    seconds: NullableFloat = None
    message: str | None = None


class NewData(PipelineFileModel):
    """One city x year added by a run."""

    city: str = Field(examples=["Vienna"])
    year: int = Field(examples=[2025])
    layer1_rows: int | None = Field(default=None, ge=0, examples=[70])


class QualityProblem(PipelineFileModel):
    file: str
    problems: list[str]


class PipelineQuality(PipelineFileModel):
    files_checked: int = Field(ge=0)
    files_rejected: int = Field(ge=0)
    problems: list[QualityProblem] = Field(default_factory=list)


class PipelineDataSummary(PipelineFileModel):
    fingerprint: str = Field(description="data_version of the traffic_clean.parquet the run built")
    rows_clean: int | None = None
    cities: int | None = None
    year_max: int | None = None


class PipelineModelSummary(PipelineFileModel):
    """Copied from train_summary.json (plan 3B.5)."""

    trained: bool | None = None
    promoted: bool | None = None
    model_version: str | None = None
    mae_new: NullableFloat = None
    mae_current: NullableFloat = None


class PipelineRun(PipelineFileModel):
    """One pipeline run (plan 3B.4): the content of pipeline_run.json, or one pipeline_history.jsonl line."""

    run_id: str = Field(examples=["20261116T031500Z"])
    started_at: datetime
    finished_at: datetime | None = None
    status: PipelineStatus
    release: int | None = Field(default=None, description="Mock web publication round")
    release_id: str | None = Field(
        default=None, examples=["20261116T031500Z"],
        description="Release the run published (plan 3B.1); null when the run published none. "
                    "Not the same as `release`")
    failed_step: str | None = None
    error: str | None = None
    steps: list[PipelineStep] = Field(default_factory=list)
    new_data: list[NewData] = Field(default_factory=list)
    quality: PipelineQuality | None = None
    data: PipelineDataSummary | None = None
    model: PipelineModelSummary | None = None


class PipelineRunsResponse(PagedEnvelope[list[PipelineRun]]):
    """/pipeline/runs: runs of pipeline_history.jsonl, newest first."""


# ---------------------------------------------------------------- health


class Capabilities(ApiModel):
    traffic: bool
    eda: bool
    temporal: bool
    spatial: bool
    graph: bool
    predict: bool
    # Stage 3 (plan 7.9); false until the feature is integrated and its artifacts load
    quality: bool = Field(description="F5 /quality/stations, /quality/cities")
    network_aadt: bool = Field(description="F1 /layers/network-aadt")
    context: bool = Field(description="City context /context/cities")
    bottleneck: bool = Field(description="F8 /bottleneck/stations, /bottleneck/cuts")
    bottleneck_nodes: bool = Field(description="F8 M3 /bottleneck/nodes")
    placement: bool = Field(description="F2 part 1 /placement/allocation")
    placement_candidates: bool = Field(description="F2 part 2 /placement/candidates")


class MissingArtifact(ApiModel):
    name: str = Field(examples=["spatial_layers"])
    team: int = Field(examples=[5])
    path: str = Field(description="Path relative to the repository root",
                      examples=["outputs/2025/spatial_layers.geojson"])
    capability: str = Field(examples=["spatial"])
    reason: Literal["not_found", "not_integrated", "unreadable", "invalid_schema", "data_version_mismatch"]
    message: str | None = None


class HealthResponse(ApiModel):
    status: Literal["ok", "degraded"] = Field(
        description="degraded when an optional artifact is missing or invalid (see missing_artifacts)")
    api_version: str = Field(default=API_VERSION)
    data_version: str = Field(default=DATA_VERSION)
    data_fingerprint: str = Field(
        description="First 12 hex characters of the SHA-256 of traffic_clean.parquet",
        examples=["6c4f0875dc6d"])
    generated_at: datetime
    rows_loaded: int = Field(ge=0)
    cities_loaded: int = Field(ge=0)
    model_loaded: bool
    capabilities: Capabilities
    missing_artifacts: list[MissingArtifact]
    # Plan 3B.6: null until the pipeline has written pipeline_run.json
    last_updated: datetime | None = Field(
        default=None, description="finished_at of the latest successful run in pipeline_history.jsonl")
    pipeline_status: PipelineStatus | None = Field(
        default=None, description="status of pipeline_run.json, the latest run (a failed run included)")
    pipeline_run_id: str | None = Field(default=None, description="run_id of pipeline_run.json")
    new_data: list[NewData] | None = Field(
        default=None, description="new_data of the latest successful run in pipeline_history.jsonl")


# ---------------------------------------------------------------- cities


class City(ApiModel):
    city: str = Field(examples=["London"])
    country: str = Field(examples=["United Kingdom"])
    year_min: int
    year_max: int
    years: list[int] = Field(description="Years present in traffic_clean.parquet (may have gaps)")
    n_locations: int = Field(ge=0)
    metric_types: list[str] = Field(examples=[["2W_AADT", "AADT", "TR_AADT"]])
    data_kinds: list[DataKind]
    ml_label_ok_rate: FiniteFloat = Field(ge=0, le=1)
    center: tuple[FiniteFloat, FiniteFloat] | None = Field(
        description="[lon, lat] from assets/cities_metadata.csv; null when not available")
    warning: str | None = Field(description="Caveat derived from data_kinds and metric_types")


class CitiesResponse(Envelope[list[City]]):
    pass


# ---------------------------------------------------------------- traffic


class Geometry(ApiModel):
    """GeoJSON geometry in EPSG:4326 (lon, lat)."""

    type: Literal["Point", "LineString", "MultiLineString", "MultiPoint", "Polygon", "MultiPolygon"]
    coordinates: list[Any]


class TrafficRecord(ApiModel):
    """One row of traffic_clean.parquet in geometry_mode=point."""

    city: str
    year: int
    location_id: str
    direction: str
    metric_type: str = Field(description="Exact metric of the source; AAWT_as_AADT, "
                                         "AADT_weekday_proxy and *_modelled are not true AADT")
    value: NullableFloat
    unit: Unit = UNIT
    data_kind: DataKind
    flow_scope: FlowScope
    osm_type: str | None
    osm_lanes: NullableFloat
    osm_maxspeed: NullableFloat = Field(description="km/h")
    osm_oneway_implied: bool | None
    osm_match_status: OsmMatchStatus
    osm_download_date: str | None = Field(
        description="OSM attributes reflect this date, not the data year (YYYY-MM-DD)")
    months_covered: int | None = Field(
        description="Months with at least one valid day; null means the provider published an "
                    "annual figure (not missing coverage)")
    coverage_known: bool = Field(
        description="false when the provider published the annual figure itself, so months_covered is null")
    quality_flags: str | None = Field(description="Flags separated by ';' (not ',')")
    ml_label_ok: bool
    lon: NullableFloat = Field(description="Representative point (midpoint for lines), EPSG:4326")
    lat: NullableFloat


class TrafficRecordFull(TrafficRecord):
    """geometry_mode=full: the point fields plus the source geometry and remaining columns."""

    country: str
    location_id_kind: Literal["source_id", "geometry_derived"]
    flow_scope_source: str | None
    osmid: str | None
    osm_name: str | None
    osm_oneway: bool | None = Field(description="Upstream-code interpretation; prefer osm_oneway_implied")
    n_valid_days: int | None
    n_expected_days: int | None
    s85: NullableFloat = Field(description="85th percentile speed, km/h")
    savg: NullableFloat = Field(description="Mean speed, km/h")
    tr_pct: NullableFloat = Field(description="Heavy vehicle share, percent (not vehicles per day)")
    tr_savg: NullableFloat = Field(description="Heavy vehicle mean speed, km/h")
    tr_s85: NullableFloat = Field(description="Heavy vehicle 85th percentile speed, km/h")
    geometry: Geometry | None


class TrafficPointResponse(PagedEnvelope[list[TrafficRecord]]):
    """/traffic with geometry_mode=point (default)."""


class TrafficFullResponse(PagedEnvelope[list[TrafficRecordFull]]):
    """/traffic with geometry_mode=full."""


# OpenAPI response of /traffic: one of the two models, chosen by geometry_mode
TrafficResponse = Union[TrafficPointResponse, TrafficFullResponse]


# ---------------------------------------------------------------- stats


class EdaStat(ApiModel):
    """One row of outputs/eda/eda_summary.json `by_city_road_type` (Team 2, real format)."""

    city: str
    metric_type: str
    flow_scope: FlowScope
    osm_type: str | None
    year_window: str = Field(examples=["2017-2025"])
    n_locations: int = Field(ge=0)
    n_observations: int = Field(ge=0)
    mean: NullableFloat
    median: NullableFloat
    iqr: NullableFloat
    p10: NullableFloat
    p90: NullableFloat
    missing_lanes_rate: NullableFloat = Field(ge=0, le=1)
    missing_maxspeed_rate: NullableFloat = Field(ge=0, le=1)


class EdaResponse(Envelope[list[EdaStat]]):
    pass


class TemporalPoint(ApiModel):
    """One year of a Team 3 series: temporal_summary.json city aggregate or temporal_panel station row."""

    year: int
    value: NullableFloat = Field(description="vehicles/day: city median (city series) or station value")
    base_year_index: NullableFloat = Field(
        description="Index with the Team 3 base year (2019) = 100; null when the base year is absent")
    n_locations: int | None = Field(description="Stations behind the point (1 for a station series)")


class TemporalSeries(ApiModel):
    """One series never mixes metric_type or direction (Team 3 temporal panel/summary)."""

    city: str
    location_id: str | None = Field(description="null for a city-level series (summary), else the station")
    metric_type: str
    direction: str | None = Field(description="null for a city-level series, else the panel direction")
    points: list[TemporalPoint]
    trend: Literal["increasing", "decreasing", "stable"] | None = Field(
        description="Team 3 trend class mapped from the Mann-Kendall test; null when the series has no test")
    theil_sen_slope: NullableFloat = Field(description="Theil-Sen slope in vehicles/day/year")
    mann_kendall_p_value: NullableFloat = Field(
        description="Adjusted Mann-Kendall p-value (Holm at city level, Benjamini-Hochberg at station level)")
    quality_flags: str | None = Field(
        description="Station-panel flags separated by ';' (city-level series has none)")


class TemporalResponse(Envelope[list[TemporalSeries]]):
    pass


# ---------------------------------------------------------------- layers


class ClusterProperties(ApiModel):
    """PROVISIONAL: from the code of assets/spatial_analysis.py, not from a delivered file."""

    city: str
    year: int
    location_id: str
    metric_type: str
    value: NullableFloat
    data_kind: DataKind
    flow_scope: FlowScope
    quality_flags: str | None
    cluster_id: int
    cluster_method: str
    imputed_any: bool | None
    lon: NullableFloat
    lat: NullableFloat


class LisaProperties(ApiModel):
    """PROVISIONAL: from the code of assets/spatial_analysis.py, not from a delivered file."""

    city: str
    year: int
    location_id: str
    metric_type: str
    value: NullableFloat
    data_kind: DataKind
    flow_scope: FlowScope
    quality_flags: str | None
    lisa_quadrant: Literal["HH", "LL", "HL", "LH", "Not Significant"]
    lisa_p_value: NullableFloat
    lisa_q_value: NullableFloat
    significance: bool = Field(description="Team 5 lisa_significant (q_value < 0.05)")
    lon: NullableFloat
    lat: NullableFloat


class GraphProperties(ApiModel):
    """Team 4 graph features, matching the delivered graph_features.parquet (Team 4 branch).

    The artifact has no year: one row per (city, location_id) serves every valid year. Unmatched
    locations keep their row with null features. osm_type, flow_scope, direction, n_edges_matched
    and matched_osmids stay in the artifact and are not served by contract v1.
    """

    city: str
    location_id: str
    betweenness_length: NullableFloat
    betweenness_time: NullableFloat
    betweenness_local_2km: NullableFloat
    betweenness_local_5km: NullableFloat
    degree_avg: NullableFloat
    closeness_avg: NullableFloat
    intersection_density_300m: NullableFloat
    graph_match_status: str
    direction_mode: str | None
    lon: NullableFloat
    lat: NullableFloat


class ClusterFeature(ApiModel):
    type: Literal["Feature"] = "Feature"
    geometry: Geometry | None
    properties: ClusterProperties


class LisaFeature(ApiModel):
    type: Literal["Feature"] = "Feature"
    geometry: Geometry | None
    properties: LisaProperties


class GraphFeature(ApiModel):
    type: Literal["Feature"] = "Feature"
    geometry: Geometry | None
    properties: GraphProperties


class ClusterFeatureCollection(ApiModel):
    """GeoJSON FeatureCollection in EPSG:4326."""

    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[ClusterFeature]


class LisaFeatureCollection(ApiModel):
    """GeoJSON FeatureCollection in EPSG:4326."""

    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[LisaFeature]


class GraphFeatureCollection(ApiModel):
    """GeoJSON FeatureCollection in EPSG:4326."""

    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[GraphFeature]


class ClusterLayerResponse(PagedEnvelope[ClusterFeatureCollection]):
    layer_type: Literal["clusters"] = "clusters"


class LisaLayerResponse(PagedEnvelope[LisaFeatureCollection]):
    layer_type: Literal["lisa"] = "lisa"


class GraphLayerResponse(PagedEnvelope[GraphFeatureCollection]):
    layer_type: Literal["graph"] = "graph"


# OpenAPI response of /layers/{layer_type}: one model per layer type
LayerResponse = Union[ClusterLayerResponse, LisaLayerResponse, GraphLayerResponse]


# ---------------------------------------------------------------- predict


class PredictRequest(ApiModel):
    """The ten inputs of the Team 6 model (plan 3B.5; FEATURES of assets/train_traffic_model.py).

    outputs/ml/model_schema.json may make an optional field required (422 when it is missing)
    and declares the training domain: a value outside its `allowed` list or [min, max] is still
    predicted, with out_of_domain=true and a warning. cluster_id and lisa_quadrant are never accepted.
    """

    city: str = Field(min_length=1, examples=["London"])
    year: int = Field(ge=YEAR_MIN, le=YEAR_MAX, examples=[2024])
    direction: str | None = Field(default=None, min_length=1,
                                  description="Direction as in traffic_clean.parquet; null when unknown")
    flow_scope: FlowScope
    osm_type: str = Field(min_length=1, examples=["primary"],
                          description="OSM highway tag; 'Unknown' when the road is not matched")
    osm_lanes: NullableFloat = Field(default=None, ge=0)
    osm_maxspeed: NullableFloat = Field(default=None, ge=0, description="km/h")
    osm_oneway_implied: bool | None = None
    lon: FiniteFloat = Field(ge=-180, le=180, examples=[-0.12])
    lat: FiniteFloat = Field(ge=-90, le=90, examples=[51.5])


class PredictionResult(ApiModel):
    """One prediction of the Team 6 model, in vehicles/day."""

    predicted_aadt: FiniteFloat = Field(ge=0)
    unit: Unit = UNIT
    model_version: str = Field(description="model_version of model_schema.json")
    reference_interval: tuple[FiniteFloat, FiniteFloat] | None = Field(
        description="Interval provided by Team 6; null, the current model has none")
    out_of_domain: bool = Field(description="Input outside the domain declared in model_schema.json")
    warnings: list[str] = Field(description="Prefixed 'out_of_domain:', 'missing:' or 'data_version:'")
    disclaimer: str = Field(description="A prediction is an association, not a causal effect")


class PredictResponse(Envelope[PredictionResult]):
    pass


# ---------------------------------------------------------------- stage 3 (plan 7.9)
# PROVISIONAL: built from the formats of plan 7.1, 7.2, 7.3, 7.8 and 3B.9; no artifact delivered yet.


class FeatureCollection(ApiModel, Generic[T]):
    """GeoJSON FeatureCollection in EPSG:4326."""

    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[T]


MucTinCay = Literal["khong_nen_dung", "dung_duoc_co_ghi_chu", "tin_cay", "chua_du_thong_tin"]


class QualityStationProperties(ApiModel):
    """F5: one row of outputs/quality/station_review.parquet (plan 7.1), data_version left out."""

    city: str
    location_id: str
    year: int
    metric_type: str
    osm_type: str | None
    signals: list[str] = Field(description="Signals found (thieu_do_phu, lech_nam_truoc, ...)")
    signals_checked: list[str] = Field(description="Signals that could be checked for this station-year")
    months_covered: int | None
    coverage_ratio: NullableFloat
    yoy_log_change: NullableFloat = Field(description="log10(AADT t) - log10(AADT t-1) of the station series")
    city_median_log_change: NullableFloat
    yoy_robust_z: NullableFloat = Field(description="(change - city median) / (1.4826 x city MAD)")
    muc_tin_cay: MucTinCay = Field(description="chua_du_thong_tin is not the same as tin_cay")
    can_kiem_tra: bool = Field(description="Station to put on next year's inspection list")
    ly_do: str | None
    lon: NullableFloat
    lat: NullableFloat


class QualityStationFeature(ApiModel):
    type: Literal["Feature"] = "Feature"
    geometry: Geometry | None
    properties: QualityStationProperties


class QualityStationsResponse(PagedEnvelope[FeatureCollection[QualityStationFeature]]):
    """/quality/stations: station-years sorted by year then location_id."""


class CityReview(BaseModel):
    """F5: one row of outputs/quality/city_review.csv. Plan 7.1 names the content (stations, stations
    per muc_tin_cay, can_kiem_tra, signals checked) but not the columns, so every column of the file
    except data_version is served as written."""

    model_config = ConfigDict(extra="allow", ser_json_inf_nan="null")

    city: str
    year: int


class QualityCitiesResponse(Envelope[list[CityReview]]):
    pass


class NetworkAadtProperties(ApiModel):
    """F1: one edge of outputs/network_aadt/<city>.parquet (plan 7.8)."""

    edge_id: str
    osm_type: str | None
    trong_pham_vi: bool = Field(description="false: road type with too few counters, no prediction "
                                            "(shown grey as outside the model scope)")
    khoang_kem_tin_cay: bool = Field(description="true: in-scope edge of a road type whose 80% interval covers "
                                                 "under 75% in the spatial check (service, trunk_link, primary_link; "
                                                 "PREREG_F1 amendment 2026-11-28), shown as a less reliable interval. "
                                                 "Always false outside the model scope")
    do_tin_cay_thap: bool = Field(False, description="true: in-scope edge of a road type where, in this city, more "
                                                    "than 5% of the points fell outside [q10, q90] before they were "
                                                    "clipped into it (PREREG_F1 amendment 2026-12-05). False when the "
                                                    "artifact has no such column")
    predicted_aadt: NullableFloat = Field(description="vehicles/day, clipped into [q10, q90]; null outside the "
                                                      "model scope")
    q10: NullableFloat = Field(description="Lower bound of the 80% interval (CQR)")
    q90: NullableFloat = Field(description="Upper bound of the 80% interval (CQR)")
    model_version: str | None


class NetworkAadtFeature(ApiModel):
    type: Literal["Feature"] = "Feature"
    geometry: Geometry | None = Field(description="Edge geometry when the artifact has a WKB geometry column")
    properties: NetworkAadtProperties


class NetworkAadtResponse(PagedEnvelope[FeatureCollection[NetworkAadtFeature]]):
    layer_type: Literal["network-aadt"] = "network-aadt"


class ContextYear(ApiModel):
    """One row of city_year_context.csv (plan 3B.9). An empty cell is null, never extrapolated."""

    year: int
    fuel_petrol_eur_l: NullableFloat = Field(description="Retail price incl. taxes, yearly mean, nominal (D3)")
    fuel_diesel_eur_l: NullableFloat
    fuel_petrol_real: NullableFloat = Field(description="2015 prices, deflated by HICP (D3)")
    fuel_diesel_real: NullableFloat
    cars_stock: NullableFloat = Field(description="Vehicles in use (D4)")
    cars_per_1000: NullableFloat
    vehicles_scope: str | None = Field(description="Level of the D4 figure: city, nuts3, nuts2, uk_lad, country")
    population: NullableFloat = Field(description="D1b")
    pop_scope: str | None
    gdp_meur: NullableFloat = Field(description="D5, million EUR")
    gdp_per_capita_real: NullableFloat
    gdp_scope: str | None
    no2_mean_ugm3: NullableFloat = Field(description="D6, yearly mean over the city's stations")
    no2_n_stations: NullableFloat
    rain_days_1mm: NullableFloat = Field(description="D7")
    snow_days: NullableFloat
    temp_mean_c: NullableFloat
    stringency_mean: NullableFloat = Field(description="D2 (backup work); null when not done")
    stringency_mean_workday: NullableFloat
    days_ge_70: NullableFloat
    holidays_workday: NullableFloat = Field(description="Holidays on workdays (backup work); null when not done")
    snapshot_date: str | None = Field(description="Download date of the newest snapshot used")


class TrafficIndexPoint(ApiModel):
    year: int
    base_year_index: NullableFloat = Field(description="Team 3 index, base year (2019) = 100")
    median: NullableFloat = Field(description="City median, vehicles/day")
    n_locations: int | None


class TrafficIndexSeries(ApiModel):
    """Traffic index of the city from outputs/temporal/temporal_summary.json of the release (plan 7.6)."""

    metric_type: str
    flow_scope: FlowScope
    points: list[TrafficIndexPoint]


class CityContext(ApiModel):
    city: str
    country: str
    nuts2: str | None
    nuts3: str | None
    uk_lad: str | None
    uk_itl3: str | None
    years: list[ContextYear]
    traffic_index: list[TrafficIndexSeries] | None = Field(
        description="null when the temporal capability is unavailable; [] when the city has no series")


class CityContextResponse(Envelope[list[CityContext]]):
    pass


class BottleneckStationProperties(ApiModel):
    """F8 M1: one row of outputs/bottleneck/vc_stations.parquet (plan 7.3)."""

    city: str
    location_id: str
    year: int
    metric_type: str
    direction: str
    flow_scope: FlowScope
    osm_type: str | None
    edge_id: str | None
    lanes_used: NullableFloat
    lanes_imputed: bool | None
    capacity_vph: NullableFloat = Field(description="vehicles/hour")
    k: NullableFloat = Field(description="Peak hour share of daily traffic used for this row")
    peak_vph: NullableFloat = Field(description="k x AADT, vehicles/hour")
    vc_doan: NullableFloat = Field(description="peak_vph / mid-segment capacity")
    co_den: bool | None = Field(description="At least one end is a signalised node")
    vc_co_den: NullableFloat = Field(description="peak_vph / (g x capacity) for signalised segments")
    vc_rank_city: int | None = Field(description="1 = highest V/C of the city and year")
    lon: NullableFloat
    lat: NullableFloat


class BottleneckStationFeature(ApiModel):
    type: Literal["Feature"] = "Feature"
    geometry: Geometry | None
    properties: BottleneckStationProperties


class BottleneckStationsResponse(PagedEnvelope[FeatureCollection[BottleneckStationFeature]]):
    k: NullableFloat = Field(description="K chosen by the user for every station; null = K of the artifact")


class BottleneckCutProperties(ApiModel):
    """F8 M2/M2b: one element (edge or node) of a minimum cut, outputs/bottleneck/cuts.parquet."""

    city: str
    cut_id: str
    zone_pair: str
    bien_the: Literal["chi_doan", "co_nut"] = Field(description="chi_doan: segments only; co_nut: with node limits")
    edge_id: str | None
    node_id: str | None
    osm_type: str | None
    bridge: bool | None
    tunnel: bool | None
    capacity_vph: NullableFloat
    has_counter: bool | None
    observed_peak_vph: NullableFloat


class BottleneckCutFeature(ApiModel):
    type: Literal["Feature"] = "Feature"
    geometry: Geometry | None
    properties: BottleneckCutProperties


class BottleneckCutsResponse(PagedEnvelope[FeatureCollection[BottleneckCutFeature]]):
    pass


class BottleneckNodeProperties(ApiModel):
    """F8 M3: one signalised node of outputs/bottleneck/nodes.parquet."""

    city: str
    node_id: str
    node_type: str | None
    n_pha: int | None
    y_critical: NullableFloat = Field(description="Sum of the largest flow ratio of each phase")
    y_critical_q10: NullableFloat = Field(description="Y from the lower bound q10 of F1")
    max_vc_doan_vao: NullableFloat
    nguon_luu_luong: Literal["do_that", "f1"]
    nut_co_chai_an: Literal["chac", "co_the"] | None = Field(
        description="Hidden bottleneck: chac (overloaded with q10), co_the (central forecast only), null")
    lon: NullableFloat
    lat: NullableFloat


class BottleneckNodeFeature(ApiModel):
    type: Literal["Feature"] = "Feature"
    geometry: Geometry | None
    properties: BottleneckNodeProperties


class BottleneckNodesResponse(PagedEnvelope[FeatureCollection[BottleneckNodeFeature]]):
    pass


class AllocationRow(ApiModel):
    """F2 part 1: one road tier of outputs/placement/allocation.csv (plan 7.2)."""

    tang: str
    km: NullableFloat
    ty_le_km: FiniteFloat = Field(description="W_h, share of road length")
    n_may_hien_co: int = Field(description="n_h, trusted counters with data in the latest year")
    sd_aadt: FiniteFloat = Field(description="S_h, vehicles/day")
    nguon_sd: Literal["thanh_pho", "gop"] | None
    n_nen_them: int = Field(description="Counters to add for the budget n")
    phuong_sai_giam: NullableFloat = Field(
        description="Variance reduction of the tier, W^2 S^2 (1/n_h - 1/(n_h + added)); null when n_h = 0")


class PlacementAllocation(ApiModel):
    city: str
    n: int = Field(description="Budget: number of counters to add; the n_nen_them sum to it")
    rows: list[AllocationRow]


class PlacementAllocationResponse(Envelope[PlacementAllocation]):
    pass


class PlacementCandidateProperties(ApiModel):
    """F2 part 2: one suggested segment of outputs/placement/candidates.parquet, re-ranked."""

    city: str
    edge_id: str
    tang: str
    osm_type: str | None
    length_m: NullableFloat
    khoang_trong_dac_trung: NullableFloat
    khoang_trong_dia_ly: NullableFloat
    bat_dinh: NullableFloat = Field(description="Width of the 80% interval; null when not computed")
    diem: NullableFloat = Field(description="Weighted mean of the available component scores")
    hang: int = Field(description="Rank after re-ranking, 1 = best")
    ly_do: str | None
    lon: NullableFloat
    lat: NullableFloat


class PlacementCandidateFeature(ApiModel):
    type: Literal["Feature"] = "Feature"
    geometry: Geometry | None
    properties: PlacementCandidateProperties


class PlacementWeights(ApiModel):
    dac_trung: FiniteFloat
    dia_ly: FiniteFloat
    bat_dinh: FiniteFloat


class PlacementCandidatesResponse(PagedEnvelope[FeatureCollection[PlacementCandidateFeature]]):
    """total: candidates of the city; returned: segments selected (at most k)."""

    weights: PlacementWeights
    min_distance_km: FiniteFloat = Field(description="Minimum distance between two selected segments")
