import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def redact(text: str) -> str:
    secret = os.environ.get("STOCKHOLM_API_KEY", "")
    if secret:
        text = text.replace(secret, "REDACTED")
    text = re.sub(r"(/geoservice/api/)[^/]+/", r"\1REDACTED/", text)
    return text


def public_url(url: str) -> str:
    parts = urlsplit(redact(url))
    query = [(k, "REDACTED" if any(s in k.lower() for s in ("key", "token", "signature", "credential")) else v)
             for k, v in parse_qsl(parts.query, keep_blank_values=True)]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ""))


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".part")
    temp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    temp.replace(path)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def provenance(path: Path, source: str, **extra) -> None:
    write_json(path.with_name(path.name + ".metadata.json"), {
        "retrieved_at_utc": utc_now(), "source_url": public_url(source),
        "sha256": sha256(path), "bytes": path.stat().st_size, **extra,
    })


class Client:
    def __init__(self, refresh: bool = False):
        self.refresh = refresh
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "HUST-G9-Traffic-Research/0.1", "Accept": "*/*"})
        retry = Retry(total=2, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504], allowed_methods=["GET"])
        self.session.mount("https://", HTTPAdapter(max_retries=retry))
        self.verify = os.environ.get("TRAFFIC_CA_BUNDLE") or True

    def response(self, url: str, params=None, stream=False):
        try:
            response = self.session.get(url, params=params, stream=stream, timeout=(20, 120), verify=self.verify)
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            raise RuntimeError(redact(str(exc))) from None

    def json(self, url: str, params=None, save: Path | None = None):
        if save and save.exists() and not self.refresh:
            return json.loads(save.read_text(encoding="utf-8"))
        with self.response(url, params) as response:
            try:
                data = response.json()
            except ValueError:
                raise RuntimeError(f"Expected JSON, received {response.headers.get('Content-Type')} at {public_url(url)}") from None
            if isinstance(data, dict) and (data.get("error") or data.get("success") is False):
                raise RuntimeError(redact(f"Provider error: {data.get('error')}"))
            if save:
                # Navigation links can contain the API key.
                clean = json.loads(redact(json.dumps(data, ensure_ascii=False)))
                write_json(save, clean)
                provenance(save, response.url, content_type=response.headers.get("Content-Type"))
        time.sleep(0.15)
        return data

    def download(self, url: str, dest: Path) -> Path:
        if dest.exists() and not self.refresh:
            sidecar = dest.with_name(dest.name + ".metadata.json")
            if sidecar.exists():
                old = json.loads(sidecar.read_text(encoding="utf-8"))
                if old.get("sha256") != sha256(dest):
                    raise RuntimeError(f"Cached file changed: {dest}. Use --refresh or import it explicitly.")
            return dest
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_name(dest.name + ".part")
        try:
            with self.response(url, stream=True) as response:
                content_type = response.headers.get("Content-Type", "")
                if "text/html" in content_type:
                    raise RuntimeError(f"Provider returned an HTML page instead of data: {public_url(url)}")
                with part.open("wb") as output:
                    for chunk in response.iter_content(1024 * 1024):
                        if chunk:
                            output.write(chunk)
                if not part.stat().st_size:
                    raise RuntimeError("Empty provider download")
                part.replace(dest)
                provenance(dest, url, content_type=content_type, etag=response.headers.get("ETag"), last_modified=response.headers.get("Last-Modified"))
        finally:
            if part.exists():
                part.unlink()
        return dest
