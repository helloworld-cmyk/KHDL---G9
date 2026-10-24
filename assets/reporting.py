import json
from pathlib import Path
import geopandas as gpd
import pandas as pd
import shapely
from .network import provenance, sha256, utc_now, write_json
from .source_schema import TARGETS, OSM_COLUMNS, geojson_view


def publish(root, city, source_file, accepted, rejected, checks, plots=True, export_geojson=True):
    treated, reports = city.folder(root)/'treated', city.folder(root)/'reports'
    treated.mkdir(parents=True,exist_ok=True)
    reports.mkdir(parents=True,exist_ok=True)
    accepted.to_csv(treated/'annual.csv',index=False,encoding='utf-8-sig')
    rejected.to_csv(reports/'rejected_records.csv',index=False,encoding='utf-8-sig')
    coverage = []
    exports = []
    for year in city.years:
        part = accepted[accepted.year.eq(year)].copy()
        available = [c for c in ['AADT','AAWT'] if part[c].notna().any()]
        label = '_'.join(available) or 'AADT'
        dest = treated/f'{city.name}_{label}_{year}.geojson'
        coverage.append(dict(year=year,records=len(part),station_ids=part.station_id.nunique(),
            metrics=','.join(available),status='present' if len(part) else 'missing'))
        if not export_geojson:
            pass
        elif len(part):
            geo = gpd.GeoDataFrame(geojson_view(part),geometry=shapely.from_wkt(part.geometry_wkt.to_numpy()),crs=4326)
            payload = json.loads(geo.to_json(drop_id=True,na='null'))
            # Explicit horizontal CRS so GDAL does not infer EPSG:4979 from Z.
            payload['crs'] = {'type':'name','properties':{'name':'urn:ogc:def:crs:EPSG::4326'}}
            write_json(dest,payload)
        else:
            write_json(dest,{'type':'FeatureCollection','features':[]})
        exports.append(str(dest.relative_to(root)))
    pd.DataFrame(coverage).to_csv(reports/'year_coverage.csv',index=False,encoding='utf-8-sig')
    missing = [r['year'] for r in coverage if r['status']=='missing']
    osm_ready = accepted.osm_match_status.isin(['matched', 'no_candidate_in_search']).all() if 'osm_match_status' in accepted else False
    sources = accepted.source_url.dropna().unique().tolist() if 'source_url' in accepted else []
    source_url = sources[0] if len(sources) == 1 else city.source
    result = dict(city=city.name,country=city.country,generated_at_utc=utc_now(),protocol='paper_reproduction_v1',
        source_url=source_url,input_file=str(source_file.relative_to(root)),input_sha256=sha256(source_file),
        requested_years=list(city.years),missing_years=missing,records=len(accepted),
        status='processed_empty' if accepted.empty else 'pending_osm' if not osm_ready else 'processed_partial_years' if missing else 'processed',
        geometry='Source Point/LineString EPSG:4326 (GVA also MultiLineString); Malmo measuring-line centroid; OSM attributes joined without replacing geometry',
        schema='wide: one source station/year/direction, AADT/AAWT and optional subcounts in columns',
        exports=exports,checks=checks)
    write_json(reports/'quality_report.json',result)
    provenance(treated/'annual.csv',source_url,input_sha256=result['input_sha256'],method='paper_reproduction_v1')
    long = accepted.melt(id_vars=['city','year','station_id'],value_vars=[c for c in TARGETS if accepted[c].notna().any()],var_name='metric',value_name='value').dropna(subset=['value'])
    if len(long):
        long.groupby(['year','metric']).value.agg(['count','mean','median','std','min','max']).to_csv(reports/'descriptive_statistics.csv',encoding='utf-8-sig')
    if plots and len(long):
        draw_quality(long,reports)
    return result


def draw_quality(df,folder):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    for metric,group in df[df.metric.isin(['AADT','AAWT'])].groupby('metric'):
        fig,axes=plt.subplots(1,2,figsize=(12,4))
        latest=group[group.year.eq(group.year.max())]
        axes[0].hist(latest.value,bins=30,edgecolor='white')
        axes[0].set(title=f'{group.city.iloc[0]} - {metric} - {int(latest.year.iloc[0])}',xlabel='Vehicles/day',ylabel='Observations')
        counts=group.groupby('year').station_id.nunique()
        axes[1].bar(counts.index.astype(str),counts.values)
        axes[1].tick_params(axis='x',rotation=45)
        axes[1].set(title='Monitoring sites by year',xlabel='Year',ylabel='Distinct station ids')
        fig.tight_layout()
        fig.savefig(folder/f'eda_{metric}.png',dpi=150)
        plt.close(fig)


