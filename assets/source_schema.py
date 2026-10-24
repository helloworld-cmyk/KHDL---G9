import numpy as np
import pandas as pd
import shapely
import geopandas as gpd
from .validate_dataset import validate_dataset
from .data_utils import flags_join

PAPER_URL = "https://www.nature.com/articles/s41597-025-05698-y"
KEY = ["city", "station_id", "year", "direction"]
TARGETS = ["AADT", "AAWT", "TR_AADT", "TR_AAWT", "2W_AADT", "2W_AAWT", "TR_pct_AADT", "TR_pct_AAWT"]
OSM_COLUMNS = ["osmid", "osm_name", "osm_type", "osm_lanes", "osm_oneway", "osm_maxspeed", "osm_distance"]


def geojson_view(frame):
    return frame.drop(columns=['geometry_wkt', 'geometry'], errors='ignore').copy()


def to_paper(frame, city):
    df = frame.copy()
    df["year"] = pd.to_numeric(df.year, errors="coerce")
    invalid = ~df.year.isin(city.years) | df.year.mod(1).ne(0)
    excluded = df.loc[invalid].copy()
    excluded["rejection_reason"] = "outside_configured_year_scope_or_invalid_year"
    df = df.loc[~invalid].copy()
    df["year"] = df.year.astype(int)
    for col in ["station_id", "direction"]:
        df[col] = df[col].astype("string").fillna("unknown")
    df['actual_metric'] = df.metric
    if city.key == 'helsinki':
        df['actual_metric'] = df.metric.replace({'AADT':'REPRESENTATIVE_WEEKDAY',
                                               'TR_AADT':'TR_REPRESENTATIVE_WEEKDAY'})
    if city.key == "malmo":
        df["metric"] = df.metric.replace({"WEEKDAY_PROXY": "AADT", "TR_pct_WEEKDAY_PROXY": "TR_pct_AADT"})
        df["quality_flags"] = df.quality_flags.map(lambda s: flags_join(s, "paper_AADT_label_is_Tue_Thu_proxy"))
        df["geometry_wkt"] = shapely.to_wkt(shapely.centroid(shapely.from_wkt(df.geometry_wkt.to_numpy())))
        points = shapely.from_wkt(df.geometry_wkt.to_numpy())
        df["longitude"], df["latitude"] = shapely.get_x(points), shapely.get_y(points)
    elif city.key == "stockholm":
        df["source_temporal_metric"] = df.metric
        mapping = {"AAWT": "AADT", "TR_AAWT": "TR_AADT", "TR_pct_AAWT": "TR_pct_AADT"}
        weekday = df.metric.isin(mapping)
        df.loc[weekday, "quality_flags"] = df.loc[weekday, "quality_flags"].map(lambda s: flags_join(s, "paper_AADT_label_is_source_weekday_flow"))
        df["metric"] = df.metric.replace(mapping)
    conflicts = df.duplicated(KEY + ["metric"], keep=False)
    duplicate = df.duplicated(keep='first')
    exact = df.loc[duplicate].copy()
    exact['rejection_reason'] = 'exact_duplicate_source_metric_record'
    df = df.loc[~duplicate].copy()
    conflicts = df.duplicated(KEY + ["metric"], keep=False)
    ambiguous = df.loc[conflicts].copy()
    ambiguous["rejection_reason"] = "conflicting_source_key_requires_city_rule"
    df = df.loc[~conflicts]
    known = df.metric.isin(TARGETS)
    unknown = df.loc[~known].copy()
    unknown["rejection_reason"] = "unrecognized_annual_metric"
    df = df.loc[known]
    if df.empty:
        raise ValueError("No recognized annual observations in paper year scope")
    values = df.pivot(index=KEY, columns="metric", values="value").reset_index()
    values.columns.name = None
    df["_priority"] = df.metric.map({city.primary_metric: 0,
        'AAWT' if city.primary_metric == 'AADT' else 'AADT': 1}).fillna(2)
    meta = df.sort_values("_priority", kind="stable").drop_duplicates(KEY)
    exclude = ["metric", "value", "unit", "_priority", *[c for c in TARGETS if c in meta]]
    out = values.merge(meta.drop(columns=exclude), on=KEY, validate="one_to_one")
    for metric in TARGETS:
        diagnostics = [c for c in ['actual_metric','source_metric','metric_definition','temporal_basis',
            'source_record_id','source_file','unit','source_period_start','source_period_end',
            'observed_days','expected_days','coverage_ratio','interpolated_hours','provider_imputed_hours'] if c in df]
        sub = df.loc[df.metric.eq(metric), KEY + diagnostics]
        if len(sub) and diagnostics:
            sub = sub.rename(columns={c:f'{c}_{metric}' for c in diagnostics})
            out = out.merge(sub,on=KEY,how='left',validate='one_to_one')
    out = out.drop(columns=['eligible_for_trend'], errors='ignore')
    for c in TARGETS:
        if c not in out:
            out[c] = np.nan
        out[c] = pd.to_numeric(out[c], errors="coerce")
    out["raw_name"] = out.road_name
    out["raw_direction"] = out.direction.mask(out.direction.isin(["both", "unknown"]))
    out["raw_oneway"] = out.direction.ne("both").astype("boolean")
    out.loc[out.direction.eq("unknown"), "raw_oneway"] = pd.NA
    if 'raw_lanes' not in out:
        out["raw_lanes"] = pd.NA
    if 'raw_techno' not in out:
        out["raw_techno"] = pd.NA
    out["source_direction"] = out.direction
    if city.country == "United Kingdom":
        out['reference_raw_oneway'] = True
        out["raw_oneway"] = False
        out["raw_direction"] = pd.NA
        out['source_section_description'] = out.junction_start.fillna("") + "-->" + out.junction_end.fillna("")
        out["source_oneway"] = False
        out["quality_flags"] = out.quality_flags.map(lambda s: flags_join(s, "DfT_both_directions_reference_oneway_corrected"))
    if 'source_oneway' not in out:
        out['source_oneway'] = out.raw_oneway
    out["unit"] = "vehicles/day; TR_pct_* in percent; speed in km/h"
    out["protocol"] = "paper_reproduction_v1"
    out["paper_url"] = PAPER_URL
    out["primary_metric"] = city.primary_metric
    out['schema_version'] = 'source_aware_handoff_v2'
    out['station_id_kind'] = 'provider_identifier'
    out.loc[out.station_id.str.startswith('geometry_'), 'station_id_kind'] = 'geometry_derived_not_stable'
    if city.key == 'stockholm':
        out['station_id_kind'] = 'site_and_network_extent_composite'
    out['measurement_id'] = out.get('source_site_id', out.station_id)
    if city.key == 'stockholm':
        out['measurement_id_kind'] = 'provider_site_shared_across_segments; combine_with_year_and_direction'
    else:
        out['measurement_id_kind'] = out.station_id_kind
    out['in_paper_scope'] = out.year.isin(city.paper_years or city.years)
    out['data_kind'] = ('modelled_traffic' if city.key == 'amsterdam' else
                        'independent_research_curated_traffic' if city.key == 'madrid' and out.measurement_method.eq('independent_research_curated_quarter_hour_rates').all() else
                        'representative_weekday_proxy' if city.key in ['malmo','helsinki'] else
                        'observed_or_provider_estimated_traffic')
    if city.country == 'United Kingdom':
        method = out.measurement_method.fillna('').str.lower()
        estimated = method.str.contains('estimat', regex=False)
        counted = method.str.contains('count', regex=False) & ~estimated
        out.loc[estimated, 'data_kind'] = 'provider_estimated_traffic'
        out.loc[counted, 'data_kind'] = 'provider_annualised_count'
    elif city.key in ['zurich', 'lisbon', 'luxembourg']:
        out['data_kind'] = 'derived_from_source_counts'
    elif city.key == 'barcelona':
        out['data_kind'] = 'calendar_weighted_provider_monthly_means'
    from .network import utc_now
    current_year = int(utc_now()[:4])
    out['temporal_status'] = np.where(out.year.ge(current_year), 'open_calendar_year', 'closed_calendar_year')
    if city.key == 'amsterdam':
        out['temporal_status'] = np.where(out.year.gt(current_year), 'future_model_scenario', 'model_base_or_scenario_year')
        future = out.year.gt(current_year)
        out.loc[future,'quality_flags'] = out.loc[future,'quality_flags'].map(lambda s: flags_join(s,'future_model_scenario_not_observation'))
    else:
        partial = out.year.ge(current_year)
        out.loc[partial,'quality_flags'] = out.loc[partial,'quality_flags'].map(lambda s: flags_join(s,'open_year_not_final_annual_average'))
    if city.key == 'luxembourg':
        incomplete_release = out.year.eq(2025)
        out.loc[incomplete_release,'quality_flags'] = out.loc[incomplete_release,'quality_flags'].map(
            lambda s: flags_join(s,'provider_2025_release_excludes_PC_counters'))
    parts = [part for part in [excluded, exact, ambiguous, unknown] if len(part)]
    return out, pd.concat(parts, ignore_index=True) if parts else excluded


