"""Chọn đoạn đường và lập danh sách máy nên dời cho F2 (MI-3.1)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from scipy.spatial import cKDTree

from pipeline.utils.fingerprint import file_fingerprint

from . import placement
from .context_features import TO_METRES
from .network import write_json


SITE_GAP_M = 2000
EXISTING_GAP_M = 200
MAX_RELOCATION_M = 2000
MIN_LENGTH_M = 100
DENSITY_RADIUS_M = 1000
STATION_ROAD_MATCH_M = 50
SAVE_PER_TIER = 100
D1_FEATURES = ['dist_center_km', 'pop_density_1km', 'poi_500m']
FEATURES = ['betweenness_pct', 'osm_lanes', 'osm_maxspeed', 'mat_do_duong_1km', *D1_FEATURES]
SCORES = ['khoang_trong_dac_trung', 'khoang_trong_dia_ly', 'bat_dinh']
REASONS = {
    SCORES[0]: 'Đặc trưng đường còn ít máy đại diện',
    SCORES[1]: 'Xa máy đáng tin hiện có',
    SCORES[2]: 'Khoảng dự báo lưu lượng rộng',
}
CANDIDATE_COLUMNS = ['city', 'edge_id', 'tang', 'osm_type', 'length_m', 'lon', 'lat', *SCORES,
                     'diem', 'hang', 'ly_do', 'data_version', 'geometry']
RELOCATE_COLUMNS = ['city', 'location_id', 'year', 'tang', 'lon', 'lat', 'muc_tin_cay',
                    'can_kiem_tra', 'so_may_khac_cung_tang_1km', 'ly_do', 'edge_id_goi_y',
                    'dist_goi_y_km', 'data_version']


def xy(frame: pd.DataFrame) -> np.ndarray:
    return np.column_stack(TO_METRES.transform(frame.lon.to_numpy(), frame.lat.to_numpy()))


def tags(values: pd.Series) -> pd.Series:
    return values.astype('string').str.strip().str.lower()


def require_file(path: Path) -> None:
    if not path.is_file():
        raise placement.MissingInputs(f'Missing input: {path}')


def check_version(frame: pd.DataFrame, version: str, source: str) -> None:
    if frame.empty or frame.data_version.isna().any() or set(frame.data_version) != {version}:
        raise ValueError(f'{source}: data_version must match the traffic input')


def road_density(points: np.ndarray, lines: np.ndarray) -> np.ndarray:
    """Tổng km đường trong vòng 1 km chia cho diện tích vòng (km²)."""
    tree = shapely.STRtree(lines)
    bounds = shapely.bounds(lines)
    lengths = shapely.length(lines)
    totals = np.zeros(len(points))
    # Cạnh có cả hộp bao trong đường tròn nội tiếp có thể cộng nguyên chiều dài.
    inside_radius_squared = (DENSITY_RADIUS_M * np.cos(np.pi / 64)) ** 2
    for start in range(0, len(points), 128):
        batch = points[start:start + 128]
        rings = shapely.buffer(shapely.points(batch), DENSITY_RADIUS_M, quad_segs=16)
        point_index, line_index = tree.query(rings)
        if not len(line_index):
            continue
        boxes = bounds[line_index]
        centres = batch[point_index]
        corners = np.maximum(np.abs(boxes[:, :2] - centres), np.abs(boxes[:, 2:] - centres))
        boundary = (corners ** 2).sum(axis=1) > inside_radius_squared
        contributions = lengths[line_index].copy()
        shapely.prepare(rings)
        near_boundary = np.flatnonzero(boundary)
        intersects = shapely.intersects(rings[point_index[near_boundary]], lines[line_index[near_boundary]])
        contributions[near_boundary[~intersects]] = 0.0
        overlap = near_boundary[intersects]
        covered = shapely.covers(rings[point_index[overlap]], lines[line_index[overlap]])
        clipped = overlap[~covered]
        contributions[clipped] = shapely.length(shapely.intersection(
            lines[line_index[clipped]], rings[point_index[clipped]],
        ))
        totals[start:start + len(batch)] = np.bincount(point_index, weights=contributions, minlength=len(batch))
    return totals / (1000 * np.pi)


def station_betweenness(roads: gpd.GeoDataFrame, stations: pd.DataFrame, coords: np.ndarray) -> np.ndarray:
    out = np.full(len(stations), np.nan)
    tier_values = stations.tang.to_numpy()
    for tier in placement.TIERS:
        indices = np.flatnonzero(tier_values == tier)
        edges = roads.loc[roads.tang.eq(tier)]
        if not len(indices) or edges.empty:
            continue
        tree = shapely.STRtree(edges.geometry.to_numpy())
        point, line = tree.query_nearest(shapely.points(coords[indices]), max_distance=STATION_ROAD_MATCH_M)
        # Các hướng của cùng đoạn có thể cùng gần nhất. Lấy trung bình thứ hạng của chúng.
        means = pd.Series(edges.betweenness_pct.to_numpy()[line], index=indices[point]).groupby(level=0).mean()
        out[means.index.to_numpy(dtype=int)] = means.to_numpy()
    return out


def gap_scores(candidates: pd.DataFrame, stations: pd.DataFrame, points: np.ndarray,
               station_points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Khoảng cách đến máy đáng tin gần nhất trong hai không gian."""
    baseline = stations[FEATURES].astype(float)
    baseline = baseline.fillna(baseline.median())
    deviation = baseline.std(ddof=0)
    usable = deviation.index[deviation.gt(0) & np.isfinite(deviation)]
    if usable.empty:
        raise ValueError('Trusted stations have no varying geographic features for F2')
    mean = baseline[usable].mean()
    station_vectors = ((baseline[usable] - mean) / deviation[usable]).to_numpy()
    candidate_values = candidates[usable].astype(float).fillna(baseline[usable].median())
    edge_vectors = ((candidate_values - mean) / deviation[usable]).to_numpy()

    feature_gap, geographic_gap = np.empty(len(candidates)), np.empty(len(candidates))
    for tier in placement.TIERS:
        in_tier = candidates.tang.eq(tier).to_numpy()
        if not in_tier.any():
            continue
        base = stations.tang.eq(tier).to_numpy()
        if not base.any():
            base = np.ones(len(stations), dtype=bool)
        feature_gap[in_tier] = cKDTree(station_vectors[base]).query(edge_vectors[in_tier])[0]
        geographic_gap[in_tier] = cKDTree(station_points[base]).query(points[in_tier])[0]
    return feature_gap, geographic_gap


