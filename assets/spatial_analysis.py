"""spatial analysis pipeline for London and Madrid."""

from __future__ import annotations

import argparse
import html
import json
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import folium
from branca.colormap import linear
from branca.element import Element
from scipy.sparse import csr_matrix, diags
from sklearn.cluster import KMeans
from sklearn.metrics import (
    calinski_harabasz_score,
    davies_bouldin_score,
    silhouette_score,
)
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import RobustScaler

from .schema import city_metadata

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "harmonized_traffic_data" / "traffic_clean.parquet"
DEFAULT_OUTPUT = ROOT / "outputs" / "2025"
FEATURES = (
    "log_value",
    "osm_lanes",
    "osm_maxspeed",
    "osm_oneway_implied",
    "dist_to_center_km",
)


def _json_default(value):
    if isinstance(value, (np.integer, np.floating)):
        return value.item()
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.isoformat()
    if pd.isna(value):
        return None
    raise TypeError(f"Cannot serialize {type(value).__name__}")


def _representative_points(frame: gpd.GeoDataFrame) -> gpd.GeoSeries:
    if frame.geometry.isna().any() or frame.geometry.is_empty.any():
        raise ValueError("Input contains missing or empty geometry.")
    if not frame.geometry.is_valid.all():
        raise ValueError("Input contains invalid geometry.")
    return frame.geometry.where(
        frame.geometry.geom_type == "Point", frame.geometry.representative_point()
    )


def select_observations(
    source: gpd.GeoDataFrame, city: str, year: int
) -> gpd.GeoDataFrame:
    required = {"city", "year", "metric_type", "location_id", "value", "geometry"}
    missing = required - set(source.columns)
    if missing:
        raise ValueError(f"Missing required input columns: {sorted(missing)}")
    frame = source[
        source["city"].eq(city)
        & source["year"].eq(year)
        & source["metric_type"].eq("AADT")
    ].copy()
    frame["value"] = pd.to_numeric(frame["value"], errors="coerce")
    frame = frame[frame["value"].gt(0) & frame["value"].notna()].copy()
    if frame.empty:
        raise ValueError(f"No positive AADT observations for {city} in {year}.")

    frame["_whole_road"] = frame["flow_scope"].eq("whole_road")
    frame["_observed"] = frame["data_kind"].eq("observed")
    frame["_clean_flags"] = frame["quality_flags"].isna()
    frame = frame.sort_values(
        ["location_id", "_whole_road", "_observed", "_clean_flags"],
        ascending=[True, False, False, False],
        kind="mergesort",
    )
    before = len(frame)
    frame = frame.drop_duplicates("location_id", keep="first").copy()
    frame["geometry"] = _representative_points(frame)
    frame = gpd.GeoDataFrame(frame, geometry="geometry", crs=source.crs or "EPSG:4326")
    frame = frame.to_crs("EPSG:4326")
    frame["lon"] = frame.geometry.x
    frame["lat"] = frame.geometry.y
    frame["observation_key"] = (
        frame["city"].astype(str)
        + ":"
        + frame["year"].astype(str)
        + ":"
        + frame["location_id"].astype(str)
        + ":"
        + frame["metric_type"].astype(str)
    )
    frame.attrs["dedup_before"] = before
    frame.attrs["dedup_after"] = len(frame)
    return frame.drop(columns=["_whole_road", "_observed", "_clean_flags"])


def _coordinates(frame: gpd.GeoDataFrame) -> np.ndarray:
    projected = frame.to_crs("EPSG:3035")
    return np.column_stack((projected.geometry.x, projected.geometry.y))


def _weights(coordinates: np.ndarray, k: int) -> tuple[csr_matrix, np.ndarray, int]:
    if len(coordinates) < 2:
        raise ValueError("At least two locations are required.")
    effective_k = min(k, len(coordinates) - 1)
    model = NearestNeighbors(n_neighbors=effective_k + 1).fit(coordinates)
    distances, neighbors = model.kneighbors(coordinates)
    distances, neighbors = distances[:, 1:], neighbors[:, 1:]
    rows = np.repeat(np.arange(len(coordinates)), effective_k)
    cols = neighbors.ravel()
    raw = csr_matrix(
        (np.ones(len(rows)), (rows, cols)),
        shape=(len(coordinates), len(coordinates)),
    )
    row_sums = np.asarray(raw.sum(axis=1)).ravel()
    weights = diags(1 / np.maximum(row_sums, 1)) @ raw
    return weights.tocsr(), distances[:, -1], effective_k


