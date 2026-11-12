"""HTTP replay source. Bind to loopback by default; no external service needed."""
import html
import json
import math
import shutil
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit

from .common import canonical, fingerprint

STYLE = '''body{font:16px system-ui;background:#f2f5f8;color:#172b40;margin:0}
main{max-width:1120px;margin:40px auto;padding:24px}a{color:#076b83}header{background:#153748;color:white;padding:24px;border-radius:16px}
.badge{color:#b8f2db}table{width:100%;border-collapse:collapse;background:white;margin:24px 0}td,th{text-align:left;padding:12px;border-bottom:1px solid #ddd;overflow-wrap:anywhere}
.cards{display:flex;gap:18px;flex-wrap:wrap}.card{background:white;padding:24px;border-radius:12px;margin:20px 0}pre{white-space:pre-wrap;overflow-wrap:anywhere}nav{margin:24px 0}@media(max-width:700px){main{margin:0;padding:12px}table{font-size:13px}td,th{padding:6px}}'''


def page(title, body):
    return (f'<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{html.escape(title)}</title><style>{STYLE}</style><main><header><span class="badge">KHDL · NHÓM 9 · NGUỒN MÔ PHỎNG</span>'
            f'<h1>{html.escape(title)}</h1><p>Phát lại dữ liệu có sẵn trong repository để kiểm thử pipeline thu thập.</p></header>'
            f'<nav><a href="/">Trang chủ</a> · <a href="/catalog">Danh mục file</a> · <a href="/records">Bản ghi HTML</a></nav>{body}</main></html>')


class ReplayServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, catalog, page_size=50, chaos=False, delay=0):
        super().__init__(address, Handler)
        self.catalog, self.page_size, self.chaos, self.delay = catalog, page_size, chaos, delay
        self.attempts, self.attempt_lock = {}, threading.Lock()


