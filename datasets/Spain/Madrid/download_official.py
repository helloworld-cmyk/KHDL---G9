# Usage: python datasets/Spain/Madrid/download_official.py
from __future__ import annotations

import csv
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

CITY = Path(__file__).resolve().parent
RAW = CITY / "raw"
CATALOG = {
    "historico_15min": "https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico",
    "ubicacion": "https://datos.madrid.es/dataset/202468-0-intensidad-trafico",
    "ubicacion_shp": "https://datos.madrid.es/dataset/202468-0-intensidad-trafico",
}
HEADERS = {"User-Agent": "Mozilla/5.0 (KHDL-G9 traffic data collection)"}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def is_done(dest: Path) -> bool:
    sidecar = dest.with_name(dest.name + ".metadata.json")
    if not (dest.exists() and sidecar.exists()):
        return False
    return json.loads(sidecar.read_text(encoding="utf-8")).get("sha256") == sha256(dest)


def download(session: requests.Session, row: dict) -> str:
    dest = RAW / row["save_as"]
    if is_done(dest):
        return "skip"
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    with session.get(row["url"], headers=HEADERS, stream=True, timeout=(20, 120)) as response:
        if response.status_code != 200:
            raise RuntimeError(f"HTTP {response.status_code} (bị chặn? bật VPN châu Âu)")
        if "text/html" in response.headers.get("content-type", ""):
            raise RuntimeError("Nhận trang HTML thay vì file dữ liệu (có thể bị chặn)")
        with part.open("wb") as stream:
            for chunk in response.iter_content(1 << 20):
                stream.write(chunk)
        content_type = response.headers.get("content-type")
        etag, last_modified = response.headers.get("etag"), response.headers.get("last-modified")
    size = part.stat().st_size
    expected = int(row["bytes"] or 0)
    part.replace(dest)
    metadata = {
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_url": row["url"],
        "catalog_url": CATALOG.get(row["group"], ""),
        "publisher": "Ayuntamiento de Madrid (datos.madrid.es)",
        "source_kind": "government_direct",
        "label": row["label"],
        "year": row["year"],
        "month": row["month"],
        "sha256": sha256(dest),
        "bytes": size,
        "catalog_bytes": expected,
        "content_type": content_type,
        "etag": etag,
        "last_modified": last_modified,
    }
    dest.with_name(dest.name + ".metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return "ok" if not expected or size == expected else f"ok (dung lượng {size} khác catalog {expected})"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    rows = list(csv.DictReader((CITY / "official_download_list.csv").open(encoding="utf-8")))
    failed = []
    with requests.Session() as session:
        for i, row in enumerate(rows, 1):
            try:
                status = download(session, row)
            except Exception as exc:
                status = f"LỖI: {exc}"
                failed.append(row["save_as"])
            print(f"[{i}/{len(rows)}] {row['save_as']}: {status}", flush=True)
    print(f"Xong. Lỗi {len(failed)} file." + (" Chạy lại script để thử tiếp." if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