def _benjamini_hochberg(values: np.ndarray) -> np.ndarray:
    order = np.argsort(values)
    ranked = values[order] * len(values) / np.arange(1, len(values) + 1)
    adjusted = np.minimum.accumulate(ranked[::-1])[::-1]
    result = np.empty(len(values))
    result[order] = np.minimum(adjusted, 1)
    return result


def moran_lisa(
    values: np.ndarray, weights: csr_matrix, permutations: int, seed: int
) -> tuple[dict, pd.DataFrame]:
    centered = values - values.mean()
    denominator = float(centered @ centered)
    if denominator == 0:
        raise ValueError("Moran's I requires non-constant values.")
    n = len(values)
    observed_local = centered * weights.dot(centered)
    observed_global = n / weights.sum() * observed_local.sum() / denominator
    rng = np.random.default_rng(seed)
    null = np.empty(permutations)
    local_exceed = np.zeros(n, dtype=int)
    for index in range(permutations):
        permuted = rng.permutation(centered)
        null[index] = n / weights.sum() * permuted @ weights.dot(permuted) / denominator
        local_exceed += np.abs(centered * weights.dot(permuted)) >= np.abs(observed_local)
    p_value = (1 + np.count_nonzero(np.abs(null) >= abs(observed_global))) / (
        permutations + 1
    )
    local_p = (1 + local_exceed) / (permutations + 1)
    q_value = _benjamini_hochberg(local_p)
    lag = weights.dot(centered)
    significant = q_value < 0.05
    high = centered >= 0
    high_lag = lag >= 0
    quadrant = np.full(n, "Not Significant", dtype=object)
    quadrant[significant & high & high_lag] = "HH"
    quadrant[significant & ~high & ~high_lag] = "LL"
    quadrant[significant & high & ~high_lag] = "HL"
    quadrant[significant & ~high & high_lag] = "LH"
    lisa = pd.DataFrame(
        {
            "lisa_I": observed_local,
            "lisa_p_value": local_p,
            "lisa_q_value": q_value,
            "lisa_significant": significant,
            "lisa_quadrant": quadrant,
        }
    )
    summary = {
        "moran_I": float(observed_global),
        "expected_I": float(-1 / (n - 1)),
        "permutation_p_value": float(p_value),
        "n_locations": n,
        "permutations": permutations,
        "alpha": 0.05,
    }
    return summary, lisa


