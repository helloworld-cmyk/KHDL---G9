from .config import CITIES

FRIEND_CITIES = {
    'Vienna': 'Austria', 'Brno': 'Czechia', 'Copenhagen': 'Denmark',
    'Bordeaux': 'France', 'Grenoble': 'France', 'Lille': 'France', 'Lyon': 'France',
    'Marseille': 'France', 'Montpellier': 'France', 'Paris': 'France', 'Rennes': 'France',
    'Rouen': 'France', 'Toulouse': 'France', 'Berlin': 'Germany', 'Hamburg': 'Germany',
    'Dublin': 'Ireland', 'Milan': 'Italy',
}
ALL_CITIES = {**FRIEND_CITIES, **{c.name: c.country for c in CITIES.values()}}
assert len(ALL_CITIES) == 34 and not set(FRIEND_CITIES) & {c.name for c in CITIES.values()}

LIMITATIONS = {
    'Vienna': 'reference_unweighted_monthly_means;some_incomplete_station_years;raw_pipeline_not_rerun',
    'Brno': 'source_station_id_not_exported;one_OSM_way_represents_source_line;raw_pipeline_not_rerun',
    'Copenhagen': 'source_station_id_and_campaign_not_exported;raw_pipeline_not_rerun',
    'Bordeaux': 'historical_position_join_not_reverified;source_station_id_not_exported;raw_pipeline_not_rerun',
    'Grenoble': 'single_year;source_reliability_and_station_id_not_exported;raw_pipeline_not_rerun',
    'Lille': 'OSM_join_key_not_reverified;source_station_id_not_exported;raw_pipeline_not_rerun',
    'Lyon': 'lane_or_campaign_additivity_not_verified;source_station_id_not_exported;raw_pipeline_not_rerun',
    'Marseille': 'full_raw_missing;source_station_id_not_exported;existing_output_only',
    'Montpellier': 'measurement_may_repeat_across_network_segments;source_station_id_not_exported;raw_pipeline_not_rerun',
    'Paris': 'incomplete_local_raw;source_station_id_not_exported;existing_output_only',
    'Rennes': 'direction_sum_and_speed_aggregation_not_reverified;source_station_id_not_exported;raw_pipeline_not_rerun',
    'Rouen': 'temporary_counts_only;source_station_id_and_campaign_not_exported;raw_pipeline_not_rerun',
    'Toulouse': 'campaign_or_direction_duplicates_unresolved;source_station_id_not_exported;raw_pipeline_not_rerun',
    'Berlin': 'shared_hourly_missing_category_and_speed_risk;source_station_id_not_exported;raw_pipeline_not_rerun',
    'Hamburg': 'historical_OSM_snapshot_not_verified;changing_station_panel;raw_pipeline_not_rerun',
    'Dublin': 'detector_additivity_and_end_time_labels_not_verified;source_station_id_not_exported;raw_pipeline_not_rerun',
    'Milan': 'empty_hour_sum_can_be_zero;incomplete_half_hour_check;2024_January_November_only;raw_pipeline_not_rerun',
    'Malmo': 'representative_TueThu_proxy_not_full_year_AADT',
    'Helsinki': 'representative_autumn_weekday_not_full_year_AADT',
    'Stockholm': 'source_weekday_flow_can_use_AADT_compatibility_label;shared_measurement_across_segments',
    'Geneva': 'current_snapshot_cannot_reconstruct_full_historical_network',
    'Zurich': 'naive_local_24h_DST_convention;2026_open_year;provider_and_own_imputation_present',
    'Amsterdam': 'modelled_not_observed;future_scenarios;retained_nearest_way_cache_not_HMM',
    'Luxembourg': '2025_release_excludes_PC;variable_daily_coverage',
    'Oslo': 'provider_coverage_only_when_available;FUA_scope',
    'Lisbon': 'variable_daily_coverage;physical_DST_days;source_point_geometry',
    'Barcelona': 'different_network_from_paper;monthly_weekday_estimate;OSM_pending_new_snapshot',
    'Valencia': 'regional_network_not_paper_municipal_sample;full_multipart_segments;OSM_pending_new_snapshot',
    **{c.name: 'provider_annualised_or_estimated_AADF;both_directions;coverage_not_reported;changing_station_panel'
       for c in CITIES.values() if c.country == 'United Kingdom'},
}
