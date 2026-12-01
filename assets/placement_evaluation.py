"""Đánh giá ngoại tuyến bốn cách chọn vị trí đặt máy theo PREREG_F2 (MI-3.2)."""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from scipy.spatial import cKDTree
from threadpoolctl import threadpool_limits

from src.team6 import chia_de, co_cau

from . import placement, placement_candidates as f2, train_traffic_model as model


CITIES = ('Madrid', 'London', 'Rennes')
METHODS = ('f2', 'ngau_nhien', 'duong_lon_truoc', 'trai_deu_dia_ly')
SAME_COUNT = 'cung_so_may'
SEEDS = range(42, 52)
K = placement.DEFAULT_BUDGET
PRIMARY = 'mae_log10_co_trong_so'
SECONDARY = 'sai_so_aadt_binh_quan_km'
DIFFERENCE = 'chenh_mae_ngau_nhien_tru_f2'
TIERS = tuple(placement.TIERS)
INPUT_COLUMNS = list(dict.fromkeys([*placement.TRAFFIC_COLUMNS, *model.FEATURES, 'osmid', 'data_kind']))
OUTPUT_COLUMNS = ['chuc_nang', 'loai_dong', 'city', 'year', 'seed', 'phuong_phap', 'thuoc_do', 'gia_tri',
                  'k', 'so_may_hien_co', 'so_ung_vien', 'so_may_chon', 'so_may_danh_gia',
                  'ty_le_km_tham_chieu', 'so_luot_hop_le', 'do_lech_chuan', 'ci_95_duoi', 'ci_95_tren',
                  'ket_luan', 'ly_do', 'so_nhom_loai', 'che_do_f5', 'che_do_cqr', 'ngay_n0',
                  'sha256_n0', 'sha256_d1', 'sha256_f5', 'sha256_km', 'data_version']


