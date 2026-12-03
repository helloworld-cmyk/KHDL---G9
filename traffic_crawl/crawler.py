"""Fetch raw records over HTTP."""
import json
import logging
import os
import random
import shutil
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urljoin, urlsplit
from urllib.request import Request, urlopen

from .common import canonical, fingerprint, now, safe_path, snapshot_file, write_bytes, write_json

LOG = logging.getLogger('traffic_crawl')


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
    def __init__(self, base, output, retries=4, timeout=15, delay=0.01):
        self.base = base.rstrip('/') + '/'
        if urlsplit(self.base).scheme not in ('http', 'https') or not urlsplit(self.base).netloc:
            raise ValueError('Base URL must be HTTP(S)')
        self.output = Path(output)
        self.output.mkdir(parents=True, exist_ok=True)
        self.retries, self.timeout, self.delay = retries, timeout, delay
        self.metrics = dict(requests=0, retries=0, bytes=0)
        self.lock, self.rate_lock = threading.Lock(), threading.Lock()
        self.last_request = 0

    def url(self, path):
        target = urljoin(self.base, path)
        if urlsplit(target).netloc != urlsplit(self.base).netloc or urlsplit(target).scheme != urlsplit(self.base).scheme:
            raise ValueError('Refusing a link outside the source origin')
        return target

    def event(self, **data):
        with self.lock, (self.output / 'requests.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(canonical(dict(at=now(), **data)) + '\n')

    def fetch(self, path):
        url = self.url(path)
        for attempt in range(self.retries + 1):
            with self.rate_lock:
                time.sleep(max(0, self.last_request + self.delay - time.monotonic()))
                self.last_request = time.monotonic()
            started, status = time.monotonic(), None
            try:
                with self.lock:
                    self.metrics['requests'] += 1
                request = Request(url, headers={'User-Agent': 'KHDL-PublicationCrawler/3.1'})
                with urlopen(request, timeout=self.timeout) as response:
                    self.url(response.geturl())
                    status = response.status
                    body = response.read()
                    expected = response.headers.get('Content-Length')
                    if expected is not None and len(body) != int(expected):
                        raise OSError('Truncated HTTP response')
                with self.lock:
                    self.metrics['bytes'] += len(body)
                self.event(url=url, status=status, attempt=attempt + 1,
                           elapsed=round(time.monotonic() - started, 3))
                return body
            except (HTTPError, URLError, OSError, HTTPException) as exc:
                status = getattr(exc, 'code', status)
                self.event(url=url, status=status, attempt=attempt + 1, error=str(exc))
                retryable = not isinstance(exc, HTTPError) or status in (408, 429, 500, 502, 503, 504)
                if not retryable or attempt == self.retries:
                    raise OSError(f'HTTP request failed: {url}: {exc}') from exc
                with self.lock:
                    self.metrics['retries'] += 1
                wait = min(8, 0.2 * 2**attempt) + random.uniform(0, 0.1)
                header = exc.headers.get('Retry-After') if isinstance(exc, HTTPError) else None
                if header:
                    try:
                        wait = max(wait, float(header))
                    except ValueError:
                        try:
                            wait = max(wait, parsedate_to_datetime(header).timestamp() - time.time())
                        except (ValueError, TypeError):
                            pass
                LOG.info('Retry %s status=%s in %.2fs', url, status, min(wait, 60))
                time.sleep(min(wait, 60))

    def json(self, path):
        return json.loads(self.fetch(path))


def open_state(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=30)
    db.execute('PRAGMA journal_mode=DELETE')
    db.executescript('''CREATE TABLE IF NOT EXISTS sources (
        origin TEXT, id TEXT, revision TEXT, path TEXT, records INTEGER, completed_at TEXT,
        PRIMARY KEY(origin,id));
        CREATE TABLE IF NOT EXISTS records (
        source TEXT, idx INTEGER, payload TEXT, hash TEXT, fetched_at TEXT,
        PRIMARY KEY(source,idx));''')
    if 'parsed_at' not in {row[1] for row in db.execute('PRAGMA table_info(sources)')}:
        db.execute('ALTER TABLE sources ADD COLUMN parsed_at TEXT')
        db.commit()
    return db


def acquire_lock(lock_file):
    """Hold an OS lock on lock_file for the whole crawl. The OS releases it when the process ends,
    even after a timeout kill or `docker stop`, so a stopped crawler never blocks the next run."""
    lock = lock_file.open('a+')
    try:
        if os.name == 'nt':
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        lock.close()
        raise ValueError(f'Another crawler holds {lock_file}') from exc
    return lock


def crawl_records(client, city=None, min_year=2025, state_dir=None, workers=4, max_records=None, force=False,
                  origin=None):
    # state, cache and receipts are keyed by origin so the same source survives a base URL change
    origin = origin or client.base
    output = client.output.resolve()
    previous_report = output / 'crawl_report.json'
    if previous_report.exists() and json.loads(previous_report.read_text(encoding='utf-8')).get('passed'):
        raise ValueError('This raw run is already complete; use a new run_id or parse the existing archive')
    state_dir = Path(state_dir or output.parent / '.crawl-state').resolve()
    if state_dir == output or state_dir.is_relative_to(output):
        raise ValueError('Shared state-dir must be outside the per-run raw output')
    state_dir.mkdir(parents=True, exist_ok=True)
    lock_file = state_dir / 'crawler.lock'
    lock = acquire_lock(lock_file)
    db = run_db = None
    try:
        db = open_state(state_dir / 'checkpoint.sqlite')
        run_db = open_state(output / 'state.sqlite')
        query = '/api/sources?' + (f'city={quote(city, safe="")}&' if city else '')
        if min_year is not None:
            query += f'min_year={min_year}'
        remote = client.json(query)
        selected, unchanged, pending_parse = [], [], []
        for source in remote['sources']:
            safe_path(output / 'sources', source['id'])
            safe_path(output, source['path'])
            previous = db.execute('SELECT revision,parsed_at FROM sources WHERE origin=? AND id=?', (origin, source['id'])).fetchone()
            if not force and previous and previous[0] == source['revision'] and previous[1]:
                unchanged.append(source['path'])
            else:
                if previous and previous[0] == source['revision'] and not previous[1]:
                    pending_parse.append(source['path'])
                selected.append(dict(source, complete=False,
                                     raw_dir=f'{source["country"]}/{source["city"]}/sources/{source["id"]}'))
        manifest = dict(format_version=2, base_url=client.base, origin=origin, release=remote['release'],
                        fault=remote.get('fault'), sources=selected, unchanged=unchanged)
        write_json(output / 'sources.json', manifest)
        report = dict(format_version=2, started_at=now(), base_url=client.base, origin=origin, release=remote['release'],
                      fetched=0, resumed=0, duplicate_links=0, new_records=0, new_sources=0,
                      unchanged=unchanged, pending_parse=pending_parse, failures=[], sources=[])
        for source in selected:
            key = source['id']
            cache = state_dir / 'cache' / fingerprint([origin, key, source['revision']])
            cache.mkdir(parents=True, exist_ok=True)
            refresh_marker = cache / 'refresh.required'
            refresh_cache = force or refresh_marker.exists()
            raw = safe_path(output, source['raw_dir'])
            raw.mkdir(parents=True, exist_ok=True)
            for folder in ('payloads', 'html', 'pages'):
                (cache / folder).mkdir(exist_ok=True)
            page_path = f'/records?source={key}&page=1'
            seen_pages, seen_indices = set(), set()
            source_errors = []

            def obtain(index):
                payload_path = cache / 'payloads' / f'{index}.json'
                html_path = cache / 'html' / f'{index}.html'
                if not refresh_cache and payload_path.exists() and html_path.exists():
                    try:
                        saved = json.loads(payload_path.read_text(encoding='utf-8'))
                        embedded = json.loads(DetailParser(html_path.read_text(encoding='utf-8')).payload)
                        if canonical(saved) == canonical(embedded):
                            return index, saved, False
                    except (ValueError, OSError):
                        pass
                body = client.fetch(f'/items/{key}/{index}')
                payload = json.loads(DetailParser(body.decode('utf-8')).payload)
                if not isinstance(payload, dict) or payload.get('type') != 'Feature':
                    raise ValueError('Expected a GeoJSON Feature')
                write_json(payload_path, payload)
                write_bytes(html_path, body)
                return index, payload, True

            try:
                with ThreadPoolExecutor(max_workers=workers) as executor:
                    while page_path:
                        if page_path in seen_pages:
                            raise ValueError('Pagination cycle')
                        seen_pages.add(page_path)
                        body = client.fetch(page_path)
                        write_bytes(cache / 'pages' / (fingerprint(page_path)[:20] + '.html'), body)
                        parsed = DetailParser(body.decode('utf-8'))
                        indices = []
                        for link in parsed.links:
                            client.url(link)
                            if not link.startswith(f'/items/{key}/'):
                                raise ValueError('Unexpected record link')
                            index = int(link.rsplit('/', 1)[1])
                            if not 0 <= index < source['records']:
                                raise ValueError('Invalid record index')
                            if index in seen_indices:
                                report['duplicate_links'] += 1
                                continue
                            if max_records is not None and report['fetched'] + len(indices) >= max_records:
                                break
                            seen_indices.add(index)
                            indices.append(index)
                        for index, payload, fetched in executor.map(obtain, indices):
                            report['fetched' if fetched else 'resumed'] += 1
                            run_db.execute('INSERT OR REPLACE INTO records VALUES (?,?,?,?,?)',
                                           (key, index, canonical(payload), fingerprint(payload), now()))
                        run_db.commit()
                        if max_records is not None and report['fetched'] >= max_records:
                            break
                        page_path = parsed.next
                if len(seen_indices) != source['records']:
                    raise ValueError(f'Incomplete source: {len(seen_indices)}/{source["records"]} records')
                features = [json.loads((cache / 'payloads' / f'{i}.json').read_text(encoding='utf-8')) for i in range(source['records'])]
                collection = dict(source['header'], features=features)
                if fingerprint(collection) != source['revision']:
                    refresh_marker.touch()
                    raise ValueError('Source revision/content mismatch; rerun after source stabilizes')
                refresh_marker.unlink(missing_ok=True)
                shutil.copytree(cache, raw, dirs_exist_ok=True, copy_function=snapshot_file)
                source['complete'] = True
                write_json(raw / 'source.json', source)
                run_db.execute('INSERT OR REPLACE INTO sources(origin,id,revision,path,records,completed_at) VALUES (?,?,?,?,?,?)',
                               (origin, key, source['revision'], source['path'], source['records'], now()))
                run_db.commit()
                db.execute('INSERT OR REPLACE INTO sources(origin,id,revision,path,records,completed_at) VALUES (?,?,?,?,?,?)',
                           (origin, key, source['revision'], source['path'], source['records'], now()))
                report['new_sources'] += 1
                report['new_records'] += source['records']
                LOG.info('Fetched %s (%s records)', source['path'], source['records'])
            except (OSError, ValueError, KeyError) as exc:
                source_errors.append(str(exc))
                report['failures'].append(dict(path=source['path'], error=str(exc)))
                # keep partial downloads
                shutil.copytree(cache, raw, dirs_exist_ok=True, copy_function=snapshot_file)
            report['sources'].append(dict(path=source['path'], complete=source['complete'], errors=source_errors))
            write_json(output / 'sources.json', manifest)
        report.update(finished_at=now(), metrics=client.metrics, passed=not report['failures'],
                      no_new_data=not selected and not report['failures'])
        write_json(output / 'crawl_report.json', report)
        # checkpoint only if every source succeeded
        if report['passed']:
            db.commit()
        else:
            db.rollback()
        return report
    finally:
        if db is not None:
            db.close()
        if run_db is not None:
            run_db.close()
        lock.close()  # closing releases the lock; the file stays so no second inode can be locked