def interval_width(edges: pd.DataFrame, path: Path | None, version: str) -> tuple[np.ndarray, dict]:
    if path is None or not path.is_file():
        return np.full(len(edges), np.nan), {'f1_city_available': False, 'candidate_cqr': 0}
    f1 = pd.read_parquet(path, columns=['edge_id', 'osm_type', 'q10', 'q90', 'trong_pham_vi',
                                        'data_version', 'model_version'])
    check_version(f1, version, str(path))
    if f1.edge_id.isna().any() or f1.edge_id.duplicated().any():
        raise ValueError(f'{path}: F1 requires a unique edge_id per row')
    aligned = f1.set_index('edge_id').reindex(edges.edge_id)
    has_edge = edges.edge_id.isin(f1.edge_id).to_numpy()
    same_type = tags(edges.osm_type).reset_index(drop=True).eq(tags(aligned.osm_type).reset_index(drop=True))
    same_type = same_type.fillna(False).to_numpy(dtype=bool)
    q10 = aligned.q10.to_numpy(dtype=float, na_value=np.nan)
    q90 = aligned.q90.to_numpy(dtype=float, na_value=np.nan)
    width = q90 - q10
    valid = has_edge & same_type & aligned.trong_pham_vi.eq(True).to_numpy(dtype=bool, na_value=False)
    valid &= np.isfinite(width) & (width >= 0) & (q10 >= 0)
    return np.where(valid, width, np.nan), {
        'f1_city_available': True, 'f1_sha256': file_fingerprint(path, 64),
        'f1_model_versions': sorted(f1.model_version.dropna().astype(str).unique()),
        'candidate_cqr': int(valid.sum()), 'candidate_without_f1_key': int((~has_edge).sum()),
        'candidate_f1_type_mismatch': int((has_edge & ~same_type).sum()),
    }


def select_sites(by_score: pd.DataFrame, points: np.ndarray, quotas: dict[str, int]) -> list[int]:
    """Tham lam theo điểm, giữ ngân sách từng tầng và khoảng cách toàn thành phố."""
    selected = []
    remaining = quotas.copy()
    total = sum(remaining.values())
    for pos, tier in enumerate(by_score.tang):
        if len(selected) == total:
            break
        if remaining[tier] == 0:
            continue
        if selected and np.any(((points[selected] - points[pos]) ** 2).sum(axis=1) < SITE_GAP_M ** 2):
            continue
        remaining[tier] -= 1
        selected.append(pos)
    return selected


