import pandas as pd
import numpy as np
from .temporal_agg import daily_to_aadt
from .config import CITIES
from .data_utils import flags_join
CITY = CITIES['zurich']

def interpolate_short_gaps(series, limit=4):
    missing = series.isna()
    run = missing.ne(missing.shift()).cumsum()
    size = missing.groupby(run).transform('sum')
    candidate = series.interpolate(method='linear', limit_area='inside')
    return series.mask(missing & size.le(limit), candidate)

def expected_hours(date):
    return 24

def annual_from_daily(daily, city=CITY, year_coverage=None, month_coverage=None):
    records = []
    for (station, direction, year), group in daily.groupby(['station_id', 'direction', 'year']):
        calendar = pd.date_range(f'{year}-01-01', f'{year}-12-31', freq='D')
        complete = group[group.complete_day]
        reference = None
        if len(complete):
            source = complete[['station_id', 'date', 'daily_total']].copy()
            source['date'] = pd.to_datetime(source['date'])
            source = source.rename(columns={'daily_total': 'volume'}).set_index(['station_id', 'date'])
            reference, _ = daily_to_aadt(source, 'station_id', 'date', ['volume'])
        for metric, weekday in [('AADT', False), ('AAWT', True)]:
            selected = complete[pd.to_datetime(complete.date).dt.dayofweek.lt(5)] if weekday else complete
            expected = calendar[calendar.dayofweek < 5] if weekday else calendar
            fraction = len(selected) / len(expected)
            provider = int(selected.provider_imputed_hours.sum()) if 'provider_imputed_hours' in selected else 0
            own = int(selected.interpolated_hours.sum()) if 'interpolated_hours' in selected else 0
            flags = 'partial_year_coverage' if fraction < 1 else ''
            if provider:
                flags = flags_join(flags, 'provider_imputed_values_present')
            records.append(dict(station_id=station, direction=direction, year=int(year), metric=metric,
                value=reference.loc[station, 'volume' if metric == 'AADT' else 'volume_AAWT']
                      if reference is not None and len(selected) else np.nan,
                observed_days=len(selected), expected_days=len(expected), coverage_ratio=fraction,
                provider_imputed_hours=provider, interpolated_hours=own, quality_flags=flags))
    return pd.DataFrame(records)


def annual_from_hourly(hourly, city):
    df = hourly.copy()
    df['timestamp'] = pd.to_datetime(df.timestamp, errors='raise')
    if df.timestamp.dt.tz is not None:
        raise ValueError('Normalize provider timezone explicitly before aggregation')
    if not df.timestamp.eq(df.timestamp.dt.floor('h')).all():
        raise ValueError('Expected hourly bins, not subhourly timestamps')
    if df.duplicated(['station_id','direction','timestamp']).any():
        raise ValueError('Conflicting/duplicated hourly source keys')
    df['volume'] = pd.to_numeric(df.volume, errors='coerce').where(lambda s: s >= 0)
    df['year'] = df.timestamp.dt.year
    records = []
    for (station, direction, year), part in df[df.year.isin(city.years)].groupby(['station_id','direction','year']):
        grid = pd.date_range(f'{year}-01-01', f'{year+1}-01-01', freq='h', inclusive='left')
        series = part.set_index('timestamp').volume.reindex(grid)
        filled = interpolate_short_gaps(series)
        day = pd.DataFrame({'volume':filled, 'interpolated':series.isna() & filled.notna()}, index=grid)
        daily = day.resample('D').agg(daily_total=('volume',lambda s:s.sum(min_count=24)),
                                      valid_hours=('volume','count'), interpolated_hours=('interpolated','sum'))
        daily['complete_day'] = daily.valid_hours.eq(24)
        daily['station_id'], daily['direction'], daily['year'] = station, direction, year
        daily['date'] = daily.index
        records.append(daily.reset_index(drop=True))
    if not records:
        raise ValueError('No hourly observations in requested years')
    days = pd.concat(records, ignore_index=True)
    return annual_from_daily(days, city=city), {'hourly_rows':len(df), 'complete_days':int(days.complete_day.sum()),
        'hourly_interpolation_limit':4, 'daily_required_hours':24, 'calendar':'naive local; DST ambiguity requires source review'}