def _cluster(
    frame: gpd.GeoDataFrame, city: str, seed: int, candidate_k: tuple[int, ...]
) -> tuple[gpd.GeoDataFrame, pd.DataFrame, pd.DataFrame, dict]:
    coordinates = _coordinates(frame)
    metadata = city_metadata(city)
    center = gpd.GeoSeries(
        gpd.points_from_xy([float(metadata["lon"])], [float(metadata["lat"])]),
        crs="EPSG:4326",
    ).to_crs("EPSG:3035")
    center_xy = np.array([center.x.iloc[0], center.y.iloc[0]])
    frame = frame.copy()
    frame["dist_to_center_km"] = np.linalg.norm(coordinates - center_xy, axis=1) / 1000
    frame["log_value"] = np.log10(frame["value"])
    rates = frame[list(FEATURES)].isna().mean()
    usable = [name for name in FEATURES if rates[name] <= 0.5]
    feature_frame = pd.DataFrame(
        {
            name: pd.to_numeric(frame[name], errors="coerce").astype(float)
            for name in usable
        },
        index=frame.index,
    )
    missing = feature_frame.isna()
    feature_frame = feature_frame.fillna(feature_frame.median())
    scaled = RobustScaler().fit_transform(feature_frame)
    scores = []
    for k in candidate_k:
        if k >= len(frame):
            continue
        model = KMeans(n_clusters=k, n_init=20, random_state=seed)
        labels = model.fit_predict(scaled)
        scores.append(
            {
                "city": city,
                "method": "kmeans",
                "k": k,
                "inertia": float(model.inertia_),
                "silhouette": float(silhouette_score(scaled, labels)),
                "calinski_harabasz": float(calinski_harabasz_score(scaled, labels)),
                "davies_bouldin": float(davies_bouldin_score(scaled, labels)),
                "min_cluster_size": int(np.bincount(labels).min()),
            }
        )
    score_frame = pd.DataFrame(scores)
    chosen = score_frame.sort_values(
        ["silhouette", "min_cluster_size"], ascending=[False, False]
    ).iloc[0]
    model = KMeans(n_clusters=int(chosen["k"]), n_init=20, random_state=seed)
    frame["cluster_method"] = "kmeans"
    frame["cluster_id"] = model.fit_predict(scaled)
    frame["cluster_probability"] = np.nan
    frame["cluster_outlier_score"] = np.nan
    frame["feature_set"] = "|".join(usable)
    frame["imputed_any"] = missing.any(axis=1)
    profiles = (
        frame.groupby("cluster_id", as_index=False)
        .agg(
            n_locations=("location_id", "size"),
            mean_value=("value", "mean"),
            median_value=("value", "median"),
            iqr_value=("value", lambda x: x.quantile(0.75) - x.quantile(0.25)),
            mean_log_value=("log_value", "mean"),
            mean_osm_lanes=("osm_lanes", "mean"),
            median_osm_lanes=("osm_lanes", "median"),
            mean_osm_maxspeed=("osm_maxspeed", "mean"),
            mean_dist_to_center_km=("dist_to_center_km", "mean"),
            share_imputed=("imputed_any", "mean"),
            share_oneway=("osm_oneway_implied", "mean"),
            share_observed=("data_kind", lambda x: x.eq("observed").mean()),
            share_provider_estimated=(
                "data_kind",
                lambda x: x.eq("provider_estimated").mean(),
            ),
            mean_lat=("lat", "mean"),
            mean_lon=("lon", "mean"),
            dominant_osm_type=(
                "osm_type",
                lambda x: x.dropna().mode().iat[0] if not x.dropna().empty else None,
            ),
            dominant_flow_scope=(
                "flow_scope",
                lambda x: x.dropna().mode().iat[0] if not x.dropna().empty else None,
            ),
        )
    )
    profiles.insert(0, "city", city)
    profiles.insert(1, "year", int(frame["year"].iloc[0]))
    profiles.insert(2, "cluster_method", "kmeans")
    profiles.insert(4, "share", profiles["n_locations"] / len(frame))
    metadata_out = {
        "city": city,
        "n_locations": len(frame),
        "features_used": usable,
        "feature_missing_rates": {k: float(v) for k, v in rates.items()},
        "chosen_k": int(chosen["k"]),
        "dedup_before": frame.attrs.get("dedup_before"),
        "dedup_after": frame.attrs.get("dedup_after"),
    }
    return frame, profiles, score_frame, metadata_out