def relocate(stations: pd.DataFrame, trusted: pd.DataFrame, selected: gpd.GeoDataFrame,
             version: str) -> pd.DataFrame:
    all_points, reference = xy(stations), xy(trusted)
    neighbours = np.zeros(len(stations), dtype=int)
    for tier in placement.TIERS:
        group = np.flatnonzero(stations.tang.eq(tier).to_numpy())
        reference_group = trusted.tang.eq(tier).to_numpy()
        if len(group) and reference_group.any():
            counts = cKDTree(reference[reference_group]).query_ball_point(
                all_points[group], 1000, return_length=True,
            )
            is_reference = stations.iloc[group].location_id.isin(trusted.loc[reference_group, 'location_id'])
            neighbours[group] = counts - is_reference.to_numpy(dtype=int)

    review = stations.can_kiem_tra.fillna(False).to_numpy(dtype=bool)
    dense = neighbours >= 3
    keep = review | dense
    result = stations.loc[keep, ['city', 'location_id', 'year', 'tang', 'lon', 'lat', 'muc_tin_cay']].copy()
    result['can_kiem_tra'] = review[keep]
    result['so_may_khac_cung_tang_1km'] = neighbours[keep]
    result['ly_do'] = np.select([review[keep] & dense[keep], review[keep]],
                               ['F5 cần kiểm tra và dồn cụm cùng tầng', 'F5 cần kiểm tra'],
                               default='Có ít nhất 3 máy đáng tin khác cùng tầng trong 1 km')
    result['edge_id_goi_y'] = pd.NA
    result['dist_goi_y_km'] = np.nan
    no_target = pd.Series(True, index=result.index)
    if len(result) and len(selected):
        ordered_sites = selected.sort_values('edge_id')
        distances, indices = cKDTree(xy(ordered_sites)).query(all_points[keep])
        no_target = pd.Series(distances > MAX_RELOCATION_M, index=result.index)
        eligible = result.loc[~no_target, ['location_id']].assign(
            edge_id_goi_y=ordered_sites.edge_id.to_numpy()[indices[~no_target]],
            dist_goi_y_km=distances[~no_target] / 1000,
        )
        assigned = eligible.sort_values(['dist_goi_y_km', 'location_id']).drop_duplicates('edge_id_goi_y')
        result.loc[assigned.index, ['edge_id_goi_y', 'dist_goi_y_km']] = assigned[
            ['edge_id_goi_y', 'dist_goi_y_km']
        ]
        occupied = ~no_target & result.edge_id_goi_y.isna()
        result.loc[occupied, 'ly_do'] += '. Đoạn gần nhất đã được gợi ý cho máy khác'
    result.loc[no_target, 'ly_do'] += '. Không có đoạn đã chọn trong 2 km'
    result['data_version'] = version
    return result[RELOCATE_COLUMNS].sort_values('location_id')


