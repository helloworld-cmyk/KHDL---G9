# Usage: python datasets/Spain/Madrid/import_chrome_downloads.py [--downloads DIR]
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import sys
from pathlib import Path

CITY = Path(__file__).resolve().parent
RAW = CITY / "raw"
CATALOG = {
    "historico_15min": "https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico",
    "ubicacion": "https://datos.madrid.es/dataset/202468-0-intensidad-trafico",
    "ubicacion_shp": "https://datos.madrid.es/dataset/202468-0-intensidad-trafico",
}
MAGIC = {".zip": b"PK", ".pdf": b"%PDF"}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def is_done(dest: Path) -> bool:
    sidecar = dest.with_name(dest.name + ".metadata.json")
    return dest.exists() and sidecar.exists() and \
        json.loads(sidecar.read_text(encoding="utf-8")).get("sha256") == sha256(dest)


def problem(path: Path) -> str | None:
    head = path.open("rb").read(512)
    if head.lstrip().lower().startswith((b"<!doctype", b"<html")):
        return "là trang HTML (bị chặn khi tải)"
    magic = MAGIC.get(path.suffix.lower())
    if magic and not head.startswith(magic):
        return "sai định dạng file"
    return None


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--downloads", type=Path, default=Path.home() / "Downloads")
    args = parser.parse_args()
    rows = list(csv.DictReader((CITY / "official_download_list.csv").open(encoding="utf-8")))
    log_path = args.downloads / "madrid_download_log.json"
    log = {x["save_as"]: x for x in json.loads(log_path.read_text(encoding="utf-8"))} if log_path.exists() else {}
    if not log:
        print(f"Không thấy {log_path}; vẫn nhập nhưng metadata thiếu thời điểm tải.")
    done, missing, bad = 0, [], []
    for row in rows:
        dest = RAW / row["save_as"]
        if is_done(dest):
            done += 1
            continue
        names = ["madrid__" + row["save_as"].replace("/", "__"), row["url"].rsplit("/", 1)[-1]]
        source = next((args.downloads / n for n in names if (args.downloads / n).is_file()), None)
        if source is None:
            missing.append(row["save_as"])
            continue
        if issue := problem(source):
            bad.append(f"{source.name}: {issue} — hãy xóa file này trong Downloads")
            missing.append(row["save_as"])
            continue
        size, expected = source.stat().st_size, int(row["bytes"] or 0)
        if expected and size != expected:
            print(f"  Cảnh báo {row['save_as']}: {size} byte, catalog ghi {expected} (nguồn có thể đã cập nhật).")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), dest)
        entry = log.get(row["save_as"], {})
        metadata = {
            "retrieved_at_utc": entry.get("retrieved_at_utc"),
            "source_url": row["url"],
            "catalog_url": CATALOG.get(row["group"], ""),
            "catalog_index": "https://datos.gob.es/apidata/catalog/dataset/publisher/L01280796",
            "publisher": "Ayuntamiento de Madrid (datos.madrid.es)",
            "source_kind": "government_direct",
            "method": "chrome_browser_download_via_vpn_extension",
            "label": row["label"],
            "year": row["year"],
            "month": row["month"],
            "sha256": sha256(dest),
            "bytes": size,
            "catalog_bytes": expected,
            **{k: entry.get(k) for k in ("content_type", "etag", "last_modified", "final_url") if entry.get(k)},
        }
        dest.with_name(dest.name + ".metadata.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        done += 1
        print(f"  OK {row['save_as']}")
    print(f"\nĐã có trong raw/: {done}/{len(rows)}. Cần tải lại: {len(missing)} (trong đó {len(bad)} file lỗi).")
    for line in bad:
        print("  LỖI", line)
    if missing:
        print("Trong Console Chrome, dán dòng dưới rồi dán lại chrome_download.js:")
        print("window.MADRID_ONLY = " + json.dumps(missing, ensure_ascii=False) + ";")
    return 0 if not missing and not bad else 1


if __name__ == "__main__":
    sys.exit(main())
