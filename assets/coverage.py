##################
### Librairies ###
##################

import pandas as pd

# Coverage columns of layer 1 and AADT_aashto (FHWA Traffic Monitoring Guide 2022, appendix L).
# Valid days: same selection as temporal_agg.hourly_to_aadt.

N_CELLS = 12 * 7


# Daily sum of counts_name[0] on the days kept by hourly_to_aadt (same arguments),
# indexed by (sensor_id_name, 'date')
def valid_daily_totals(df, sensor_id_name, time_name, counts_name, limit_hours = 4, minimum_hours = 24):
    duplicated = df.index.duplicated(keep=False)
    if duplicated.any():
        raise ValueError(f'valid_daily_totals: {duplicated.sum()} rows share the same ({sensor_id_name}, {time_name})')

    # Step 1 of hourly_to_aadt: complete hourly index
    min_time, max_time = df.index.levels[1].min(), df.index.levels[1].max()
    all_times = pd.date_range(min_time, max_time, freq='h')
    unique_sensors = df.index.get_level_values(sensor_id_name).unique()
    complete_index = pd.MultiIndex.from_product(
        [unique_sensors, all_times], names=[sensor_id_name, time_name]
    )
    counts = df[counts_name].reindex(complete_index)

    # Step 2: linear interpolation, at most limit_hours consecutive hours
    for col in counts_name:
        counts[col] = counts.groupby(sensor_id_name, group_keys=False)[col].apply(
            lambda group: group.interpolate(method='linear', limit = limit_hours)
        )

    # Step 3: days with minimum_hours hours having at least one count
    counts['date'] = counts.reset_index(level=1)[time_name].apply(lambda x : x.date()).values
    counts['hour_present'] = counts[counts_name].notna().any(axis=1)
    daily_record_counts = counts.groupby([sensor_id_name, 'date'])['hour_present'].sum()
    valid_days = daily_record_counts[daily_record_counts == minimum_hours].index

    totals = counts.groupby([sensor_id_name, 'date'])[counts_name[0]].sum()
    return totals[totals.index.isin(valid_days)]


# daily: values on valid days of one calendar year, indexed by (sensor_id_name, date_name)
def daily_coverage(daily, sensor_id_name, date_name = 'date'):
    daily = daily.dropna()
    dates = pd.to_datetime(pd.Index(daily.index.get_level_values(date_name)))
    years = dates.year.unique()
    if len(years) > 1:
        raise ValueError(f'daily_coverage expects one calendar year, found {sorted(years)}')
    frame = pd.DataFrame({
        'sensor': daily.index.get_level_values(sensor_id_name),
        'month': dates.month,
        'dow': dates.dayofweek,
        'value': daily.to_numpy(),
    })
    by_sensor = frame.groupby('sensor')
    result = pd.DataFrame({
        'n_valid_days': by_sensor.size(),
        'months_covered': by_sensor['month'].nunique(),
    })
    # Mean of each (month, day of week) cell, then of the 7 days, then of the 12 months
    cells = frame.groupby(['sensor', 'month', 'dow'])['value'].mean()
    result['dow_month_cells'] = cells.groupby(level='sensor').size()
    aashto = cells.groupby(level=['sensor', 'month']).mean().groupby(level='sensor').mean()
    # AASHTO needs all 84 cells
    result['AADT_aashto'] = aashto.where(result['dow_month_cells'] == N_CELLS)
    if len(years):
        result['n_expected_days'] = pd.Timestamp(int(years[0]), 12, 31).dayofyear
    else:
        result['n_expected_days'] = pd.Series(dtype=float)
    result.index.name = sensor_id_name
    return result[['n_valid_days', 'n_expected_days', 'months_covered', 'dow_month_cells', 'AADT_aashto']]


# Coverage of the days used by hourly_to_aadt (same arguments), one row per sensor
def hourly_coverage(df, sensor_id_name, time_name, counts_name, limit_hours = 4, minimum_hours = 24):
    daily = valid_daily_totals(df, sensor_id_name, time_name, counts_name, limit_hours, minimum_hours)
    return daily_coverage(daily, sensor_id_name, 'date')
