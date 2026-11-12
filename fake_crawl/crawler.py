import csv
import json
import logging
import math
import random
import sqlite3
import time
from http.client import HTTPException
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urljoin, urlsplit
from urllib.request import Request, urlopen

from .common import canonical, digest, fingerprint, now, safe_path, write_json

LOG = logging.getLogger('fake_crawl')


class DetailParser(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.links, self.next, self.payload, self.inside = [], None, '', False
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'a' and attrs.get('data-record') == 'true':
            self.links.append(attrs['href'])
        if tag == 'a' and attrs.get('rel') == 'next':
            self.next = attrs['href']
        if tag == 'script' and attrs.get('id') == 'record-data':
            self.inside = True

    def handle_endtag(self, tag):
        if tag == 'script':
            self.inside = False

    def handle_data(self, data):
        if self.inside:
            self.payload += data


class Client:
    def __init__(self, base, output, retries=4, timeout=30, delay=0.05):
        self.base = base.rstrip('/') + '/'
        if urlsplit(self.base).scheme not in ('http', 'https'):
            raise ValueError('Base URL must be HTTP(S)')
        self.output = Path(output)
        self.output.mkdir(parents=True, exist_ok=True)
        self.retries, self.timeout, self.delay = retries, timeout, delay
        self.metrics = dict(requests=0, retries=0, bytes=0)

    def url(self, path):
        target = urljoin(self.base, path)
        if urlsplit(target).netloc != urlsplit(self.base).netloc or urlsplit(target).scheme != urlsplit(self.base).scheme:
            raise ValueError('Refusing a link outside the source origin')
        return target

    def event(self, **data):
        with (self.output / 'requests.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(canonical(dict(at=now(), **data)) + '\n')

    def fetch(self, path, destination=None, offset=0):
        url = self.url(path)
        for attempt in range(self.retries + 1):
            headers = {'User-Agent': 'KHDL-TrafficReplay-Crawler/1.0 (simulation)'}
            if offset:
                headers['Range'] = f'bytes={offset}-'
            started = time.monotonic()
            status = None
            try:
                time.sleep(self.delay)
                self.metrics['requests'] += 1
                with urlopen(Request(url, headers=headers), timeout=self.timeout) as response:
                    status = response.status
                    if destination:
                        append = offset > 0 and status == 206
                        if append and not response.headers.get('Content-Range', '').startswith(f'bytes {offset}-'):
                            raise ValueError('Unexpected Content-Range')
                        with Path(destination).open('ab' if append else 'wb') as stream:
                            received = 0
                            for block in iter(lambda: response.read(1024 * 1024), b''):
                                stream.write(block)
                                received += len(block)
                                self.metrics['bytes'] += len(block)
                            expected = response.headers.get('Content-Length')
                            if expected is not None and received != int(expected):
                                raise OSError('Truncated HTTP response')
                        result = None
                    else:
                        result = response.read()
                        self.metrics['bytes'] += len(result)
                    self.event(url=url, status=status, attempt=attempt + 1,
                               elapsed=round(time.monotonic() - started, 3))
                    return result
            except (HTTPError, URLError, OSError, HTTPException) as exc:
                status = getattr(exc, 'code', status)
                self.event(url=url, status=status, attempt=attempt + 1, error=str(exc))
                retryable = status in (408, 429, 500, 502, 503, 504) or status is None or not isinstance(exc, HTTPError)
                if not retryable or attempt == self.retries:
                    raise OSError(f'HTTP request failed: {url}: {exc}') from exc
                self.metrics['retries'] += 1
                wait = min(8, 0.2 * 2**attempt) + random.uniform(0, 0.1)
                retry_after = exc.headers.get('Retry-After') if isinstance(exc, HTTPError) else None
                if retry_after:
                    try:
                        wait = max(wait, float(retry_after))
                    except ValueError:
                        try:
                            wait = max(wait, parsedate_to_datetime(retry_after).timestamp() - time.time())
                        except (ValueError, TypeError):
                            pass
                LOG.info('Retry %s status=%s in %.2fs', url, status, wait)
                time.sleep(min(wait, 60))
                if destination:
                    offset = Path(destination).stat().st_size if Path(destination).exists() else 0

    def json(self, path):
        return json.loads(self.fetch(path))


def download(client, city=None, kind='raw', max_files=None, max_file_mb=None):
    manifest = client.json('/api/manifest?' + (f'city={quote(city, safe="")}&' if city else '') + f'kind={kind}')
    if manifest.get('simulated') is not True:
        raise ValueError('Expected an explicitly simulated source')
    write_json(client.output / 'manifest.json', manifest)
    report = dict(simulated=True, started_at=now(), base_url=client.base,
                  downloaded=[], verified_existing=[], failed=[], excluded=[], artifacts=[])
    selected = 0
    for entry in manifest['files']:
        if (max_file_mb is not None and entry['size'] > max_file_mb * 1024**2) or (max_files is not None and selected >= max_files):
            report['excluded'].append(entry['path'])
            continue
        selected += 1
        try:
            target = safe_path(client.output / 'downloads', entry['path'])
            target.parent.mkdir(parents=True, exist_ok=True)
            expected = client.json('/api/checksum/' + entry['id'])['sha256']
            report['artifacts'].append(dict(path=entry['path'], bytes=entry['size'], sha256=expected,
                                            source_url=client.url('/files/' + entry['id'])))
            if target.exists() and target.stat().st_size == entry['size'] and digest(target) == expected:
                report['verified_existing'].append(entry['path'])
                continue
            partial = target.with_name(target.name + '.part')
            identity = partial.with_name(partial.name + '.json')
            # A partial from a different source revision must never be appended.
            old = json.loads(identity.read_text()) if identity.exists() else {}
            if old.get('sha256') != expected or (partial.exists() and partial.stat().st_size > entry['size']):
                partial.write_bytes(b'')
            write_json(identity, dict(sha256=expected, size=entry['size']))
            offset = partial.stat().st_size if partial.exists() else 0
            if offset != entry['size']:
                client.fetch('/files/' + entry['id'], partial, offset)
            if partial.stat().st_size != entry['size'] or digest(partial) != expected:
                # Quarantine corrupt content by retaining .part; next invocation starts fresh.
                write_json(identity, {})
                raise ValueError('Size or SHA-256 mismatch; rerun to download again')
            partial.replace(target)
            identity.unlink(missing_ok=True)
            report['downloaded'].append(entry['path'])
            LOG.info('Verified %s', entry['path'])
        except (OSError, ValueError, KeyError) as exc:
            report['failed'].append(dict(path=entry['path'], error=str(exc)))
    report.update(finished_at=now(), metrics=client.metrics,
                  passed=not report['failed'], complete_scope=not report['excluded'])
    write_json(client.output / 'download_report.json', report)
    return report


def normalize(feature):
    """Conservative normalization. Never infer traffic counts or fill with zero."""
    feature = json.loads(canonical(feature))
    errors = []
    if not isinstance(feature, dict) or feature.get('type') != 'Feature':
        return feature, ['not a GeoJSON Feature']
    props = feature.get('properties')
    if not isinstance(props, dict):
        return feature, ['properties must be an object']
    for key in ('AADT', 'AAWT', 'TR_AADT', 'TR_AAWT', '2W_AADT', 'savg', 's85', 'TR_savg', 'TR_s85', 'TR_pct_AADT', 'TR_pct_AAWT'):
        if key not in props or props[key] is None:
            continue
        value = props[key]
        try:
            if isinstance(value, bool):
                raise ValueError()
            value = float(value.strip()) if isinstance(value, str) else float(value)
            if not math.isfinite(value) or value < 0 or ('pct' in key and value > 100):
                raise ValueError()
            props[key] = value
        except (ValueError, TypeError, OverflowError):
            errors.append(f'invalid {key}')
    def valid_flow(key):
        value = props.get(key)
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0
    if not any(valid_flow(k) for k in ('AADT', 'AAWT')):
        errors.append('missing valid AADT/AAWT')
    geom = feature.get('geometry') or {}
    if not isinstance(geom, dict):
        geom = {}
    coords = geom.get('coordinates')
    points = [coords] if geom.get('type') == 'Point' else coords if geom.get('type') == 'LineString' else None
    def valid_point(p):
        return (isinstance(p, list) and len(p) >= 2 and all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in p)
                and -180 <= p[0] <= 180 and -90 <= p[1] <= 90)
    if not isinstance(points, list) or not points or not all(valid_point(p) for p in points) or (geom.get('type') == 'LineString' and len(points) < 2):
        errors.append('invalid WGS84 Point/LineString')
    return feature, errors


def crawl_records(client, city=None, max_records=None):
    sources = client.json('/api/sources' + (f'?city={quote(city, safe="")}' if city else ''))
    if sources.get('simulated') is not True:
        raise ValueError('Expected a simulated source')
    write_json(client.output / 'sources.json', sources)
    db = sqlite3.connect(client.output / 'state.sqlite')
    db.execute('CREATE TABLE IF NOT EXISTS records (origin TEXT, source TEXT, idx INTEGER, payload TEXT, hash TEXT, fetched_at TEXT, PRIMARY KEY(origin,source,idx))')
    db.execute('CREATE TABLE IF NOT EXISTS revisions (origin TEXT, source TEXT, hash TEXT, PRIMARY KEY(origin,source))')
    report = dict(simulated=True, base_url=client.base, started_at=now(), sources=[], failures=[],
                  fetched=0, skipped=0, duplicate_links=0, quality_issues=0)
    remaining = max_records
    try:
        for source in sources['sources']:
            key = source['id']
            expected_hash = client.json('/api/source-checksum/' + key)['sha256']
            previous = db.execute('SELECT hash FROM revisions WHERE origin=? AND source=?', (client.base, key)).fetchone()
            if previous is None or previous[0] != expected_hash:
                db.execute('DELETE FROM records WHERE origin=? AND source=?', (client.base, key))
                db.execute('INSERT OR REPLACE INTO revisions VALUES (?,?,?)', (client.base, key, expected_hash))
                db.commit()
            page_path = f'/records?source={key}&page=1'
            seen_pages, seen_items = set(), set()
            while page_path and (remaining is None or remaining > 0):
                if page_path in seen_pages:
                    report['failures'].append(dict(url=page_path, error='pagination cycle'))
                    break
                seen_pages.add(page_path)
                try:
                    body = client.fetch(page_path)
                    page_file = client.output / 'raw_html' / key / ('page-' + fingerprint(page_path)[:12] + '.html')
                    page_file.parent.mkdir(parents=True, exist_ok=True)
                    page_file.write_bytes(body)
                    parsed = DetailParser(body.decode('utf-8'))
                except (OSError, ValueError) as exc:
                    report['failures'].append(dict(url=page_path, error=str(exc)))
                    break
                for link in parsed.links:
                    if link in seen_items:
                        report['duplicate_links'] += 1
                        continue
                    seen_items.add(link)
                    if remaining is not None and remaining <= 0:
                        break
                    try:
                        index = int(link.rsplit('/', 1)[1])
                        if not link.startswith(f'/items/{key}/') or not 0 <= index < source['records']:
                            raise ValueError('Unexpected record identity')
                        if db.execute('SELECT 1 FROM records WHERE origin=? AND source=? AND idx=?', (client.base, key, index)).fetchone():
                            report['skipped'] += 1
                            continue
                        body = client.fetch(link)
                        detail = client.output / 'raw_html' / key / f'{index}.html'
                        detail.write_bytes(body)
                        payload = json.loads(DetailParser(body.decode('utf-8')).payload)
                        # Commit per record: an interrupted run can resume without recrawling successes.
                        db.execute('INSERT INTO records VALUES (?,?,?,?,?,?)',
                                   (client.base, key, index, canonical(payload), fingerprint(payload), now()))
                        db.commit()
                        report['fetched'] += 1
                        if remaining is not None:
                            remaining -= 1
                    except (OSError, ValueError, KeyError) as exc:
                        report['failures'].append(dict(url=link, error=str(exc)))
                page_path = parsed.next
            rows = db.execute('SELECT idx,payload,hash FROM records WHERE origin=? AND source=? ORDER BY idx', (client.base, key)).fetchall()
            expected = source['records']
            # Compare ordered content hashes, not only counts. Server computes an independent digest.
            actual_hash = fingerprint([json.loads(row[1]) for row in rows])
            matched = len(rows) == expected and actual_hash == expected_hash
            features, issues = [], []
            for index, payload, _ in rows:
                cleaned, errors = normalize(json.loads(payload))
                features.append(cleaned)
                if errors:
                    issues.append(dict(index=index, errors=errors))
            target = safe_path(client.output / 'normalized', source['path'])
            write_json(target, dict(type='FeatureCollection', features=features))
            report['quality_issues'] += len(issues)
            report['sources'].append(dict(path=source['path'], expected=expected, actual=len(rows),
                                          matched=matched, expected_sha256=expected_hash, actual_sha256=actual_hash,
                                          quality_issues=issues))
        report.update(finished_at=now(), metrics=client.metrics,
                      passed=not report['failures'] and all(s['matched'] for s in report['sources']),
                      quality_passed=report['quality_issues'] == 0)
        write_json(client.output / 'crawl_report.json', report)
        export_csv(client.output, sources, db, client.base)
        return report
    finally:
        db.close()


def export_csv(output, sources, db, origin):
    """JSON columns preserve nested geometry/properties without flattening collisions."""
    with (output / 'records.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream)
        fields = ['AADT', 'AAWT', 'raw_name', 'Street_id']
        writer.writerow(['source_path', 'city', 'year', 'source_index', *fields, 'geometry_json', 'properties_json', 'source_url', 'fetched_at', 'simulated'])
        for source in sources['sources']:
            for idx, payload, fetched in db.execute('SELECT idx,payload,fetched_at FROM records WHERE origin=? AND source=? ORDER BY idx', (origin, source['id'])):
                feature, _ = normalize(json.loads(payload))
                writer.writerow([source['path'], source['city'], source['year'], idx,
                                 *[(feature.get('properties') or {}).get(field) for field in fields],
                                 canonical(feature.get('geometry')), canonical(feature.get('properties')),
                                 urljoin(origin, f'/items/{source["id"]}/{idx}'), fetched, True])