def compare_paper(root, cities):
    expected = dict(malmo=196,stockholm=1752,geneva=216,zurich=205,birmingham=252,
                    cardiff=97,edinburgh=108,glasgow=204,london=2201,manchester=191,
                    helsinki=54,luxembourg=183,amsterdam=4895,oslo=412,lisbon=8,
                    barcelona=9,madrid=4744,valencia=32)
    rows = []
    for city in cities:
        path = city.folder(root)/'treated/annual.csv'
        paper_years = city.paper_years or city.years
        row = dict(city=city.name,paper_years=','.join(map(str,paper_years)),paper_mean_sensors=expected[city.key])
        if not path.exists():
            row.update(status='missing_input',point_years=0,mean_records_per_paper_year=None)
        else:
            frame = pd.read_csv(path,dtype={'station_id':'string'},low_memory=False)
            if 'protocol' not in frame or not frame.protocol.eq('paper_reproduction_v1').all():
                row.update(status='old_protocol_not_comparable',point_years=None,mean_records_per_paper_year=None)
            else:
                reference = frame[frame.year.isin(paper_years)]
                yearly = reference.groupby('year').size().reindex(paper_years,fill_value=0)
                row.update(status='prepared',point_years=len(frame),mean_records_per_paper_year=float(yearly.mean()),
                    point_years_in_paper_scope=len(reference), extended_point_years=int((~frame.year.isin(paper_years)).sum()),
                    difference_from_paper=float(yearly.mean())-expected[city.key],
                    mean_distinct_station_ids=float(reference.groupby('year').station_id.nunique().reindex(paper_years,fill_value=0).mean()),
                    osm_matched_point_years=int(frame.osm_match_status.eq('matched').sum()),
                    osm_unmatched_point_years=int(frame.osm_match_status.eq('no_candidate_in_search').sum()))
        row['interpretation'] = ('Current SITG snapshot replaces historical reference years; cannot reconstruct all author observations' if city.key=='geneva' else
            ('Processed source network-element extents using PyTrack HMM; shared measurements are not independent sensors'
             if path.exists() else 'Official raw downloaded and verified; preprocessing/OSM output still pending'
             if (city.folder(root)/'raw/annual_traffic.geojson').exists() else
             'Requires official API key/file; no synthetic substitute') if city.key=='stockholm' else
            'Autumn weekday representative-day counts; paper AADT label is a proxy, not full-year AADT' if city.key=='helsinki' else
            'Modelled traffic; demo line matching differs from reference HMM' if city.key=='amsterdam' else
            'VEHICLE only; BICYCLE excluded; current API and FUA snapshot' if city.key=='oslo' else
            'Government GVA regional network intersecting Valencia; AADT, not municipal AAWT; full source geometry retained; OSM enrichment may be pending' if city.key=='valencia' else
            'Government monthly day-type means and same-year equipment coordinates; calendar-weighted weekday estimate, 2021-2025; different sensor network from paper' if city.key=='barcelona' else
            'Hourly VTH counts; physical 23/24/25-hour Lisbon days; separate directions; variable daily coverage' if city.key=='lisbon' and path.exists() else
            'Independent MTD research-curated sensor subset, not the original 4744 municipal paper sites; partial years' if city.key=='madrid' and path.exists() else
            'Official historical export unavailable at inspection; manual official files required' if city.key in ['lisbon','madrid'] else
            'Counts may differ due to provider revisions and OSM snapshot; no adjustment to force agreement')
        if city.key in ['barcelona', 'valencia']:
            row['status'] = 'different_source_scope_not_exact_reproduction'
            row['difference_from_paper'] = None
        rows.append(row)
    dest = root/'outputs/demo/paper_comparison.csv'
    dest.parent.mkdir(parents=True,exist_ok=True)
    pd.DataFrame(rows).to_csv(dest,index=False,encoding='utf-8-sig')
    return rows
