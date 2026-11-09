"""Measure response times of typical queries over real HTTP, after warm-up.

    python -m backend.scripts.benchmark --spawn            # starts uvicorn on port 8765 itself
    python -m backend.scripts.benchmark --base-url http://127.0.0.1:8000/api/v1

Writes nothing; prints one line per query (median, p95, max in ms; response size).
"""
from __future__ import annotations

import argparse
import http.client
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

REPO_ROOT = Path(__file__).resolve().parents[2]

QUERIES = [
    "/health",
    "/cities",
    "/traffic?city=Vienna&year=2024",
    "/traffic?city=London&year=2025&metric_type=AADT",
    "/traffic?city=London&year=2025&metric_type=AADT&bbox=-0.2,51.45,0.0,51.55",
    "/traffic?city=London&year=2025",
    "/traffic?city=Madrid&year=2025&metric_type=AADT",
    "/traffic?city=Madrid&year=2025&metric_type=AADT&geometry_mode=full",
    "/traffic?city=Marseille&year=2020&metric_type=AADT_modelled&geometry_mode=full",
    "/traffic?city=London&ml_only=true&coverage_ok=true&limit=100",
    "/traffic?city=Atlantis",
    "/stats/eda?city=London",
    "/stats/eda?city=Montpellier",
]


def _get(connection: http.client.HTTPConnection, target: str) -> tuple[int, int]:
    connection.request("GET", target)
    response = connection.getresponse()
    return response.status, len(response.read())


def measure(base_url: str, warmup: int, repeats: int) -> list[dict]:
    """Time each query on one keep-alive connection: server work plus transfer of the body.

    Opening a new connection from Python on Windows adds about 15 ms (socket connect with a
    timeout waits on a 15.6 ms timer tick; curl does not show it), which is client cost.
    """
    parts = urlsplit(base_url)
    connection = http.client.HTTPConnection(parts.hostname, parts.port, timeout=60)
    rows = []
    for query in QUERIES:
        target = parts.path + query
        for _ in range(warmup):
            _get(connection, target)
        times, status, size = [], None, None
        for _ in range(repeats):
            started = time.perf_counter()
            status, size = _get(connection, target)
            times.append((time.perf_counter() - started) * 1000)
        times.sort()
        rows.append({"query": query, "status": status, "bytes": size,
                     "median_ms": statistics.median(times),
                     "p95_ms": times[max(0, round(0.95 * len(times)) - 1)], "max_ms": times[-1]})
    connection.close()
    return rows


def _wait_ready(base_url: str, server: subprocess.Popen) -> None:
    for _ in range(240):
        if server.poll() is not None:
            raise RuntimeError("uvicorn exited during startup")
        try:
            urllib.request.urlopen(base_url + "/health", timeout=1)
            return
        except (urllib.error.URLError, ConnectionError):
            time.sleep(0.25)
    raise RuntimeError("server not ready after 60 s")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default="http://127.0.0.1:8765/api/v1")
    parser.add_argument("--spawn", action="store_true", help="start uvicorn on the base-url port")
    parser.add_argument("--warmup", type=int, default=3)
    parser.add_argument("--repeats", type=int, default=20)
    args = parser.parse_args(argv)

    server = None
    if args.spawn:
        port = args.base_url.split(":")[2].split("/")[0]
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.main:app", "--port", port,
                                   "--log-level", "warning"], cwd=REPO_ROOT)
        _wait_ready(args.base_url, server)
    try:
        rows = measure(args.base_url, args.warmup, args.repeats)
    finally:
        if server is not None:
            server.terminate()
            server.wait(timeout=20)
    print(f"python {sys.version.split()[0]}, warmup {args.warmup}, repeats {args.repeats}, {args.base_url}")
    print(f"{'median':>8} {'p95':>8} {'max':>8} {'status':>6} {'bytes':>9}  query")
    for row in rows:
        print(f"{row['median_ms']:8.1f} {row['p95_ms']:8.1f} {row['max_ms']:8.1f} {row['status']:>6} "
              f"{row['bytes']:>9}  {row['query']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
