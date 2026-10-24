import argparse
import copy
import csv
import hashlib
import json
import math
import re
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

import geopandas as gpd
from shapely.geometry import shape
from shapely.validation import explain_validity
from .config import CITIES
from .data_utils import flags_join
from .handoff_registry import ALL_CITIES, FRIEND_CITIES, LIMITATIONS
from .network import sha256, write_json
from .source_schema import OSM_COLUMNS, TARGETS

VERSION = 'traffic_handoff_v2_20261023'
AS_OF_YEAR = 2026


def boolean_label(value, osm=False):
    if value is None or value == '':
        return None, None
    if isinstance(value, bool):
        return value, None
    label = str(value).strip().lower()
    if label in {'true', 'yes', '1', '1.0', 't'} or (osm and label == '-1'):
        return True, None
    if label in {'false', 'no', '0', '0.0', 'f'}:
        return False, None
    if label in {'null', 'none', 'nan', 'unknown'}:
        return None, None
    return None, 'variable_or_unrecognized_boolean_label'


def numeric(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (ValueError, TypeError):
        return None


def identity(properties, city, country, year):
    for name, expected in [('city', city), ('country', country), ('year', year)]:
        actual = properties.get(name)
        if actual is not None and actual != '':
            if name == 'year':
                parsed = numeric(actual)
                if parsed != expected:
                    raise ValueError(f'{city}: year {actual!r} conflicts with filename year {year}')
            elif actual != expected:
                raise ValueError(f'{city}: {name} {actual!r} conflicts with path {expected!r}')
        properties[name] = expected


def normalize_feature(feature, *, city, country, year, source_file, checksum, index, owner, input_version):
    result = copy.deepcopy(feature)
    p = result.setdefault('properties', {})
    identity(p, city, country, year)
    issues, changes = [], []
    for column in ['osm_oneway', 'raw_oneway', 'source_oneway']:
        if column in p:
            original = p[column]
            p[column], issue = boolean_label(original, osm=column == 'osm_oneway')
            if original is not None and (type(original) is not type(p[column]) or original != p[column]):
                p[column + '_source_value'] = original
                changes.append(column + ':nullable_boolean_from_label')
            if issue:
                issues.append(column + ':' + issue)
    for column in TARGETS + ['savg', 's85', 'TR_savg', 'TR_s85', 'osm_lanes', 'osm_maxspeed', 'osm_distance', 'raw_lanes']:
        if column in p and p[column] is not None:
            original = p[column]
            value = numeric(original)
            if value is None:
                p[column + '_source_value'] = original
                issues.append(column + ':non_numeric_or_non_finite')
                changes.append(column + ':unusable_value_set_null_original_preserved')
            elif isinstance(original, str):
                changes.append(column + ':numeric_string_parsed')
            p[column] = value
    if p.get('osmid') is not None:
        value = numeric(p['osmid'])
        if value is not None and value.is_integer():
            p['osmid'] = str(int(value))
        else:
            p['osmid'] = str(p['osmid'])
    for column in OSM_COLUMNS + ['AADT', 'AAWT']:
        p.setdefault(column, None)
    if owner == 'friend':
        p.setdefault('station_id', str(p['Street_id']) if p.get('Street_id') is not None else None)
        p['station_id_kind'] = 'provider_Street_id' if p.get('Street_id') is not None else 'not_exported_in_source'
        p.setdefault('measurement_id', p['station_id'])
        p.setdefault('measurement_id_kind', p['station_id_kind'])
        if 'direction' not in p:
            p['direction'] = ('both' if p.get('raw_oneway') is False else
                              str(p['raw_direction']) if p.get('raw_oneway') is True and p.get('raw_direction') is not None else None)
        p['direction_evidence'] = 'existing_source_properties_only; not_inferred_from_OSM'
        p.setdefault('data_kind', 'unknown_existing_output')
        p.setdefault('protocol', None)
        p['processing_status'] = 'existing_treated_output_not_reprocessed'
        p.setdefault('osm_match_status', 'matched_in_existing_output_unverified' if p.get('osmid') is not None
                     else 'unmatched_or_not_run_unknown')
        p.setdefault('temporal_status', 'open_calendar_year' if year >= AS_OF_YEAR else 'closed_calendar_year')
        for metric in TARGETS:
            if p.get(metric) is not None:
                p.setdefault('actual_metric_' + metric, metric + '_as_labelled_in_existing_output')
                p.setdefault('metric_definition_' + metric, 'Existing output label; source aggregation has not been rerun or fully verified')
        changes.append('city_country_year_filled_from_path_when_absent')
    p['handoff_owner'] = owner
    p['handoff_source_file'] = source_file
    p['handoff_source_sha256'] = checksum
    p['handoff_source_feature_index'] = index
    p['handoff_input_version'] = input_version
    p['handoff_schema'] = VERSION
    p['source_document'] = f'datasets/{country}/{city}/{city}.md'
    p['city_limitations'] = LIMITATIONS.get(city, '')
    p['record_id'] = hashlib.sha256(f'{source_file}|{checksum}|{index}'.encode()).hexdigest()
    p['record_id_kind'] = 'file_version_and_feature_index; NOT_stable_station_id'
    if 'id' in result:
        p['handoff_original_feature_id'] = result['id']
    result['id'] = p['record_id']
    p['handoff_validation'] = 'structural_and_output_checks_only; see_processing_status'
    p['traffic_unit'] = 'vehicles/day'
    if year >= AS_OF_YEAR and city != 'Amsterdam':
        issues.append('open_year_not_final_annual_average')
    for total in ['AADT', 'AAWT']:
        value = p.get(total)
        if value is not None and not 2 <= value <= 200000:
            issues.append(total + ':outside_reference_range_retained_if_other_primary_valid')
        for prefix in ['TR_', '2W_']:
            subset = p.get(prefix + total)
            if subset is not None and value is not None and subset > value:
                issues.append(prefix + total + ':component_exceeds_total_unverified')
    for column in TARGETS:
        value = p.get(column)
        if value is not None and (value < 0 or ('pct' in column and value > 100)):
            issues.append(column + ':outside_component_domain_unverified')
    for column in ['savg', 's85', 'TR_savg', 'TR_s85']:
        if p.get(column) is not None and p[column] < 0:
            issues.append(column + ':negative_speed_unverified')
    for name, value in p.items():
        if name.startswith('coverage_ratio') and value is not None and numeric(value) is not None and not 0 <= float(value) <= 1:
            issues.append(name + ':outside_0_1')
    p['handoff_review_flags'] = flags_join(*issues)
    return result, issues, changes


def feature_errors(feature):
    reasons = []
    try:
        geometry = shape(feature.get('geometry'))
        if geometry.is_empty or not geometry.is_valid:
            reasons.append('invalid_geometry:' + explain_validity(geometry))
        elif geometry.geom_type not in {'Point', 'LineString', 'MultiLineString'}:
            reasons.append('unsupported_geometry_type:' + geometry.geom_type)
        else:
            w,s,e,n = geometry.bounds
            if not (-180 <= w <= e <= 180 and -90 <= s <= n <= 90):
                reasons.append('outside_WGS84_bounds')
    except Exception as exc:
        reasons.append('unreadable_geometry:' + type(exc).__name__)
    p = feature.get('properties') or {}
    if not any(numeric(p.get(k)) is not None and 2 <= numeric(p[k]) <= 200000 for k in ['AADT', 'AAWT']):
        reasons.append('no_primary_metric_in_reference_range_2_200000')
    return reasons


def select_inputs(root, reruns):
    selected = []
    for city in CITIES.values():
        result = reruns.get(city.name, {})
        if result.get('status') != 'success':
            raise ValueError('18-city output has not successfully rerun: ' + city.name)
        for entry in result['exports']:
            path = root / entry['path']
            if sha256(path) != entry['sha256']:
                raise ValueError('Output changed after readback: ' + str(path))
            selected.append((path, city.name, city.country, 'mine'))
    for city, country in FRIEND_CITIES.items():
        paths = sorted((root / 'datasets' / country / city / 'treated').glob('*.geojson'))
        if not paths:
            raise ValueError('Missing friend city: ' + city)
        selected.extend((p, city, country, 'friend') for p in paths)
    seen = set()
    for path, city, _, _ in selected:
        match = re.fullmatch(re.escape(city) + r'_(?:AADT|AAWT|AADT_AAWT)_(\d{4})', path.stem)
        if not match:
            raise ValueError('Unexpected city-year filename: ' + str(path))
        key = city, int(match[1])
        if key in seen:
            raise ValueError('Multiple primary inputs for city/year: ' + repr(key))
        seen.add(key)
    return sorted(selected, key=lambda x: (x[1], x[0].name))


def rows_from_merged(path):
    with Path(path).open(encoding='utf-8') as stream:
        header = stream.readline()
        if '"FeatureCollection"' not in header:
            raise ValueError('Missing FeatureCollection header')
        for line in stream:
            if line.strip() == ']}':
                break
            yield json.loads(line.strip().removesuffix(','))


def write_csv(path, rows, columns=None):
    columns = columns or sorted(set().union(*(set(r) for r in rows)))
    with Path(path).open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def merge(root):
    root = Path(root).resolve()
    docs = root / 'docs/handoff_20261023'
    baseline = json.loads((docs / 'baseline.json').read_text(encoding='utf-8'))
    initial = {item['path']: item for item in baseline['files']}
    reruns = {x['city']:x for x in json.loads((docs / 'rerun_results.json').read_text(encoding='utf-8'))}
    inputs = select_inputs(root, reruns)
    destination = root / 'harmonized_traffic_data/traffic_data_35_cities.geojson'
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = destination.with_suffix('.geojson.part')
    manifests, exclusions, review, changes = [], [], [], []
    city_stats = defaultdict(Counter)
    metric_counts = Counter()
    field_types = defaultdict(Counter)
    observed_years = defaultdict(set)
    coverage = defaultdict(list)
    row_count = 0
    with temp.open('w', encoding='utf-8', newline='\n') as stream:
        stream.write('{"type":"FeatureCollection","crs":{"type":"name","properties":{"name":"urn:ogc:def:crs:EPSG::4326"}},"features":[\n')
        for path, city, country, owner in inputs:
            relative = path.relative_to(root).as_posix()
            digest = sha256(path)
            if owner == 'friend' and digest != initial[relative]['sha256']:
                raise ValueError('Friend source changed since baseline: ' + relative)
            data = json.loads(path.read_text(encoding='utf-8-sig'))
            crs = data.get('crs', {}).get('properties', {}).get('name')
            if crs and not any(code in crs for code in ['4326','CRS84']):
                raise ValueError('Unexpected source CRS: ' + str(crs))
            year = int(path.stem.rsplit('_',1)[1])
            seen, accepted, discarded = {}, 0, Counter()
            for index, feature in enumerate(data['features']):
                fingerprint = hashlib.sha256(json.dumps(feature, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
                normalized, issues, edits = normalize_feature(feature, city=city, country=country, year=year,
                    source_file=relative, checksum=digest, index=index, owner=owner,
                    input_version=baseline['head'] if owner == 'friend' else VERSION)
                p = normalized['properties']
                errors = feature_errors(normalized)
                if fingerprint in seen:
                    errors.append('exact_duplicate_whole_feature;first_index=' + str(seen[fingerprint]))
                else:
                    seen[fingerprint] = index
                audit = dict(record_id=p['record_id'], city=city, year=year, source_file=relative,
                             source_feature_index=index, source_sha256=digest)
                if errors:
                    reason = ';'.join(errors)
                    exclusions.append({**audit, 'reason': reason, 'original_feature': json.dumps(feature, ensure_ascii=False)})
                    discarded[reason] += 1
                    continue
                if issues:
                    review.append({**audit, 'reason': ';'.join(issues),
                                   'AADT': p.get('AADT'), 'AAWT': p.get('AAWT'),
                                   'TR_AADT': p.get('TR_AADT'), 'TR_AAWT': p.get('TR_AAWT')})
                if edits:
                    changes.append({**audit, 'changes': ';'.join(edits)})
                if row_count:
                    stream.write(',\n')
                stream.write(json.dumps(normalized, ensure_ascii=False, separators=(',', ':'), allow_nan=False))
                row_count += 1
                accepted += 1
                observed_years[city].add(year)
                stats = city_stats[city]
                stats['records'] += 1
                stats['missing_osmid'] += p['osmid'] is None
                stats['pending_osm'] += p.get('osm_match_status') == 'pending_snapshot_unavailable'
                stats['missing_station_id'] += p.get('station_id') is None
                stats['needs_record_review'] += bool(issues)
                stats['geometry_' + normalized['geometry']['type']] += 1
                for metric in TARGETS:
                    if p.get(metric) is not None:
                        metric_counts[(city,country,year,metric,p.get('actual_metric_' + metric,metric))] += 1
                for name,value in p.items():
                    field_types[name]['null' if value is None else type(value).__name__] += 1
                    if name.startswith(('coverage_ratio_', 'observed_days_')) and numeric(value) is not None:
                        coverage[(city,name)].append(float(value))
            manifests.append(dict(path=relative, sha256=digest, bytes=path.stat().st_size, city=city, country=country,
                year=year, owner=owner, input_records=len(data['features']), output_records=accepted,
                excluded_records=sum(discarded.values()), exclusions=dict(discarded)))
            print(city, year, len(data['features']), '->', accepted, flush=True)
        stream.write('\n]}\n')
    seen_ids, reread_counts = set(), Counter()
    for feature in rows_from_merged(temp):
        p = feature['properties']
        if feature_errors(feature):
            raise ValueError('Readback validation failed: ' + p['record_id'])
        if p['record_id'] in seen_ids:
            raise ValueError('Duplicate management record ID')
        seen_ids.add(p['record_id'])
        reread_counts[p['city']] += 1
    if set(reread_counts) != set(ALL_CITIES) or len(seen_ids) != row_count:
        raise ValueError('Final city scope/count failed readback')
    gis = gpd.read_file(temp, columns=['city','year','AADT','AAWT'])
    if len(gis) != row_count or gis.crs.to_epsg() != 4326 or not gis.geometry.is_valid.all():
        raise ValueError('GDAL readback failed')
    if sum(x['input_records'] for x in manifests) != row_count + len(exclusions):
        raise ValueError('Input/output rows do not reconcile')
    if destination.exists():
        import shutil
        backup = root / '_local_only/handoff_previous_merged' / (sha256(destination) + '.geojson')
        backup.parent.mkdir(parents=True, exist_ok=True)
        if not backup.exists():
            shutil.copy2(destination, backup)
    temp.replace(destination)
    manifest = dict(schema=VERSION, as_of_date='2026-10-23', initial_git_head=baseline['head'],
        cities=sorted(ALL_CITIES), city_count=len(city_stats), records=row_count, inputs=manifests,
        input_records=sum(x['input_records'] for x in manifests), excluded_records=len(exclusions),
        review_records=len(review), normalized_records=len(changes),
        output=destination.relative_to(root).as_posix(), output_sha256=sha256(destination),
        output_bytes=destination.stat().st_size, readback='streaming_JSON_and_GDAL_success',
        policy='concatenation; no summing across stations/years/cities; exact whole-feature dedup only; unknown anomalies retained')
    write_json(docs / 'merge_manifest.json', manifest)
    write_csv(docs / 'input_manifest.csv', [{k:v for k,v in row.items() if k != 'exclusions'} for row in manifests])
    write_csv(docs / 'excluded_records.csv', exclusions, ['record_id','city','year','source_file','source_feature_index','source_sha256','reason','original_feature'])
    write_csv(docs / 'review_records.csv', review, ['record_id','city','year','source_file','source_feature_index','source_sha256','reason','AADT','AAWT','TR_AADT','TR_AAWT'])
    write_csv(docs / 'normalized_records.csv', changes, ['record_id','city','year','source_file','source_feature_index','source_sha256','changes'])
    write_csv(docs / 'counts_city_year_metric.csv', [dict(city=k[0],country=k[1],year=k[2],metric=k[3],actual_metric=k[4],records=n) for k,n in sorted(metric_counts.items())])
    quality = []
    for city in sorted(city_stats):
        source_files = [x['path'] for x in manifests if x['city']==city]
        row = dict(city=city,country=ALL_CITIES[city],years=';'.join(map(str,sorted(observed_years[city]))),
            owner='friend' if city in FRIEND_CITIES else 'mine', files=len(source_files),
            source_document=f'datasets/{ALL_CITIES[city]}/{city}/{city}.md',
            metrics=';'.join(sorted({key[3] for key in metric_counts if key[0] == city})),
            processing_status=reruns.get(city,{}).get('processing_status','existing_treated_output_not_reprocessed'),
            limitations=LIMITATIONS[city], **city_stats[city])
        for (name,column),values in coverage.items():
            if name == city:
                row[column + '_min'] = min(values)
                row[column + '_max'] = max(values)
                row[column + '_known_rows'] = len(values)
        quality.append(row)
    write_csv(docs / 'city_quality.csv', quality)
    write_json(docs / 'field_types.json', {k:dict(v) for k,v in sorted(field_types.items())})
    print(json.dumps({k:manifest[k] for k in ['city_count','records','excluded_records','output_bytes','output_sha256']}))
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    try:
        merge(root)
    except Exception as exc:
        write_json(root / 'docs/handoff_20261023/merge_failure.json',
                   dict(status='failed_no_release_promoted', error=str(exc)))
        raise


if __name__ == '__main__':
    main()
