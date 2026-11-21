"""Only published, real treated files are exposed. No original raw file endpoint."""
import copy
import json
import re
import threading
from collections import OrderedDict
from pathlib import Path

from traffic_crawl.common import fingerprint

FILE_PATTERN = re.compile(r'^.+?_(?:AADT_AAWT|AADT|AAWT)_(\d{4})\.geojson$')
RELEASES = Path(__file__).resolve().parent / 'releases'


def read_release(path=None):
    release = json.loads(Path(path or RELEASES / 'release_0.json').read_text(encoding='utf-8-sig'))
    if (not isinstance(release.get('release'), int) or not isinstance(release.get('label'), str)
            or not isinstance(release.get('default_max_year'), int) or not isinstance(release.get('max_year'), dict)):
        raise ValueError('Invalid release configuration')
    if any(not isinstance(k, str) or not isinstance(v, int) for k, v in release['max_year'].items()):
        raise ValueError('max_year must map city names to integer years')
    return release


class Catalog:
    def __init__(self, root, release_file=None, fault=None):
        self.root = Path(root).resolve()
        if not self.root.is_dir():
            raise ValueError(f'Dataset directory does not exist: {self.root}')
        if fault not in (None, 'negative-aadt', 'missing-column'):
            raise ValueError('Unknown fault profile')
        self.release, self.fault = read_release(release_file), fault
        self.files = {}
        self._cache, self._summaries = OrderedDict(), {}
        self.lock = threading.RLock()
        for path in sorted(self.root.glob('*/*/treated/*.geojson')):
            relative = path.relative_to(self.root)
            if not path.resolve().is_relative_to(self.root):
                continue
            match = FILE_PATTERN.match(path.name)
            if not match:
                raise ValueError(f'Invalid treated filename: {relative}')
            country, city = relative.parts[:2]
            year = int(match[1])
            allowed = self.release['max_year'].get(city, self.release['default_max_year'])
            if year > allowed:
                continue
            key = fingerprint(relative.as_posix())[:24]
            self.files[key] = dict(id=key, path=relative.as_posix(), country=country,
                                   city=city, year=year, kind='treated')

    def collection(self, key):
        with self.lock:
            if key not in self._cache:
                entry = self.files[key]
                path = self.root / entry['path']
                if not path.resolve().is_relative_to(self.root):
                    raise ValueError('Source path escapes datasets')
                data = json.loads(path.read_text(encoding='utf-8-sig'))
                if data.get('type') != 'FeatureCollection' or not isinstance(data.get('features'), list):
                    raise ValueError('Expected a GeoJSON FeatureCollection')
                if self.fault and entry['year'] == 2025:
                    data = copy.deepcopy(data)
                    if self.fault == 'negative-aadt' and data['features']:
                        props = data['features'][0]['properties']
                        props['AADT' if 'AADT' in props else 'AAWT'] = -1
                    elif self.fault == 'missing-column':
                        for feature in data['features']:
                            feature['properties'].pop('osmid', None)
                self._cache[key] = data
                self._summaries[key] = dict(entry, records=len(data['features']), revision=fingerprint(data),
                                             header={k: v for k, v in data.items() if k != 'features'})
                while len(self._cache) > 4:
                    self._cache.popitem(last=False)
            self._cache.move_to_end(key)
            return self._cache[key]

    def features(self, key):
        return self.collection(key)['features']

    def source_manifest(self, city=None, min_year=None):
        entries = [entry for entry in self.files.values()
                   if (not city or city.casefold() in (entry['city'].casefold(), (entry['country'] + '/' + entry['city']).casefold()))
                   and (min_year is None or entry['year'] >= min_year)]
        result = []
        for entry in entries:
            with self.lock:
                if entry['id'] not in self._summaries:
                    self.collection(entry['id'])
                result.append(dict(self._summaries[entry['id']]))
        return result