def city_stations(traffic: pd.DataFrame, review: pd.DataFrame, context: pd.DataFrame,
                  trusted: pd.DataFrame, city: str, year: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    observed = review.loc[review.city.eq(city) & review.year.eq(year)].copy()
    observed = observed.loc[observed.lon.between(-180, 180) & observed.lat.between(-90, 90)].reset_index(drop=True)
    observed['tang'] = tags(observed.osm_type).map(placement.TIER_BY_TAG).astype(object).where(lambda s: s.notna(), None)
    if observed.empty or observed.location_id.duplicated().any():
        raise ValueError(f'{city}: F5 needs uniquely identified current stations with coordinates')
    anchors = trusted.loc[trusted.city.eq(city), ['location_id', 'tang']].copy()
    anchors['location_id'] = anchors.location_id.astype('string')
    anchors = anchors.merge(observed[['location_id', 'lon', 'lat']], on='location_id', how='left', validate='one_to_one')
    if anchors.empty or anchors[['lon', 'lat']].isna().any().any():
        raise placement.MissingInputs(f'{city}: missing positions of trusted stations')
    attributes = traffic.loc[traffic.city.eq(city) & traffic.year.eq(year) & traffic.metric_type.eq('AADT')
                             & traffic.ml_label_ok.fillna(False)]
    attributes = attributes.groupby('location_id')[['osm_lanes', 'osm_maxspeed']].median()
    attributes.index = attributes.index.astype('string')
    anchors = anchors.join(attributes, on='location_id')
    d1 = context.loc[context.city.eq(city), ['location_id', *D1_FEATURES]]
    anchors = anchors.merge(d1, on='location_id', how='left', validate='one_to_one')
    return observed, anchors


def build_city(city: str, n0: Path, edge_context: Path, expected_sha: str, observed: pd.DataFrame,
               trusted: pd.DataFrame, quotas: dict[str, int], f1: Path | None,
               version: str) -> tuple[gpd.GeoDataFrame, pd.DataFrame, dict]:
    require_file(n0)
    require_file(edge_context)
    if file_fingerprint(n0, 64) != expected_sha:
        raise ValueError(f'{city}: N0 does not match the edge_context source checksum')
    roads = gpd.read_parquet(n0, columns=['edge_id', 'u', 'v', 'osm_type', 'length_m',
                                         'lanes', 'maxspeed', 'betweenness_pct', 'geometry'])
    if roads.crs is None or roads.crs.to_epsg() != 4326:
        raise ValueError(f'{city}: N0 must use EPSG:4326 line geometries')
    d1 = pd.read_parquet(edge_context, columns=['city', 'edge_id', 'lon', 'lat', *D1_FEATURES, 'data_version'])
    check_version(d1, version, str(edge_context))
    if not d1.city.eq(city).all() or not roads.edge_id.is_unique or not d1.edge_id.is_unique or set(roads.edge_id) != set(d1.edge_id):
        raise ValueError(f'{city}: edge_context must contain the same unique edge_id values as N0')

    roads = roads.sort_values('edge_id').reset_index(drop=True)
    roads['tang'] = tags(roads.osm_type).map(placement.TIER_BY_TAG)
    projected = roads.to_crs(3035)
    eligible = roads.tang.notna() & roads.length_m.ge(MIN_LENGTH_M) & ~tags(roads.osm_type).str.endswith('_link').fillna(False)
    candidates = roads.loc[eligible].merge(d1.drop(columns='data_version'), on='edge_id', validate='one_to_one')
    existing_dist = cKDTree(xy(observed)).query(xy(candidates))[0]
    candidates = candidates.loc[existing_dist >= EXISTING_GAP_M].reset_index(drop=True)
    if candidates.empty:
        raise placement.MissingInputs(f'{city}: no eligible N0 edges')
    points, trusted_points = xy(candidates), xy(trusted)
    u, v = projected.u.to_numpy(), projected.v.to_numpy()
    distinct = ~pd.DataFrame({'u': np.minimum(u, v), 'v': np.maximum(u, v)}).duplicated().to_numpy()
    lines = projected.geometry.to_numpy()[distinct]
    candidates = candidates.rename(columns={'lanes': 'osm_lanes', 'maxspeed': 'osm_maxspeed'})
    candidates['mat_do_duong_1km'] = road_density(points, lines)
    trusted = trusted.assign(mat_do_duong_1km=road_density(trusted_points, lines),
                             betweenness_pct=station_betweenness(projected, trusted, trusted_points))
    features, geography = gap_scores(candidates, trusted, points, trusted_points)
    uncertainty, cqr = interval_width(candidates, f1, version)
    for name, values in zip(SCORES, (features, geography, uncertainty)):
        candidates[name] = pd.Series(values).rank(method='average', pct=True)
    candidates['diem'] = candidates[SCORES].mean(axis=1)
    candidates['ly_do'] = candidates[SCORES].idxmax(axis=1).map(REASONS)
    candidates['data_version'] = version

    ranked = candidates.sort_values(['diem', 'edge_id'], ascending=[False, True]).reset_index(drop=True)
    picked = select_sites(ranked, xy(ranked), quotas)
    chosen = ranked.iloc[picked]
    remainder = ranked.drop(index=picked).groupby('tang', sort=False).head(SAVE_PER_TIER)
    saved = gpd.GeoDataFrame(pd.concat([chosen, remainder], ignore_index=True), geometry='geometry', crs=4326)
    saved['hang'] = np.arange(1, len(saved) + 1)
    moves = relocate(observed, trusted, chosen, version)
    assigned = chosen.groupby('tang').size().reindex(quotas, fill_value=0)
    summary = dict(city=city, candidates_scored=len(ranked), candidates_saved=len(saved), sites_selected=len(chosen),
                   stations_to_review=len(moves), stations_to_move=int(moves.edge_id_goi_y.notna().sum()),
                   network_sha256=expected_sha,
                   saved_cqr=int(saved.bat_dinh.notna().sum()), selected_cqr=int(chosen.bat_dinh.notna().sum()),
                   budget_by_tier=quotas, selected_by_tier={tier: int(assigned[tier]) for tier in quotas},
                   unfilled_by_tier={tier: quotas[tier] - int(assigned[tier]) for tier in quotas}, **cqr)
    return saved[CANDIDATE_COLUMNS], moves, summary


def build(args: argparse.Namespace) -> dict:
    provenance = args.edge_context / 'sources.json'
    for path in (args.input, args.allocation, args.station_context, args.station_review, provenance):
        require_file(path)
    version = file_fingerprint(args.input)
    edge_sources = json.loads(provenance.read_text(encoding='utf-8'))
    if edge_sources['data_version'] != version:
        raise ValueError('edge_context manifest data_version does not match the traffic input')
    network_hashes = {row['city']: row['network_sha256'] for row in edge_sources['by_city']}
    allocation = pd.read_csv(args.allocation)
    d1_stations = pd.read_parquet(args.station_context, columns=['city', 'location_id', *D1_FEATURES, 'data_version'])
    review = pd.read_parquet(args.station_review, columns=placement.STATION_KEY + [
        'lon', 'lat', 'osm_type', 'muc_tin_cay', 'can_kiem_tra', 'data_version',
    ])
    for frame, label in ((allocation, 'allocation'), (d1_stations, 'station_context'), (review, 'F5')):
        check_version(frame, version, label)
    for frame in (d1_stations, review):
        frame['location_id'] = frame.location_id.astype('string')

    traffic = pd.read_parquet(args.input, columns=placement.TRAFFIC_COLUMNS + ['osm_lanes', 'osm_maxspeed'],
                              filters=[('city', 'in', list(placement.CITIES))])
    current, years = placement.latest_station_aadt(traffic)
    trusted, _ = placement.apply_f5(current, args.station_review, version)
    tables, moves, summaries = [], [], []
    for city in placement.CITIES:
        budget = allocation.loc[allocation.city.eq(city)].set_index('tang').n_nen_them
        if not budget.index.is_unique or set(budget.index) != set(placement.TIERS) or not ((budget >= 0) & (budget % 1 == 0)).all():
            raise ValueError(f'{city}: allocation must contain one nonnegative integer budget for each tier')
        quotas = {tier: int(budget[tier]) for tier in placement.TIERS}
        if city not in network_hashes or city not in years:
            raise placement.MissingInputs(f'Missing N0 provenance or latest AADT year for {city}')
        observed, anchors = city_stations(traffic, review, d1_stations, trusted, city, int(years[city]))
        tag = city.casefold()
        print(f'F2 {city}: scoring N0 candidates against {len(anchors)} trusted stations', flush=True)
        table, relocation, summary = build_city(
            city, args.network / f'{tag}_edges.parquet', args.edge_context / f'{tag}.parquet',
            network_hashes[city], observed, anchors, quotas, args.f1 / f'{tag}.parquet' if args.f1 else None, version,
        )
        tables.append(table)
        moves.append(relocation)
        summaries.append(summary)
        print(f'F2 {city}: {summary["sites_selected"]}/{sum(quotas.values())} sites, '
              f'{summary["stations_to_move"]}/{len(relocation)} reviewed stations with a relocation target', flush=True)

    artifact = gpd.GeoDataFrame(pd.concat(tables, ignore_index=True), geometry='geometry', crs=4326)
    relocate_table = pd.concat(moves, ignore_index=True)
    result = {'data_version': version, 'minimum_spacing_m': SITE_GAP_M,
              'maximum_relocation_distance_m': MAX_RELOCATION_M, 'reserve_per_tier': SAVE_PER_TIER,
              'by_city': summaries}
    args.output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output, prefix='.placement-') as directory:
        temp = Path(directory)
        artifact.to_parquet(temp / 'candidates.parquet', index=False)
        relocate_table.to_csv(temp / 'relocate.csv', index=False, lineterminator='\n')
        write_json(temp / 'candidates_summary.json', result)
        for name in ('candidates.parquet', 'relocate.csv', 'candidates_summary.json'):
            (temp / name).replace(args.output / name)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Score and select F2 candidate road segments offline.')
    for name in ('input', 'network', 'allocation', 'station-context', 'edge-context', 'station-review', 'output'):
        parser.add_argument(f'--{name}', type=Path, required=True)
    parser.add_argument('--f1', type=Path, help='Directory containing optional F1 per-city Parquet tables')
    try:
        build(parser.parse_args(argv))
    except placement.MissingInputs as err:
        print(err)
        return 10
    except (OSError, ValueError, KeyError, shapely.GEOSException) as err:
        print(f'F2 placement failed. {err}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
