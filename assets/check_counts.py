"""Compare layer-1 row counts per city x year of a release with the frozen counts file.

python -m assets.check_counts --merged <release>/harmonized_traffic_data/traffic_paper_v2.geojson.gz \
    --counts harmonized_traffic_data/traffic_paper_v2_counts.csv

Exit 0 when every cell matches, 1 when any cell differs.
"""
import argparse
import sys
from pathlib import Path

import pandas as pd
import pyogrio


def release_counts(merged):
    path = Path(merged).resolve().as_posix()
    if path.endswith('.gz'):
        path = '/vsigzip/' + path
    rows = pyogrio.read_dataframe(path, columns=['city', 'year'], read_geometry=False)
    rows['year'] = rows['year'].astype(int)
    return rows.groupby(['city', 'year']).size().rename('rows_release')


def compare(got, counts):
    want = counts.set_index(['city', 'year'])['rows'].rename('rows_frozen')
    table = pd.concat([want, got], axis=1).fillna(0).astype(int)
    table['diff'] = table['rows_release'] - table['rows_frozen']
    return table[table['diff'] != 0].reset_index()


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--merged', type=Path, required=True)
    parser.add_argument('--counts', type=Path, required=True)
    args = parser.parse_args(argv)

    for path in (args.merged, args.counts):
        if not path.exists():
            print(f'missing file: {path}', file=sys.stderr)
            return 2

    got = release_counts(args.merged)
    counts = pd.read_csv(args.counts)
    diff = compare(got, counts)
    print(f'release: {int(got.sum())} rows, {len(got)} cells, {got.index.get_level_values(0).nunique()} cities; '
          f'frozen: {int(counts["rows"].sum())} rows, {len(counts)} cells')
    if diff.empty:
        print('match: 0 differing cells')
        return 0
    print(f'{len(diff)} differing cells:')
    print(diff.to_string(index=False))
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
