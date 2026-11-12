"""Index files lazily: large raw archives are never loaded into memory."""
import json
import re
import threading
from pathlib import Path

from .common import digest, fingerprint


class Catalog:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.files = {}
        self.sources = {}
        self._hashes = {}
        self._features = {}
        self.lock = threading.Lock()
        if not self.root.is_dir():
            raise ValueError(f'Dataset directory does not exist: {self.root}')
        for path in sorted(self.root.rglob('*')):
            if not path.is_file() or not path.resolve().is_relative_to(self.root):
                continue
            rel = path.relative_to(self.root)
            if len(rel.parts) < 3 or any(p.startswith('.') for p in rel.parts):
                continue
            country, city = rel.parts[:2]
            city_id = country + '/' + city
            is_raw = any(p.lower().startswith('raw') for p in rel.parts[2:-1])
            is_raw = is_raw or (len(rel.parts) == 3 and path.name.lower().startswith('raw'))
            is_treated = 'treated' in rel.parts[2:-1] and path.suffix.lower() == '.geojson'
            if not (is_raw or is_treated):
                continue
            name = rel.as_posix()
            key = fingerprint(name)[:24]
            self.files[key] = dict(id=key, path=name, city=city_id,
                                   kind='raw' if is_raw else 'treated', size=path.stat().st_size)
            if is_treated:
                self.sources[key] = self.files[key]

    def manifest(self, city=None, kind=None):
        result = []
        for entry in self.files.values():
            if city and entry['city'].casefold() != city.casefold() and entry['city'].split('/')[-1].casefold() != city.casefold():
                continue
            if kind and entry['kind'] != kind:
                continue
            result.append(dict(entry))
        return result

    def checksum(self, key):
        path = self.root / self.files[key]['path']
        signature = (path.stat().st_size, path.stat().st_mtime_ns)
        with self.lock:
            previous = self._hashes.get(key)
            if not previous or previous[0] != signature:
                self._hashes[key] = (signature, digest(path))
            return self._hashes[key][1]

    def features(self, key):
        with self.lock:
            if key not in self._features:
                path = self.root / self.sources[key]['path']
                data = json.loads(path.read_text(encoding='utf-8-sig'))
                if data.get('type') != 'FeatureCollection':
                    raise ValueError(f'Not a FeatureCollection: {path}')
                self._features[key] = data['features']
            return self._features[key]

    def source_manifest(self, city=None):
        return [dict(e, records=len(self.features(e['id'])),
                     year=(re.findall(r'(?:19|20)\d{2}', e['path']) or [None])[-1])
                for e in self.manifest(city, 'treated')]