def _write_view(
    output: Path,
    layers: gpd.GeoDataFrame,
    profiles: pd.DataFrame,
    moran_rows: list[dict],
    validation: dict,
) -> dict:
    view = output / "view"
    maps = view / "maps"
    tables = view / "tables"
    maps.mkdir(parents=True, exist_ok=True)
    tables.mkdir(parents=True, exist_ok=True)
    profiles.to_html(tables / "cluster_profiles.html", index=False)
    layers.drop(columns="geometry").to_html(tables / "spatial_labels.html", index=False)
    popup_fields = [
        "city",
        "location_id",
        "year",
        "metric_type",
        "value",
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
    ]
    popup_aliases = [
        "City",
        "Location",
        "Year",
        "Metric",
        "AADT",
        "Flow scope",
        "Data kind",
        "Quality flags",
        "Imputed any",
        "OSM type",
        "OSM lanes",
        "OSM maxspeed (km/h)",
        "OSM one-way",
        "Distance to center (km)",
        "KNN distance (km)",
        "Cluster method",
        "Cluster",
        "LISA",
        "LISA p-value",
        "LISA q-value",
    ]
    cluster_colors = {
        int(cluster_id): color
        for cluster_id, color in zip(
            sorted(layers["cluster_id"].dropna().unique()),
            ["#1b9e77", "#d95f02", "#7570b3", "#e7298a", "#66a61e", "#e6ab02"],
        )
    }
    lisa_colors = {
        "HH": "#d73027",
        "LL": "#4575b4",
        "HL": "#fdae61",
        "LH": "#74add1",
        "Not Significant": "#bdbdbd",
    }
    map_checks = []
    for city, city_frame in layers.groupby("city"):
        figure, axis = plt.subplots(figsize=(9, 8))
        city_frame.plot(
            ax=axis,
            column="value",
            markersize=8,
            legend=True,
            cmap="viridis",
            missing_kwds={"color": "lightgrey"},
        )
        axis.set_title(f"{city} AADT {int(city_frame.year.iloc[0])}")
        axis.set_axis_off()
        figure.savefig(maps / f"{city.lower()}_aadt.png", dpi=180, bbox_inches="tight")
        plt.close(figure)
        center = [
            float(city_frame.geometry.y.mean()),
            float(city_frame.geometry.x.mean()),
        ]
        interactive = folium.Map(location=center, zoom_start=10, tiles=None)
        folium.TileLayer(
            tiles="https://tile.openstreetmap.de/{z}/{x}/{y}.png",
            name="OpenStreetMap (DE)",
            attr='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
            overlay=False,
            control=True,
            show=True,
        ).add_to(interactive)
        folium.TileLayer(
            tiles="https://a.tile.openstreetmap.fr/osmfr/{z}/{x}/{y}.png",
            name="OpenStreetMap (FR)",
            attr='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
            overlay=False,
            control=True,
            show=False,
        ).add_to(interactive)
        folium.TileLayer(
            tiles="https://tile.openstreetmap.org/{z}/{x}/{y}.png",
            name="OpenStreetMap (standard)",
            attr='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
            overlay=False,
            control=True,
            show=False,
        ).add_to(interactive)
        aadt_group = folium.FeatureGroup(name="AADT", show=True)
        cluster_group = folium.FeatureGroup(name="Clusters", show=False)
        lisa_group = folium.FeatureGroup(name="LISA", show=False)
        quality_group = folium.FeatureGroup(name="Data quality", show=False)
        aadt_color = linear.viridis.scale(
            float(city_frame["value"].min()), float(city_frame["value"].max())
        )
        aadt_color.caption = "AADT (vehicles/day)"

        def aadt_style(feature):
            value = feature["properties"].get("value")
            return {
                "color": "#333333",
                "weight": 0.5,
                "fillColor": aadt_color(value) if value is not None else "#bdbdbd",
                "fillOpacity": 0.8,
                "radius": 5,
            }

        def cluster_style(feature):
            cluster_id = feature["properties"].get("cluster_id")
            return {
                "color": "#222222",
                "weight": 0.5,
                "fillColor": cluster_colors.get(int(cluster_id), "#bdbdbd"),
                "fillOpacity": 0.85,
                "radius": 5,
            }

        def lisa_style(feature):
            quadrant = feature["properties"].get("lisa_quadrant")
            return {
                "color": "#222222",
                "weight": 0.5,
                "fillColor": lisa_colors.get(quadrant, "#bdbdbd"),
                "fillOpacity": 0.85,
                "radius": 5,
            }

        def quality_style(feature):
            return {
                "color": "#8c2d04",
                "weight": 1,
                "fillColor": "#f16913",
                "fillOpacity": 0.9,
                "radius": 6,
            }

        def display_value(value):
            if value is None or pd.isna(value):
                return "NA"
            if isinstance(value, float):
                return f"{value:.4g}"
            return str(value)

        def point_popup(row):
            rows = "".join(
                f"<tr><th>{html.escape(alias)}</th><td>{html.escape(display_value(row.get(field)))}</td></tr>"
                for field, alias in zip(popup_fields, popup_aliases)
            )
            return (
                '<div style="max-height:360px;overflow:auto">'
                "<table>"
                "<style>table{border-collapse:collapse;font:12px sans-serif}"
                "th,td{text-align:left;padding:3px 6px;border-bottom:1px solid #ddd}"
                "th{white-space:nowrap}</style>"
                f"{rows}</table></div>"
            )

        def add_points(frame, group, style):
            if frame.empty:
                return
            for _, row in frame.iterrows():
                feature = {"properties": row.to_dict()}
                visual = style(feature)
                folium.CircleMarker(
                    location=[row.geometry.y, row.geometry.x],
                    radius=visual["radius"],
                    color=visual["color"],
                    weight=visual["weight"],
                    fill=True,
                    fill_color=visual["fillColor"],
                    fill_opacity=visual["fillOpacity"],
                    opacity=1,
                    popup=folium.Popup(point_popup(row), max_width=420),
                    tooltip=(
                        f"{row['location_id']} | AADT {display_value(row['value'])} | "
                        f"Cluster {display_value(row['cluster_id'])} | "
                        f"LISA {display_value(row['lisa_quadrant'])}"
                    ),
                ).add_to(group)

        add_points(city_frame, aadt_group, aadt_style)
        add_points(city_frame, cluster_group, cluster_style)
        add_points(city_frame, lisa_group, lisa_style)
        quality_frame = city_frame[
            city_frame["imputed_any"]
            | city_frame["data_kind"].eq("provider_estimated")
            | city_frame["quality_flags"].notna()
        ]
        add_points(quality_frame, quality_group, quality_style)
        for group in (aadt_group, cluster_group, lisa_group, quality_group):
            group.add_to(interactive)
        aadt_color.add_to(interactive)
        legend = (
            '<div style="position: fixed; bottom: 20px; left: 20px; z-index: 9999; '
            'background: white; padding: 10px; border: 1px solid #777; '
            'font-size: 12px;"><b>Map layers</b><br>'
            '<span style="color:#d73027">■</span> LISA HH &nbsp;'
            '<span style="color:#4575b4">■</span> LISA LL &nbsp;'
            '<span style="color:#fdae61">■</span> LISA HL &nbsp;'
            '<span style="color:#74add1">■</span> LISA LH &nbsp;'
            '<span style="color:#f16913">■</span> quality flag/imputed</div>'
        )
        interactive.get_root().html.add_child(Element(legend))
        folium.LayerControl().add_to(interactive)
        map_path = maps / f"{city.lower()}_interactive.html"
        interactive.save(map_path)
        map_text = map_path.read_text(encoding="utf-8")
        map_checks.append(
            {
                "city": city,
                "path": str(map_path.relative_to(output)),
                "has_aadt_layer": '"AADT" : feature_group' in map_text,
                "has_cluster_layer": '"Clusters" : feature_group' in map_text,
                "has_lisa_layer": '"LISA" : feature_group' in map_text,
                "has_quality_layer": '"Data quality" : feature_group' in map_text,
                "has_full_popup": all(alias in map_text for alias in popup_aliases),
                "has_osm_layer": "tile.openstreetmap" in map_text,
                "has_legend": "Map layers" in map_text,
            }
        )
    city_cards = []
    moran_by_city = {row["city"]: row for row in moran_rows}
    for city in sorted(validation["cities"]):
        city_profiles = profiles[profiles["city"].eq(city)]
        city_summary = city_profiles.assign(
            weighted_value=city_profiles["mean_value"] * city_profiles["n_locations"]
        )
        n_locations = int(city_profiles["n_locations"].sum())
        mean_value = float(city_summary["weighted_value"].sum() / n_locations)
        median_value = float(
            layers.loc[layers["city"].eq(city), "value"].median()
        )
        moran = moran_by_city[city]
        city_cards.append(
            f"<article><h3>{html.escape(city)}</h3>"
            f"<p><b>Locations:</b> {n_locations:,}<br>"
            f"<b>Mean / median AADT:</b> {mean_value:,.1f} / {median_value:,.1f}<br>"
            f"<b>Moran's I:</b> {moran['moran_I']:.3f} "
            f"(p={moran['permutation_p_value']:.3f})<br>"
            f"<b>Selected clusters:</b> "
            f"{', '.join(str(int(x)) for x in sorted(city_profiles['cluster_id'].unique()))}"
            "</p></article>"
        )
    summary_html = "\n".join(city_cards)
    (view / "index.html").write_text(
        f"""<!doctype html><meta charset="utf-8"><title>spatial analysis review</title>
<style>body{{font-family:system-ui,sans-serif;max-width:1100px;margin:2rem auto;padding:0 1rem}}
article{{display:inline-block;vertical-align:top;border:1px solid #ccc;padding:1rem;margin:.5rem;width:280px}}
li{{margin:.4rem 0}} .note{{background:#f5f5f5;padding:1rem}}</style>
<h1>spatial analysis review</h1>
<p class="note"><b>Scope:</b> London and Madrid, 2025, AADT. This is a read-only
review of canonical outputs. Use the interactive maps as the primary result-checking
interface. Switch layers and click points to inspect the full result.</p>
<h2>Summary</h2>{summary_html}
<h2>How to read</h2>
<ul><li>AADT is average vehicles per day, not congestion.</li>
<li>Moran's I measures city-wide spatial autocorrelation.</li>
<li>LISA identifies local HH/LL/HL/LH patterns.</li>
<li>Clusters group locations by AADT and road/context features.</li></ul>
<h2>Maps</h2><ul>
<li><a href="maps/london_aadt.png">London AADT</a></li>
<li><a href="maps/madrid_aadt.png">Madrid AADT</a></li>
<li><a href="maps/london_interactive.html">London interactive map</a></li>
<li><a href="maps/madrid_interactive.html">Madrid interactive map</a></li>
</ul><h2>Tables</h2><ul>
<li><a href="tables/cluster_profiles.html">Cluster profiles</a></li>
<li><a href="tables/spatial_labels.html">Spatial labels</a></li>
</ul><h2>Canonical outputs</h2><ul>
<li><a href="../global_moran.csv">Global Moran</a></li>
<li><a href="../clustering_scores.csv">Clustering scores</a></li>
<li><a href="../validation_report.json">Validation report</a></li>
</ul>""",
        encoding="utf-8",
    )
    manifest = {}
    for path in sorted(output.glob("*")):
        if path.is_file():
            manifest[path.name] = {"bytes": path.stat().st_size}
    for path in sorted(view.rglob("*")):
        if path.is_file():
            manifest[str(path.relative_to(view))] = {"bytes": path.stat().st_size}
    (view / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return {
        "maps": map_checks,
        "index_has_summary": "<h2>Summary</h2>" in (view / "index.html").read_text(
            encoding="utf-8"
        ),
        "index_has_instructions": "<h2>How to read</h2>"
        in (view / "index.html").read_text(encoding="utf-8"),
    }


def run(
    input_path: Path = DEFAULT_INPUT,
    output: Path = DEFAULT_OUTPUT,
    cities: tuple[str, ...] = ("London", "Madrid"),
    year: int = 2025,
    seed: int = 42,
    k_neighbors: int = 8,
    permutations: int = 999,
) -> None:
    input_path = input_path.resolve()
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    source = gpd.read_parquet(input_path)
    labels = []
    layers = []
    profiles = []
    scores = []
    moran_rows = []
    metadata = {
        "run_timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "input": str(input_path.relative_to(ROOT)),
        "output": str(output.relative_to(ROOT)),
        "cities": list(cities),
        "year": year,
        "metric_type": "AADT",
        "crs_input": str(source.crs or "EPSG:4326"),
        "crs_analysis": "EPSG:3035",
        "neighbor_method": "KNN",
        "k_neighbors": k_neighbors,
        "permutations": permutations,
        "random_seed": seed,
        "candidate_k": [3, 4, 5, 6],
        "missing_policy": "median_by_city_with_imputation_flag",
        "software": {"python": platform.python_version(), "pandas": pd.__version__},
        "city_metadata": {},
    }
    try:
        metadata["git_commit"] = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        metadata["git_commit"] = None
    for city in cities:
        frame = select_observations(source, city, year)
        coordinates = _coordinates(frame)
        weights, nearest_distance, effective_k = _weights(coordinates, k_neighbors)
        frame["knn_distance_km"] = nearest_distance / 1000
        moran, lisa = moran_lisa(
            np.log10(frame["value"].to_numpy(float)), weights, permutations, seed
        )
        moran.update({"city": city, "year": year, "metric_type": "AADT", "k": effective_k})
        moran_rows.append(moran)
        frame, city_profiles, city_scores, city_meta = _cluster(
            frame, city, seed, (3, 4, 5, 6)
        )
        frame = pd.concat([frame.reset_index(drop=True), lisa.reset_index(drop=True)], axis=1)
        labels.append(frame.drop(columns="geometry"))
        layers.append(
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
                    "lisa_significant",
                    "geometry",
                ]
            ]
        )
        profiles.append(city_profiles)
        scores.append(city_scores)
        metadata["city_metadata"][city] = city_meta

    label_frame = pd.concat(labels, ignore_index=True)
    layer_frame = gpd.GeoDataFrame(pd.concat(layers, ignore_index=True), crs="EPSG:4326")
    profile_frame = pd.concat(profiles, ignore_index=True)
    score_frame = pd.concat(scores, ignore_index=True)
    label_frame.to_parquet(output / "cluster_labels.parquet", index=False)
    layer_frame.to_file(output / "spatial_layers.geojson", driver="GeoJSON")
    profile_frame.to_csv(output / "cluster_profiles.csv", index=False)
    score_frame.to_csv(output / "clustering_scores.csv", index=False)
    pd.DataFrame(moran_rows).to_csv(output / "global_moran.csv", index=False)
    validation = {
        "labels_rows": len(label_frame),
        "layers_rows": len(layer_frame),
        "duplicate_city_location": int(
            label_frame.duplicated(["city", "location_id"]).sum()
        ),
        "geometry_valid": bool(layer_frame.geometry.is_valid.all()),
        "geometry_empty": int(layer_frame.geometry.is_empty.sum()),
        "crs": str(layer_frame.crs),
        "cities": sorted(layer_frame.city.unique().tolist()),
        "years": sorted(layer_frame.year.unique().tolist()),
    }
    if validation["duplicate_city_location"] or not validation["geometry_valid"]:
        raise ValueError(f"Output validation failed: {validation}")
    with (output / "run_metadata.json").open("w", encoding="utf-8") as handle:
        json.dump(metadata, handle, ensure_ascii=False, indent=2, default=_json_default)
    with (output / "feature_schema.json").open("w", encoding="utf-8") as handle:
        json.dump(
            {
                "features": list(FEATURES),
                "transformations": {
                    "log_value": "log10(value)",
                    "dist_to_center_km": "EPSG:3035 Euclidean distance / 1000",
                    "numeric_missing": "median by city with imputed_any flag",
                    "scaler": "RobustScaler",
                },
                "excluded_from_team6_features": [
                    "cluster_id",
                    "lisa_I",
                    "lisa_p_value",
                    "lisa_q_value",
                    "lisa_quadrant",
                ],
            },
            handle,
            ensure_ascii=False,
            indent=2,
        )
    validation["review_checks"] = _write_view(
        output, layer_frame, profile_frame, moran_rows, validation
    )
    with (output / "validation_report.json").open("w", encoding="utf-8") as handle:
        json.dump(validation, handle, ensure_ascii=False, indent=2)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--cities", nargs="+", default=["London", "Madrid"])
    parser.add_argument("--year", type=int, default=2025)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--k-neighbors", type=int, default=8)
    parser.add_argument("--permutations", type=int, default=999)
    args = parser.parse_args(argv)
    run(
        args.input,
        args.output,
        tuple(args.cities),
        args.year,
        args.seed,
        args.k_neighbors,
        args.permutations,
    )
    print(f"spatial analysis outputs written to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
