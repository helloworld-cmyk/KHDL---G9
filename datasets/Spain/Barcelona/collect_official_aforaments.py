# Usage: python datasets/Spain/Barcelona/collect_official_aforaments.py --years 2024 2025
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import requests

CITY = Path(__file__).resolve().parent
API = "https://opendata-ajuntament.barcelona.cat/data/api/3/action/"


def save(path: Path, content: bytes, url: str, **extra) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_bytes(content)
    part.replace(path)
    metadata = {
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_url": url,
        "sha256": hashlib.sha256(content).hexdigest(),
        "bytes": len(content),
        **extra,
    }
    path.with_name(path.name + ".metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def fetch(session: requests.Session, action: str, params: dict, dest: Path, reuse=False) -> dict:
    sidecar = dest.with_name(dest.name + ".metadata.json")
    expected_url = requests.Request("GET", API + action, params=params).prepare().url
    if reuse and dest.exists() and sidecar.exists():
        metadata = json.loads(sidecar.read_text(encoding="utf-8"))
        content = dest.read_bytes()
        if metadata.get("source_url") != expected_url or metadata.get("sha256") != hashlib.sha256(content).hexdigest():
            raise ValueError(f"Cached source changed: {dest}")
        data = json.loads(content)
        if data.get("success") is not True:
            raise ValueError("Cached API response was not successful")
        return data["result"]
    response = session.get(API + action, params=params, timeout=(15, 45))
    response.raise_for_status()
    data = response.json()
    if data.get("success") is not True:
        raise ValueError(f"Public API error: {data.get('error')}")
    save(dest, response.content, response.url, source_kind="municipal_public_api")
    return data["result"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--years", nargs="+", type=int, default=[2024, 2025])
    parser.add_argument("--snapshot", default=datetime.now(timezone.utc).strftime("%Y%m%d"))
    args = parser.parse_args()
    if not re.fullmatch(r"\d{8}", args.snapshot):
        parser.error("--snapshot must be YYYYMMDD")
    if any(y < 1900 or y > 2100 for y in args.years):
        parser.error("Invalid year")
    out = CITY / "raw" / ("collection_" + args.snapshot)
    session = requests.Session()
    session.headers["User-Agent"] = "HUST-G9-Traffic-Research/0.1"
    catalogs = {}
    for kind, slug in [("values", "aforaments-detall"), ("equipment", "aforaments-descriptiu")]:
        catalogs[kind] = fetch(session, "package_show", {"id": slug}, out / f"catalog_{slug}.json")
    report = {"city": "Barcelona", "snapshot": args.snapshot, "resources": [],
              "annualized": False, "integrated": False,
              "note": "Original monthly day-type values and year-specific equipment; annualization remains separate."}
    for year in sorted(set(args.years)):
        for kind, catalog in catalogs.items():
            resource = next(r for r in catalog["resources"] if r.get("name", "").startswith(str(year)))
            rows, total, offset = [], None, 0
            ids = set()
            while total is None or offset < total:
                params = {"resource_id": resource["id"], "limit": 10000, "offset": offset, "sort": "_id asc"}
                result = fetch(session, "datastore_search", params, out / f"{year}_{kind}_page_{offset}.json", reuse=True)
                if total is None:
                    total = int(result["total"])
                if int(result["total"]) != total:
                    raise ValueError("Source changed during pagination; retry snapshot")
                page = result["records"]
                if not page and offset < total:
                    raise ValueError("Incomplete pagination")
                for row in page:
                    if row["_id"] in ids:
                        raise ValueError("Duplicate DataStore ID across pages")
                    ids.add(row["_id"])
                rows.extend(page)
                offset += len(page)
                print(f"Barcelona {year} {kind}: {offset}/{total}", flush=True)
            if len(rows) != total:
                raise ValueError("Source row count mismatch")
            final = fetch(session, "datastore_search", {"resource_id": resource["id"], "limit": 1},
                          out / f"{year}_{kind}_count_check.json")
            if int(final["total"]) != total:
                raise ValueError("Source changed after pagination")
            fields = list(dict.fromkeys(k for row in rows for k in row))
            stream = io.StringIO(newline="")
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
            dest = out / f"{year}_{kind}.csv"
            url = requests.Request("GET", API + "datastore_search", params={"resource_id": resource["id"]}).prepare().url
            save(dest, stream.getvalue().encode("utf-8-sig"), url,
                 rows=total, transformation="Concatenated raw public DataStore pages; values unchanged")
            report["resources"].append({"year": year, "kind": kind, "rows": total,
                                         "resource_id": resource["id"], "file": str(dest.relative_to(CITY)),
                                         "source_url": url, "unique_ids": len(ids)})
    dest = CITY / "reports" / f"collection_{args.snapshot}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=True), flush=True)


if __name__ == "__main__":
    main()
