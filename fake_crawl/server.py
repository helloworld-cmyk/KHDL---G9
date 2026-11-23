import html
import json
import math
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit

from traffic_crawl.common import canonical

STYLE = '''body{font:16px system-ui;background:#f3f6fa;color:#183249;margin:0}main{max-width:1100px;margin:28px auto;padding:20px}
header{background:#173d50;color:white;border-radius:16px;padding:26px}a{color:#056a85}nav{margin:20px 0}table{border-collapse:collapse;background:white;width:100%;margin:20px 0}
th,td{text-align:left;border-bottom:1px solid #dde5ec;padding:12px;overflow-wrap:anywhere}pre{background:white;padding:20px;white-space:pre-wrap;overflow-wrap:anywhere}
.warning{padding:16px;background:#fff0cf;color:#742800;border:2px solid #cd6500}.muted{color:#597185}@media(max-width:700px){main{margin:0;padding:10px}td,th{padding:6px;font-size:13px}}'''


def page(title, body, catalog):
    release = catalog.release
    warning = f'<p class="warning">FAULT INJECTION: {catalog.fault} — dữ liệu phục vụ bị cài lỗi, không dùng cho báo cáo.</p>' if catalog.fault else ''
    return (f'<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{html.escape(title)}</title><style>{STYLE}</style><main><header><p>NHÓM 9 · CỔNG CÔNG BỐ MÔ PHỎNG</p>'
            f'<h1>{html.escape(title)}</h1><p>{html.escape(release["label"])} · Dữ liệu thật, mô phỏng thời điểm công bố</p></header>'
            f'{warning}<nav><a href="/">Trang chủ</a> · <a href="/records">Dữ liệu đã công bố</a></nav>{body}</main></html>')


class ReplayServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128

    def __init__(self, address, catalog, page_size=100, chaos=False, delay=0):
        if not 1 <= page_size <= 1000 or delay < 0:
            raise ValueError('Invalid page size or delay')
        super().__init__(address, Handler)
        self.catalog, self.page_size, self.chaos, self.delay = catalog, page_size, chaos, delay
        self.attempts, self.attempt_lock = {}, threading.Lock()


class Handler(BaseHTTPRequestHandler):
    server_version = 'TrafficPublication/3.1'

    def log_message(self, fmt, *args):
        pass

    def send(self, status, body, content_type='text/html; charset=utf-8', headers=None):
        body = body.encode('utf-8') if isinstance(body, str) else body
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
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
            self.send(404, page('Không tìm thấy', '<p>Tài nguyên chưa công bố hoặc đường dẫn không hợp lệ.</p>', self.server.catalog))

    def route(self):
        parsed = urlsplit(self.path)
        route, query = unquote(parsed.path), parse_qs(parsed.query)
        cat = self.server.catalog
        city = query.get('city', [None])[0]
        source = query.get('source', [None])[0]
        if self.server.delay:
            time.sleep(self.server.delay)
        if route.startswith('/items/'):
            _, _, key, raw_index = route.split('/')
            if key not in cat.files:
                raise KeyError(key)
            if self.server.chaos:
                with self.server.attempt_lock:
                    attempt = self.server.attempts.get(route, 0)
                    self.server.attempts[route] = attempt + 1
                if attempt < 2:
                    self.send(429 if attempt == 0 else 503, 'Simulated transient failure', headers={'Retry-After': '0.1'})
                    return
            index = int(raw_index)
            if index < 0:
                raise ValueError('Negative index')
            feature = cat.features(key)[index]
            payload = canonical(feature).replace('<', '\\u003c')
            body = f'<p>{html.escape(cat.files[key]["path"])} · bản ghi {index}</p><pre>{html.escape(json.dumps(feature, ensure_ascii=False, indent=2))}</pre>'
            body += f'<script id="record-data" type="application/json">{payload}</script>'
            self.send(200, page('Chi tiết quan sát', body, cat))
        elif route == '/robots.txt':
            self.send(200, 'User-agent: *\nAllow: /\n', 'text/plain')
        elif route == '/api/sources':
            minimum = int(query['min_year'][0]) if 'min_year' in query else None
            self.send(200, canonical(dict(simulated=True, release=cat.release, fault=cat.fault,
                                          sources=cat.source_manifest(city, minimum))), 'application/json')
        elif route == '/records' and source:
            records = cat.features(source)
            number = int(query.get('page', ['1'])[0])
            size = self.server.page_size
            if number < 1 or number > max(1, math.ceil(len(records) / size)):
                raise ValueError('Invalid page')
            start = (number - 1) * size
            indices = list(range(start, min(start + size, len(records))))
            if self.server.chaos and indices:
                indices.append(indices[0])
            body = f'<p>{html.escape(cat.files[source]["path"])} · trang {number} · {len(records)} bản ghi</p><table><tr><th>Quan sát</th><th>Chi tiết</th></tr>'
            for index in indices:
                body += f'<tr><td>{index}</td><td><a data-record="true" href="/items/{source}/{index}">Xem bản ghi {index}</a></td></tr>'
            body += '</table>'
            if start + size < len(records):
                body += f'<a rel="next" href="/records?source={source}&amp;page={number+1}">Trang tiếp</a>'
            self.send(200, page('Danh sách bản ghi', body, cat))
        elif route == '/records':
            body = '<table><tr><th>File đã công bố</th><th>Năm</th><th>Bản ghi</th></tr>'
            for entry in cat.source_manifest(city):
                body += f'<tr><td>{html.escape(entry["path"])}</td><td>{entry["year"]}</td><td><a href="/records?source={entry["id"]}&amp;page=1">{entry["records"]}</a></td></tr>'
            self.send(200, page('Dữ liệu đã công bố', body + '</table>', cat))
        elif route == '/':
            cities = sorted(set(e['city'] for e in cat.files.values()))
            released = sorted(city for city, year in cat.release['max_year'].items() if year >= 2025)
            body = ('<p>Nguồn phục vụ các quan sát GeoJSON đã xử lý của nhóm. Không sinh giá trị lưu lượng mới.</p>'
                    f'<p>Đã mở năm 2025 (cộng dồn): {html.escape(", ".join(released) or "chưa có")}</p>'
                    '<p class="muted">Đợt 1: Vienna, Zurich, Hamburg, Oslo. Đợt 2: thêm London, Madrid. Đợt 3: toàn bộ thành phố có 2025.</p>'
                    f'<p>{len(cities)} thành phố · {len(cat.files)} file đã công bố</p><table><tr><th>Thành phố</th><th>Dữ liệu</th></tr>')
            for name in cities:
                body += f'<tr><td>{html.escape(name)}</td><td><a href="/records?city={quote(name, safe="")}">Xem dữ liệu</a></td></tr>'
            self.send(200, page('Cổng công bố số liệu giao thông', body + '</table>', cat))
        else:
            self.send(404, page('Không tìm thấy', '<p>Không có endpoint này.</p>', cat))
