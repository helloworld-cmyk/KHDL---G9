# Usage: python -m assets.prepare_handoff --cities all
import argparse
import json
import time
import traceback
from pathlib import Path

import geopandas as gpd
import pandas as pd
from .common import locate
from .config import CITIES, select_cities
from .data_utils import flags_join
from .network import sha256, write_json
from .notebook_loader import load_city
from .reference_workflow import match_with_reference
from .reporting import publish
from .source_schema import KEY, OSM_COLUMNS, to_paper, validate_paper


def prepare_one(root, city):
    started = time.monotonic()
    source = locate(root, city)
    side = source.with_name(source.name + '.metadata.json')
    digest = sha256(source)
    if side.exists() and json.loads(side.read_text(encoding='utf-8')).get('sha256') != digest:
        raise ValueError('Source checksum disagrees with collection manifest')
    module = load_city(city.key, root)
    frame, details = module.preprocess(source, work=city.folder(root) / 'reports/aggregation')
    wide, source_rejected = to_paper(frame, city)
    accepted, rejected, checks = validate_paper(wide, city)
    if accepted.empty or accepted.duplicated(KEY).any():
        raise ValueError('Empty result or duplicated observation keys')
    source_rejected['record_granularity'] = 'source_metric_record'
    rejected['record_granularity'] = 'point_year'
    rejected = pd.concat([x for x in [source_rejected, rejected] if len(x)], ignore_index=True) if len(source_rejected) else rejected
    try:
        accepted, osm = match_with_reference(accepted, city, root, offline=True)
    except (FileNotFoundError, ValueError) as exc:
        if not any(message in str(exc) for message in ['No verified OSM snapshot',
                    'outside cached OSM extent', 'outside the queried OSM point buffers']):
            raise
        for column in OSM_COLUMNS:
            accepted[column] = None
        accepted['osm_match_status'] = 'pending_snapshot_unavailable'
        accepted['osm_matching_method'] = 'pending: source extent requires a verified OSM snapshot'
        accepted['osm_match_detail'] = str(exc)
        accepted['quality_flags'] = accepted.quality_flags.map(lambda x: flags_join(x, 'OSM_pending_snapshot_unavailable'))
        osm = dict(status='pending_snapshot_unavailable', reason=str(exc), rematched_this_run=False)
    mode = 'reprocessed_from_local_raw'
    if city.key == 'madrid' and source.suffix.lower() == '.rar':
        mode = 'reaggregated_from_existing_hourly_cache_archive_checksum_verified'
    accepted['processing_status'] = mode
    accepted['processing_run'] = 'handoff_20261023'
    accepted['input_sha256'] = digest
    result = publish(root, city, source, accepted, rejected,
                     {**details, **checks, 'osm': osm, 'processing_status': mode,
                      'excluded_source_metric_rows': len(source_rejected)}, plots=False)
    readback = []
    for name in result['exports']:
        path = root / name
        data = json.loads(path.read_text(encoding='utf-8'))
        features = data['features']
        if features:
            geo = gpd.read_file(path)
            if geo.crs.to_epsg() != 4326 or not geo.geometry.is_valid.all() or geo.geometry.is_empty.any():
                raise ValueError(f'Invalid exported CRS/geometry: {name}')
            if not geo.city.eq(city.name).all() or not geo.country.eq(city.country).all():
                raise ValueError(f'Exported city/country mismatch: {name}')
            if geo.duplicated(KEY).any():
                raise ValueError(f'Duplicate exported keys: {name}')
            reference = accepted[accepted.year.eq(int(path.stem.split('_')[-1]))]
            if len(geo) != len(reference):
                raise ValueError(f'Export row count mismatch: {name}')
            for column in ['AADT', 'AAWT']:
                pd.testing.assert_series_equal(geo[column].astype(float).reset_index(drop=True),
                    reference[column].astype(float).reset_index(drop=True), check_names=False)
        readback.append(dict(path=name, records=len(features), sha256=sha256(path), bytes=path.stat().st_size))
    if sum(item['records'] for item in readback) != len(accepted):
        raise ValueError('City-year files do not reconcile with annual table')
    return dict(city=city.name, country=city.country, status='success', processing_status=mode,
        input=str(source.relative_to(root)), input_sha256=digest,
        raw_rows=details.get('raw_rows', details.get('source_rows_in_scope')),
        normalized_metric_rows=len(frame), pivoted_observations=len(wide),
        source_metric_rows_rejected=len(source_rejected), accepted_observations=len(accepted),
        rejected_observations=checks['filtered_point_years'], osm=osm, exports=readback,
        seconds=round(time.monotonic()-started, 2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cities', nargs='+', default=['all'])
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    report = root / 'docs/handoff_20261023/rerun_results.json'
    baseline = json.loads((report.parent / 'baseline.json').read_text(encoding='utf-8'))
    if {(c.country, c.name) for c in CITIES.values()} != {(v['country'], k) for k,v in baseline['scope_18'].items()}:
        raise ValueError('18-city ownership changed from initial scope')
    previous = json.loads(report.read_text(encoding='utf-8')) if report.exists() else []
    results = {x['city']:x for x in previous}
    failed = False
    for city in select_cities(args.cities):
        print('START', city.name, flush=True)
        try:
            result = prepare_one(root, city)
        except Exception as exc:
            failed = True
            traceback.print_exc()
            result = dict(city=city.name, status='failed', error=str(exc),
                          processing_status='not_successfully_recreated; consult_prior_output_and_local_backup')
        results[city.name] = result
        write_json(report, list(results.values()))
        print('RESULT', city.name, result['status'], result.get('accepted_observations'), flush=True)
    if failed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