def latest_stations(traffic: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Gộp đúng một nhãn mỗi trạm, ghi số nhóm trùng chiều hoặc lẫn phạm vi."""
    usable = traffic.loc[
        traffic[placement.STATION_KEY].notna().all(axis=1)
        & traffic.metric_type.eq('AADT') & traffic.ml_label_ok.fillna(False)
        & ~traffic.data_kind.isin(['modelled', 'provider_estimated'])
        & np.isfinite(traffic.value) & traffic.value.gt(0)
        & (traffic.months_covered.isna() | traffic.months_covered.ge(9))
        & traffic.lon.between(-180, 180) & traffic.lat.between(-90, 90)
    ].copy()
    years = usable.groupby('city').year.max()
    usable = usable.loc[usable.year.eq(usable.city.map(years))].copy()
    usable['location_id'] = usable.location_id.astype('string')
    usable['osm_type'] = f2.tags(usable.osm_type)
    usable['tang'] = usable.osm_type.map(placement.TIER_BY_TAG)
    usable['direction'] = usable.direction.astype('string').fillna('unknown')
    usable['has_total'] = usable.direction.isin(['both', 'unknown'])

    key = placement.STATION_KEY
    groups = usable.groupby(key)
    size = groups.value.transform('size')
    invalid = size.gt(1) & (
        groups.direction.transform('nunique').ne(size) | groups.has_total.transform('any')
        | groups.flow_scope.transform('nunique', dropna=False).ne(1)
        | groups.tang.transform('nunique', dropna=False).ne(1)
    )
    invalid_counts = usable.loc[invalid, key].drop_duplicates().groupby('city').size()
    clean = usable.loc[~invalid & usable.tang.notna()].sort_values([*key, 'direction'], kind='stable')
    grouped = clean.groupby(key, sort=False)
    out = clean.drop_duplicates(key).set_index(key).drop(columns='has_total')
    out['aadt'] = grouped.value.sum()
    multiple = out.index[grouped.size().gt(1)]
    out.loc[multiple, 'direction'] = 'cong_' + grouped.direction.agg('+'.join).loc[multiple]
    return out.reset_index(), invalid_counts


def attach_network(stations: pd.DataFrame, path: Path) -> tuple[pd.DataFrame, dict]:
    roads = gpd.read_parquet(path, columns=['edge_id', 'u', 'v', 'osm_type', 'length_m',
                                           'betweenness_pct', 'geometry', 'network_date'])
    if roads.empty or roads.crs is None or roads.crs.to_epsg() != 4326 or not roads.edge_id.is_unique:
        raise ValueError(f'{path}: expected unique N0 edges in EPSG:4326')
    roads = roads.sort_values('edge_id').to_crs(3035)
    roads['tang'] = f2.tags(roads.osm_type).map(placement.TIER_BY_TAG)
    points = f2.xy(stations)
    snapped = np.full(len(stations), -1)
    for tier in TIERS:
        point_indices = np.flatnonzero(stations.tang.eq(tier).to_numpy())
        line_indices = np.flatnonzero(roads.tang.eq(tier).to_numpy())
        if len(point_indices) and len(line_indices):
            tree = shapely.STRtree(roads.geometry.to_numpy()[line_indices])
            point, line = tree.query_nearest(shapely.points(points[point_indices]), all_matches=True)
            order = np.lexsort((line, point))
            _, first = np.unique(point[order], return_index=True)
            pick = order[first]
            snapped[point_indices[point[pick]]] = line_indices[line[pick]]

    matched = roads.iloc[snapped].reset_index(drop=True)
    stations = stations.assign(
        betweenness_pct=matched.betweenness_pct.where(snapped >= 0).to_numpy(),
        candidate_edge=(matched.length_m.ge(f2.MIN_LENGTH_M)
                        & ~f2.tags(matched.osm_type).str.endswith('_link').fillna(False)
                        & (snapped >= 0)).to_numpy(dtype=bool),
    )
    u, v = roads.u.to_numpy(), roads.v.to_numpy()
    distinct = ~pd.DataFrame({'u': np.minimum(u, v), 'v': np.maximum(u, v)}).duplicated().to_numpy()
    stations['mat_do_duong_1km'] = f2.road_density(points, roads.geometry.to_numpy()[distinct])
    return stations, {'sha256_n0': f2.file_fingerprint(path, 64),
                      'ngay_n0': '|'.join(sorted(roads.network_date.dropna().astype(str).unique()))}


def attach_review(stations: pd.DataFrame, review: pd.DataFrame | None) -> tuple[pd.DataFrame, str]:
    key = placement.STATION_KEY
    if review is None:
        return stations.assign(trusted=True), 'toan_bo'
    city, year = stations.city.iat[0], stations.year.iat[0]
    labels = review.loc[review.city.eq(city) & review.year.eq(year), key + ['muc_tin_cay']]
    if labels.empty:
        return stations.assign(trusted=True), 'toan_bo'
    result = stations.merge(labels, on=key, how='left', validate='one_to_one')
    return result.assign(trusted=result.muc_tin_cay.isin(placement.TRUSTED)), 'f5'


@dataclass(frozen=True)
class CityData:
    stations: pd.DataFrame
    points: np.ndarray
    groups: np.ndarray
    road_km: pd.Series
    tier_km: pd.Series
    metadata: dict


@dataclass(frozen=True)
class Split:
    current: np.ndarray
    pool: np.ndarray
    test: np.ndarray


def spatial_split(city: CityData, seed: int) -> Split:
    folds = chia_de.gan_fold(city.groups, seed=seed)
    order = np.random.default_rng(seed).permutation(5)
    current = np.flatnonzero(np.isin(folds, order[:2]) & city.stations.trusted.to_numpy())
    pool = np.flatnonzero(np.isin(folds, order[2:4]) & city.stations.candidate_edge.to_numpy())
    if len(current) and len(pool):
        distance = cKDTree(city.points[current]).query(city.points[pool])[0]
        pool = pool[distance >= f2.EXISTING_GAP_M]
    return Split(current, pool, np.flatnonzero(folds == order[4]))


def tier_quotas(current: pd.DataFrame, pool: pd.DataFrame, km: pd.Series, pooled_sd: pd.Series) -> dict:
    grouped = current.groupby('tang').aadt
    counts = grouped.size().reindex(TIERS, fill_value=0).to_numpy(dtype=int)
    local_sd = grouped.std().reindex(TIERS)
    sd = local_sd.where(counts >= 10, pooled_sd.reindex(TIERS)).fillna(0).to_numpy()
    capacity = pool.tang.value_counts().reindex(TIERS, fill_value=0).to_numpy()
    weights = (km.to_numpy() / km.sum() * sd) ** 2
    added = np.zeros(len(TIERS), dtype=int)
    for _ in range(K):
        available = np.flatnonzero((added < capacity) & km.gt(0).to_numpy())
        if not len(available):
            break
        n = counts + added
        low = available[n[available] < 2]
        if len(low):
            pick = min(low, key=lambda i: (n[i], -weights[i], i))
        else:
            pick = max(available, key=lambda i: weights[i] / float(n[i]) / (n[i] + 1))
        added[pick] += 1
    return dict(zip(TIERS, added.tolist()))


def spread(current: np.ndarray, pool: np.ndarray, points: np.ndarray, budget: int) -> np.ndarray:
    if not len(current) or not len(pool):
        return np.array([], dtype=int)
    coords = points[pool]
    nearest = cKDTree(points[current]).query(coords)[0]
    picked = []
    for _ in range(min(budget, len(pool))):
        best = nearest.argmax()  # pool đã sắp theo location_id.
        picked.append(best)
        nearest = np.minimum(nearest, np.linalg.norm(coords - coords[best], axis=1))
        nearest[best] = -np.inf
    return pool[picked]


def pick_sites(city: CityData, split: Split, pooled_sd: pd.Series, seed: int,
               *, same_count: bool = False) -> dict[str, np.ndarray]:
    current, pool = city.stations.iloc[split.current], city.stations.iloc[split.pool]
    f2_positions = np.array([], dtype=int)
    if len(current) and len(pool):
        # Chỉ current đi vào tính SD và chuẩn hoá. Pool chỉ cung cấp đặc trưng vị trí.
        quotas = tier_quotas(current, pool, city.tier_km, pooled_sd)
        feature, geo = f2.gap_scores(pool, current, city.points[split.pool], city.points[split.current])
        scores = (pd.Series(feature, index=pool.index).rank(pct=True) + pd.Series(geo, index=pool.index).rank(pct=True)) / 2
        ranked = pool.assign(diem=scores).sort_values(['diem', 'location_id'], ascending=[False, True])
        order = ranked.index.to_numpy()
        f2_positions = order[f2.select_sites(ranked, city.points[order], quotas)]
    budget = len(f2_positions) if same_count else K
    random = np.random.default_rng(np.random.SeedSequence([seed, 1])).choice(
        split.pool, min(budget, len(pool)), replace=False,
    )
    road_first = pool.sort_values('tang', key=lambda col: col.map(dict(zip(TIERS, range(len(TIERS))))),
                                 kind='stable').index.to_numpy()[:budget]
    return {'f2': f2_positions, 'ngau_nhien': random, 'duong_lon_truoc': road_first,
            'trai_deu_dia_ly': spread(split.current, split.pool, city.points, budget)}


def fit_mae(stations: pd.DataFrame, train: np.ndarray, test: np.ndarray, weights: np.ndarray) -> float:
    evaluation = model.make_pipeline(seed=42)
    x = stations[model.FEATURES].copy()
    x['osm_oneway_implied'] = x.osm_oneway_implied.map({True: 'yes', False: 'no'})
    x[model.CATEGORICAL] = x[model.CATEGORICAL].astype('string').fillna('Unknown').astype(object)
    x[model.NUMERIC] = x[model.NUMERIC].astype(float)
    y = np.log10(stations.aadt.to_numpy(dtype=float))
    evaluation.fit(x.iloc[train], y[train])
    return co_cau.mae_co_trong_so(y[test], evaluation.predict(x.iloc[test]), weights)


def estimate_flow(stations: pd.DataFrame, train: np.ndarray, km: pd.Series) -> tuple[float, float, str]:
    reference = stations.groupby('tang').aadt.mean().reindex(TIERS)
    present = reference.notna() & km.gt(0)
    coverage = km[present].sum() / km.sum()
    if not present.any():
        return np.nan, coverage, 'khong_co_tang_tham_chieu'
    local = stations.iloc[train].groupby('tang').aadt.mean().reindex(TIERS)
    missing = local[present & local.isna()].index.to_list()
    if missing:
        return np.nan, coverage, 'thieu_tang=' + '|'.join(missing)
    error = np.average(local[present] - reference[present], weights=km[present])
    return abs(float(error)), coverage, ''


def score_split(city: CityData, split: Split, seed: int, pooled_sd: pd.Series,
                *, same_count: bool = False) -> list[dict]:
    choices = pick_sites(city, split, pooled_sd, seed, same_count=same_count)
    budget = len(choices['f2']) if same_count else K
    stations = city.stations
    test_types = stations.iloc[split.test].osm_type
    weights = co_cau.gan_trong_so(test_types, co_cau.trong_so_theo_loai(test_types, co_cau.ty_le_mang(city.road_km)))
    rows = []
    for method, picks in choices.items():
        run = dict(city.metadata, chuc_nang='F2', loai_dong='luot', seed=seed, k=budget,
                   phuong_phap=method, so_may_chon=len(picks), so_may_hien_co=len(split.current),
                   so_ung_vien=len(split.pool), so_may_danh_gia=len(split.test))
        reason = ''
        if not len(split.current):
            reason = 'khong_co_may_hien_co'
        elif budget == 0:
            reason = 'f2_khong_chon_duoc_may'
        elif len(picks) != budget:
            reason = 'thieu_ung_vien' if len(split.pool) < budget else 'gioi_han_tang_hoac_2km'
        elif not weights.sum() > 0:
            reason = 'khong_co_trong_so_danh_gia'
        if reason:
            rows.extend(dict(run, thuoc_do=metric, gia_tri=np.nan, ket_luan='khong_hop_le', ly_do=reason)
                        for metric in (PRIMARY, SECONDARY))
            continue
        train = np.sort(np.concatenate([split.current, picks]))
        rows.append(dict(run, thuoc_do=PRIMARY, gia_tri=fit_mae(stations, train, split.test, weights), ket_luan='hop_le'))
        error, coverage, reason = estimate_flow(stations, train, city.tier_km)
        rows.append(dict(run, thuoc_do=SECONDARY, gia_tri=error, ty_le_km_tham_chieu=coverage,
                         ket_luan='thieu_du_lieu' if reason else 'hop_le', ly_do=reason))
    return rows


def summarize(runs: pd.DataFrame, version: str, *, same_count: bool = False) -> tuple[pd.DataFrame, pd.DataFrame]:
    common = dict(chuc_nang='F2', phuong_phap='f2_so_voi_ngau_nhien', thuoc_do=DIFFERENCE,
                  k=K, che_do_cqr='hai_diem_khoang_trong', data_version=version)
    primary = runs.loc[runs.thuoc_do.eq(PRIMARY) & runs.phuong_phap.isin(['f2', 'ngau_nhien'])]
    if same_count:
        common['phuong_phap'] = SAME_COUNT
        del common['k']
        budget_by_split = primary.loc[primary.phuong_phap.eq('f2')].set_index(['city', 'seed']).k
    mae = primary.pivot(index=['city', 'seed'], columns='phuong_phap', values='gia_tri')
    differences = (mae.ngau_nhien - mae.f2).unstack('city').reindex(index=SEEDS, columns=CITIES)
    # Chỉ tạo chênh lệch của một seed khi có đủ cả ba thành phố.
    differences['chung'] = differences.mean(axis=1, skipna=False)
    pairs, summaries = [], []
    for city, series in differences.items():
        for seed, value in series.items():
            budget = budget_by_split.get((city, seed)) if same_count else K
            pairs.append(dict(common, loai_dong='chenh_lech', city=city, seed=seed, gia_tri=value, k=budget,
                              ket_luan='hop_le' if pd.notna(value) else 'chua_du_du_lieu'))
        valid = series.dropna().to_numpy()
        mean = valid.mean() if len(valid) else np.nan
        deviation = valid.std(ddof=1) if len(valid) > 1 else np.nan
        lower = upper = np.nan
        if len(valid) > 1:
            indices = np.random.default_rng(42).integers(len(valid), size=(10000, len(valid)))
            lower, upper = np.quantile(valid[indices].mean(axis=1), [0.025, 0.975])
        if len(valid) != len(SEEDS):
            conclusion = 'chua_du_du_lieu'
        elif city == 'chung':
            conclusion = 'dat' if mean > 0 and mean >= deviation else 'khong_dat'
        else:
            conclusion = 'tham_khao'
        summaries.append(dict(common, loai_dong='tong_hop', city=city, gia_tri=mean,
                              so_luot_hop_le=len(valid), do_lech_chuan=deviation,
                              ci_95_duoi=lower, ci_95_tren=upper, ket_luan=conclusion))
    return pd.DataFrame.from_records(pairs), pd.DataFrame.from_records(summaries)


def plot_results(runs: pd.DataFrame, pairs: pd.DataFrame, path: Path, *, same_count: bool = False) -> None:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    figure = Figure(figsize=(9, 6), layout='constrained')
    FigureCanvasAgg(figure)
    differences, counts = figure.subplots(2, 1)
    city_names = [*CITIES, 'Tổng hợp']
    positions = np.arange(len(city_names))
    valid_pairs = pairs.dropna(subset=['gia_tri'])
    differences.axhline(0, color='0.45', linewidth=0.9)
    for i, city in enumerate([*CITIES, 'chung']):
        values = valid_pairs.loc[valid_pairs.city.eq(city), 'gia_tri'].to_numpy()
        if len(values):
            differences.scatter(i + np.linspace(-0.075, 0.075, len(values)), values, s=25,
                                color='#29678d', alpha=0.85)
    differences.set_xticks(positions, [f'{label}\n{int(valid_pairs.city.eq(city).sum())}/10 cặp'
                                       for label, city in zip(city_names, (*CITIES, 'chung'))])
    differences.set_xlim(-0.45, 3.45)
    differences.set_ylabel('Chênh lệch MAE log10')
    differences.set_title('MAE ngẫu nhiên trừ MAE F2 trên cùng tập đánh giá')

    primary = runs.loc[runs.thuoc_do.eq(PRIMARY)]
    colors = ['#29678d', '#bf7b32', '#4e8570']
    if same_count:
        for city, color in zip(CITIES, colors):
            chosen = primary.loc[primary.city.eq(city) & primary.phuong_phap.eq('f2')]
            counts.plot(chosen.seed, chosen.k, marker='o', color=color, label=city)
        counts.set_xticks(list(SEEDS))
        counts.set_ylim(0, K + 4)
        counts.set_xlabel('Seed')
        counts.set_ylabel('Số máy thêm (k_f2)')
        differences.set_title('MAE ngẫu nhiên trừ MAE F2 khi chọn cùng số máy')
    else:
        method_names = ('F2', 'Ngẫu nhiên', 'Đường lớn trước', 'Trải đều địa lý')
        for i, (city, color) in enumerate(zip(CITIES, colors)):
            chosen = primary.loc[primary.city.eq(city)]
            full = chosen.so_may_chon.eq(K).groupby(chosen.phuong_phap).sum().reindex(METHODS)
            counts.bar(np.arange(len(METHODS)) + (i-1) * 0.24, full, 0.23, label=city, color=color)
        counts.set_xticks(np.arange(len(METHODS)), method_names)
        counts.set_ylim(0, 11.5)
        counts.set_ylabel('Số lượt chọn đủ 25')
    counts.legend(ncol=3, loc='upper center', frameon=False)
    figure.savefig(path, dpi=160)


def check_registered_baseline(baseline: pd.DataFrame, runs: pd.DataFrame) -> None:
    key = ['city', 'seed']
    fields = ['year', 'so_may_hien_co', 'so_ung_vien', 'so_may_chon', 'so_may_danh_gia',
              'che_do_f5', 'che_do_cqr', 'ngay_n0', 'sha256_n0', 'sha256_d1', 'sha256_f5', 'sha256_km', 'data_version']
    old_f2 = baseline.loc[baseline.loai_dong.eq('luot') & baseline.thuoc_do.eq(PRIMARY)
                          & baseline.phuong_phap.eq('f2'), key + fields]
    new_f2 = runs.loc[runs.thuoc_do.eq(PRIMARY) & runs.phuong_phap.eq('f2'), key + fields]
    old_f2 = old_f2.astype('string').set_index(key, verify_integrity=True).sort_index()
    new_f2 = new_f2.astype('string').fillna('').set_index(key, verify_integrity=True).sort_index()
    if len(old_f2) != len(CITIES) * len(SEEDS) or not old_f2.equals(new_f2):
        raise ValueError('The matched-count analysis must use the registered inputs, splits and F2 counts')


def build(args: argparse.Namespace) -> pd.DataFrame:
    network = {city: args.network / f'{city.casefold()}_edges.parquet' for city in CITIES}
    for path in (args.input, args.road_lengths, args.station_context, *network.values()):
        f2.require_file(path)
    csv_path = args.output / 'danh_gia.csv'
    baseline = None
    if args.same_count:
        f2.require_file(csv_path)
    if csv_path.is_file():
        existing = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
        if existing.columns.to_list() != OUTPUT_COLUMNS:
            raise ValueError('Unexpected columns in the existing F2 evaluation CSV')
        supplementary = existing.phuong_phap.eq(SAME_COUNT)
        if args.same_count:
            baseline = existing.loc[~supplementary]
        elif supplementary.any():
            raise ValueError('Use another output directory to replay the registered K=25 analysis')
    version = f2.file_fingerprint(args.input)
    lengths = pd.read_csv(args.road_lengths, usecols=['city', 'loai', 'km'])
    if (lengths.duplicated(['city', 'loai']).any() or lengths[['city', 'loai']].isna().any().any()
            or not lengths.km.ge(0).all() or not np.isfinite(lengths.km).all()):
        raise ValueError('Expected one valid road length per city and road type')
    if not set(CITIES) <= set(lengths.city):
        raise placement.MissingInputs('Missing Step 8 road lengths for an evaluation city')
    raw = pd.read_parquet(args.input, columns=INPUT_COLUMNS,
                          filters=[('city', 'in', sorted(lengths.city.unique()))])
    stations, excluded = latest_stations(raw)
    context = pd.read_parquet(args.station_context, columns=['city', 'location_id', *f2.D1_FEATURES, 'data_version'])
    f2.check_version(context, version, 'station_context')
    context['location_id'] = context.location_id.astype('string')
    review = None
    if args.station_review is not None:
        f2.require_file(args.station_review)
        review = pd.read_parquet(args.station_review, columns=placement.STATION_KEY + [
            'muc_tin_cay', 'metric_type', 'data_version',
        ])
        f2.check_version(review, version, 'station_review')
        review = review.loc[review.metric_type.eq('AADT')].copy()
        review['location_id'] = review.location_id.astype('string')
    provenance = dict(data_version=version, che_do_cqr='hai_diem_khoang_trong',
                      sha256_d1=f2.file_fingerprint(args.station_context, 64),
                      sha256_km=f2.file_fingerprint(args.road_lengths, 64),
                      sha256_f5=f2.file_fingerprint(args.station_review, 64) if args.station_review else '')
    background = stations.loc[~stations.city.isin(CITIES), ['tang', 'aadt']]
    cities = {}
    for city, path in network.items():
        data = stations.loc[stations.city.eq(city)].sort_values('location_id').reset_index(drop=True)
        if data.empty:
            raise placement.MissingInputs(f'No eligible AADT stations for {city}')
        road_km = lengths.loc[lengths.city.eq(city) & lengths.km.gt(0)].set_index('loai').km
        tier_km = road_km.groupby(road_km.index.map(placement.TIER_BY_TAG)).sum().reindex(TIERS, fill_value=0)
        if not tier_km.sum() > 0:
            raise placement.MissingInputs(f'No road length in the six F2 tiers for {city}')
        print(f'F2 evaluation {city}: attach N0 to {len(data)} stations', flush=True)
        data = data.merge(context.drop(columns='data_version'), on=['city', 'location_id'], how='left', validate='one_to_one')
        data, f5_mode = attach_review(data, review)
        data, network_metadata = attach_network(data, path)
        points = f2.xy(data)
        cells = chia_de.gan_o(points[:, 0], points[:, 1])
        homes = chia_de.gan_o_nha(cells, data.osmid)
        groups = chia_de.gom_nhom(homes, data.osmid)
        metadata = dict(provenance, **network_metadata, city=city, year=int(data.year.iat[0]),
                        so_nhom_loai=int(excluded.get(city, 0)), che_do_f5=f5_mode)
        cities[city] = CityData(data, points, groups, road_km, tier_km, metadata)

    records = []
    with threadpool_limits(limits=1):
        for seed in SEEDS:
            splits = {city: spatial_split(data, seed) for city, data in cities.items()}
            references = [data.stations.iloc[splits[city].current][['tang', 'aadt']] for city, data in cities.items()]
            pooled_sd = pd.concat([background, *references]).groupby('tang').aadt.std()
            for city, data in cities.items():
                records.extend(score_split(data, splits[city], seed, pooled_sd, same_count=args.same_count))
            print(f'F2 evaluation seed {seed}: finished {len(CITIES) * len(METHODS)} runs', flush=True)
    runs = pd.DataFrame.from_records(records)
    pairs, summaries = summarize(runs, version, same_count=args.same_count)
    output_runs = runs
    if baseline is not None:
        check_registered_baseline(baseline, runs)
        output_runs = runs.assign(loai_dong='luot_' + runs.phuong_phap, phuong_phap=SAME_COUNT)
    result = pd.concat([output_runs, pairs, summaries], ignore_index=True).reindex(columns=OUTPUT_COLUMNS)
    for column in ('year', 'seed', 'k', 'so_may_hien_co', 'so_ung_vien', 'so_may_chon', 'so_may_danh_gia',
                   'so_luot_hop_le', 'so_nhom_loai'):
        result[column] = result[column].astype('Int64')
    figures = args.output / 'fig'
    figures.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output, prefix='.placement-eval-') as directory:
        staging = Path(directory)
        staged_csv = staging / csv_path.name
        if baseline is not None:
            baseline.to_csv(staged_csv, index=False, lineterminator='\n')
        result.to_csv(staged_csv, index=False, lineterminator='\n', mode='a', header=baseline is None)
        figure = 'mae_f2_cung_so_may.png' if args.same_count else 'mae_f2.png'
        plot_results(runs, pairs, staging / figure, same_count=args.same_count)
        staged_csv.replace(csv_path)
        (staging / figure).replace(figures / figure)
    return summaries


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Evaluate F2 on the registered spatial splits.')
    for name in ('input', 'network', 'road-lengths', 'station-context', 'output'):
        parser.add_argument(f'--{name}', type=Path, required=True)
    parser.add_argument('--station-review', type=Path)
    parser.add_argument('--same-count', action='store_true', help='Append the matched-count follow-up to the existing CSV')
    try:
        summary = build(parser.parse_args(argv))
    except placement.MissingInputs as exc:
        print(exc)
        return 10
    except (KeyError, OSError, ValueError, shapely.GEOSException) as exc:
        print(f'F2 evaluation failed. {exc}', file=sys.stderr)
        return 1
    overall = summary.loc[summary.city.eq('chung')].iloc[0]
    print(f'F2 Doi chieu: {overall.ket_luan}, {overall.so_luot_hop_le}/{len(SEEDS)} complete seeds')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