class Handler(BaseHTTPRequestHandler):
    server_version = 'TrafficReplay/1.0'

    def log_message(self, fmt, *args):
        pass

    def send(self, status, body, content_type='text/html; charset=utf-8', headers=None):
        body = body.encode('utf-8') if isinstance(body, str) else body
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        try:
            self.route()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except (KeyError, ValueError, IndexError):
            self.send(404, page('Không tìm thấy', '<p>Đường dẫn hoặc tham số không hợp lệ.</p>'))

    def route(self):
        parsed = urlsplit(self.path)
        route, query = unquote(parsed.path), parse_qs(parsed.query)
        cat = self.server.catalog
        city = query.get('city', [None])[0]
        source = query.get('source', [None])[0]
        if route.startswith('/files/') and route.rsplit('/', 1)[1] not in cat.files:
            raise KeyError('Unknown file')
        if self.server.delay:
            time.sleep(self.server.delay)
        if self.server.chaos and route.startswith(('/files/', '/items/')):
            with self.server.attempt_lock:
                attempt = self.server.attempts.get(route, 0)
                self.server.attempts[route] = attempt + 1
            if attempt < 2:
                self.send(429 if attempt == 0 else 503, 'Simulated transient failure',
                          headers={'Retry-After': '0.1'})
                return
        if route == '/robots.txt':
            self.send(200, 'User-agent: *\nAllow: /\n', 'text/plain')
        elif route == '/api/manifest':
            payload = dict(simulated=True, files=cat.manifest(city, query.get('kind', [None])[0]))
            self.send(200, canonical(payload), 'application/json')
        elif route == '/api/sources':
            self.send(200, canonical(dict(simulated=True, sources=cat.source_manifest(city))), 'application/json')
        elif route.startswith('/api/checksum/'):
            key = route.rsplit('/', 1)[1]
            self.send(200, canonical(dict(sha256=cat.checksum(key))), 'application/json')
        elif route.startswith('/api/source-checksum/'):
            key = route.rsplit('/', 1)[1]
            self.send(200, canonical(dict(sha256=fingerprint(cat.features(key)))), 'application/json')
        elif route.startswith('/files/'):
            key = route.rsplit('/', 1)[1]
            entry = cat.files[key]
            path = (cat.root / entry['path']).resolve()
            if not path.is_relative_to(cat.root):
                raise ValueError('Unsafe file')
            checksum = cat.checksum(key)
            size = path.stat().st_size
            offset = 0
            if self.headers.get('Range'):
                import re
                match = re.fullmatch(r'bytes=(\d+)-', self.headers['Range'])
                if not match or int(match[1]) >= size:
                    self.send(416, b'', headers={'Content-Range': f'bytes */{size}'})
                    return
                offset = int(match[1])
            self.send_response(206 if offset else 200)
            self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Content-Length', str(size - offset))
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('ETag', '"' + checksum + '"')
            if offset:
                self.send_header('Content-Range', f'bytes {offset}-{size-1}/{size}')
            self.end_headers()
            with path.open('rb') as stream:
                stream.seek(offset)
                shutil.copyfileobj(stream, self.wfile, 1024 * 1024)
        elif route == '/':
            entries = cat.manifest()
            cities = sorted(set(e['city'] for e in entries))
            body = '<div class="cards">' + ''.join(f'<div class="card"><h2>{n}</h2>{label}</div>' for n, label in
                [(len(cities), 'thành phố có dữ liệu'), (sum(e['kind'] == 'raw' for e in entries), 'file gốc'),
                 (len(cat.sources), 'file GeoJSON đã xử lý')]) + '</div><h2>Chọn thành phố</h2><table><tr><th>Thành phố</th><th>Tệp gốc</th><th>Bản ghi</th></tr>'
            for name in cities:
                encoded = quote(name, safe='')
                body += f'<tr><td>{html.escape(name)}</td><td><a href="/catalog?city={encoded}">Xem file</a></td><td><a href="/records?city={encoded}">Crawl HTML</a></td></tr>'
            self.send(200, page('Traffic Data Replay', body + '</table>'))
        elif route == '/catalog':
            body = '<table><tr><th>Đường dẫn nguồn</th><th>Loại</th><th>Bytes</th><th>Tải file</th></tr>'
            for entry in cat.manifest(city):
                body += f'<tr><td>{html.escape(entry["path"])}</td><td>{entry["kind"]}</td><td>{entry["size"]:,}</td><td><a href="/files/{entry["id"]}">Download</a></td></tr>'
            self.send(200, page('Danh mục dữ liệu', body + '</table>'))
        elif route == '/records' and not source:
            body = '<table><tr><th>File đã xử lý · không phải dữ liệu gốc</th><th>Crawl</th></tr>'
            for entry in cat.manifest(city, 'treated'):
                body += f'<tr><td>{html.escape(entry["path"])}</td><td><a href="/records?source={entry["id"]}&amp;page=1">Xem bản ghi</a></td></tr>'
            self.send(200, page('Nguồn bản ghi HTML', body + '</table>'))
        elif route == '/records':
            records = cat.features(source)
            number = int(query.get('page', ['1'])[0])
            size = self.server.page_size
            if number < 1 or number > max(1, math.ceil(len(records) / size)):
                raise ValueError('Page out of range')
            start = (number - 1) * size
            indices = list(range(start, min(start + size, len(records))))
            if self.server.chaos and indices:
                indices.append(indices[0])  # duplicate link, never alter real payload
            body = f'<p>Trang {number} · tổng {len(records):,} bản ghi</p><table><tr><th>Bản ghi</th><th>Chi tiết</th></tr>'
            for index in indices:
                body += f'<tr><td>{index}</td><td><a data-record="true" href="/items/{source}/{index}">Xem quan sát {index}</a></td></tr>'
            body += '</table>'
            if start + size < len(records):
                body += f'<a rel="next" href="/records?source={source}&amp;page={number+1}">Trang tiếp</a>'
            self.send(200, page('Danh sách quan sát', body))
        elif route.startswith('/items/'):
            _, _, key, raw_index = route.split('/')
            index = int(raw_index)
            if index < 0:
                raise ValueError('Negative index')
            feature = cat.features(key)[index]
            # JSON script is the structured payload in a real HTML detail page.
            payload = canonical(feature).replace('<', '\\u003c')
            body = f'<p>Nguồn: {html.escape(cat.sources[key]["path"])}</p><pre>{html.escape(json.dumps(feature, ensure_ascii=False, indent=2))}</pre>'
            body += f'<script id="record-data" type="application/json">{payload}</script>'
            self.send(200, page('Chi tiết quan sát', body))
        else:
            self.send(404, page('Không tìm thấy', '<p>Không có tài nguyên này.</p>'))