def validate_paper(out, city):
    df = out.copy()
    primary = city.primary_metric
    reasons = pd.Series("", index=df.index, dtype="string")
    def reject(mask, reason):
        reasons.loc[mask] = reasons.loc[mask].map(lambda s: flags_join(s, reason))
    target = pd.to_numeric(df[primary], errors="coerce")
    reject(~np.isfinite(target) | ~target.between(2, 200_000), "primary_outside_2_200000_or_missing")
    geom = shapely.from_wkt(df.geometry_wkt.fillna("").to_numpy(), on_invalid="ignore")
    reject(~shapely.is_valid(geom) | shapely.is_empty(geom), "missing_or_invalid_geometry")
    allowed_geometry_types = [0, 1, 5] if city.key == 'valencia' else [0, 1]
    reject(~pd.Series(shapely.get_type_id(geom), index=df.index).isin(allowed_geometry_types), "unsupported_source_geometry")
    reject(df.station_id.isna() | df.station_id.eq("unknown"), "missing_station_id")
    for col in TARGETS:
        if col == primary:
            continue
        invalid = df[col].notna() & (~np.isfinite(df[col]) | df[col].lt(0))
        if "pct" in col:
            invalid |= df[col].gt(100)
        if invalid.any():
            df.loc[invalid, 'invalid_original_' + col] = df.loc[invalid, col]
        df.loc[invalid, col] = np.nan
        df.loc[invalid, "quality_flags"] = df.loc[invalid, "quality_flags"].map(lambda s: flags_join(s, f"invalid_optional_{col}_set_null"))
    accepted = df.loc[reasons.eq("")].copy()
    reference = gpd.GeoDataFrame(accepted.copy(),
        geometry=shapely.from_wkt(accepted.geometry_wkt.to_numpy()), crs=4326)
    reference = validate_dataset(reference, var=primary)
    accepted = accepted.loc[reference.index]
    rejected = df.loc[reasons.ne("")].copy()
    rejected["rejection_reason"] = reasons.loc[rejected.index]
    return accepted.reset_index(drop=True), rejected, {"protocol": "paper_reproduction_v1", "primary_metric": primary,
        "primary_range_inclusive": [2, 200000], "annual_coverage_exclusion": False,
        "input_point_years": len(df), "accepted_point_years": len(accepted), "filtered_point_years": len(rejected),
        "shared_validator": "assets.validate_dataset.validate_dataset",
        "reference_branch": "10_processed_cities@9f6671a"}
