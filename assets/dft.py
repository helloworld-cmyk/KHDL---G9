import zipfile
from pathlib import Path
import pandas as pd
import numpy as np
from shapely.geometry import Point
from assets.config import City, DFT_API, DFT_ZIP
from assets.common import normalized
from assets.network import Client, provenance, sha256
from assets.data_utils import base_frame, field, text, numbers

def collect_uk(root: Path, cities: list[City], client: Client, method: str) -> dict[str, Path]:
    if method == "api":
        result = {}
        for city in cities:
            raw = city.folder(root) / "raw"
            dest = raw / "dft_aadf_api.csv"
            if dest.exists() and not client.refresh:
                side=dest.with_name(dest.name+'.metadata.json')
                import json
                meta=json.loads(side.read_text(encoding='utf-8')) if side.exists() else {}
                if set(city.years).issubset(meta.get('years', [])):
                    result[city.key] = dest
                    continue
            rows = []
            for year in city.years:
                page, expected, seen_ids = 1, None, set()
                while True:
                    params = {"page[size]": 1000, "page[number]": page, "filter[year]": year}
                    params["filter[region_id]" if city.key == "london" else "filter[local_authority_id]"] = 6 if city.key == "london" else city.authority
                    data = client.json(DFT_API, params, raw / "api_pages" / f"{year}_{page:04}.json")
                    batch = data.get("data", [])
                    expected = int(data["total"]) if expected is None else expected
                    for row in batch:
                        if int(row["year"]) != year or int(row["region_id"] if city.key == "london" else row["local_authority_id"]) != (6 if city.key == "london" else city.authority):
                            raise RuntimeError("DfT did not apply the requested city/year filter")
                        if row["id"] in seen_ids:
                            raise RuntimeError("DfT pagination repeated a record")
                        seen_ids.add(row["id"])
                    rows.extend(batch)
                    if not data.get("next_page_url"):
                        if len(seen_ids) != expected:
                            raise RuntimeError(f"Incomplete DfT API result for {year}: {len(seen_ids)}/{expected}")
                        break
                    if not batch:
                        raise RuntimeError("DfT returned an empty intermediate page")
                    page += 1
            raw.mkdir(parents=True, exist_ok=True)
            pd.DataFrame(rows).to_csv(dest, index=False, encoding="utf-8-sig")
            provenance(dest, DFT_API, city=city.name, years=list(city.years), method="paginated_API")
            result[city.key] = dest
        return result

    archive = client.download(DFT_ZIP, root / "datasets" / "_shared" / "dft" / "raw" / "dft_traffic_counts_aadf.zip")
    result = {city.key: city.folder(root) / "raw" / "dft_aadf.csv" for city in cities}
    import json
    def outdated(city):
        dest=result[city.key];side=dest.with_name(dest.name+'.metadata.json')
        meta=json.loads(side.read_text(encoding='utf-8')) if side.exists() else {}
        return client.refresh or not dest.exists() or not set(city.years).issubset(meta.get('years', []))
    pending = [c for c in cities if outdated(c)]
    if not pending:
        return result
    parts = {c.key: result[c.key].with_suffix(".csv.part") for c in pending}
    counts = dict.fromkeys(parts, 0)
    for dest in parts.values():
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("", encoding="utf-8")
    with zipfile.ZipFile(archive) as z:
        candidates = [n for n in z.namelist() if Path(n).name.lower() == "dft_traffic_counts_aadf.csv"]
        if len(candidates) != 1:
            raise RuntimeError("Cannot identify the AADF CSV in the provider ZIP")
        with z.open(candidates[0]) as stream:
            for chunk in pd.read_csv(stream, chunksize=100_000, dtype=str):
                columns = {normalized(c): c for c in chunk.columns}
                year = pd.to_numeric(chunk[columns["year"]], errors="coerce")
                for city in pending:
                    # London is a region; the other five are individual authorities.
                    field, value = ("regionname", "London") if city.key == "london" else ("localauthorityname", {"glasgow": "Glasgow City", "edinburgh": "City of Edinburgh"}.get(city.key, city.name))
                    keep = chunk[columns[field]].eq(value) & year.isin(city.years)
                    subset = chunk.loc[keep]
                    if not subset.empty:
                        subset.to_csv(parts[city.key], mode="a", header=counts[city.key] == 0, index=False, encoding="utf-8")
                        counts[city.key] += len(subset)
    for city in pending:
        if not counts[city.key]:
            raise RuntimeError(f"No provider rows found for {city.name}")
        parts[city.key].replace(result[city.key])
        provenance(result[city.key], DFT_ZIP, method="provider_ZIP_subset", input_sha256=sha256(archive),
                   input_archive=str(archive.relative_to(root)), city=city.name, years=list(city.years), rows=counts[city.key])
    return result


def prepare_uk(path: Path, city: City):
    df = pd.read_csv(path, dtype=str, encoding="utf-8-sig").reset_index(drop=True)
    raw_rows = len(df)
    column_names = {normalized(c) for c in df.columns}
    if city.key == "london":
        if "regionname" in column_names:
            selected = field(df, "region_name").eq("London")
        else:
            selected = numbers(field(df, "region_id", required=True)).eq(6)
    elif "localauthorityname" in column_names:
        label = {"glasgow": "Glasgow City", "edinburgh": "City of Edinburgh"}.get(city.key, city.name)
        selected = field(df, "local_authority_name").eq(label)
    else:
        selected = numbers(field(df, "local_authority_id", required=True)).eq(city.authority)
    df = df.loc[selected].reset_index(drop=True)
    if df.empty:
        raise ValueError(f"No DfT records for the requested administrative area: {city.name}")
    out = base_frame(df, city, path)
    out["station_id"] = text(field(df, "count_point_id", required=True))
    out["year"] = field(df, "year", required=True)
    out["road_name"] = text(field(df, "road_name"))
    out["longitude"] = numbers(field(df, "longitude", required=True))
    out["latitude"] = numbers(field(df, "latitude", required=True))
    out["geometry_wkt"] = [Point(x, y).wkt if np.isfinite(x) and np.isfinite(y) else "" for x, y in zip(out.longitude, out.latitude)]
    # AADF counts both directions together.
    out["direction"] = "both"
    out["junction_start"] = text(field(df, "start_junction_road_name"))
    out["junction_end"] = text(field(df, "end_junction_road_name"))
    out["measurement_method"] = text(field(df, "estimation_method_detailed", "estimation_method"))
    out["quality_flags"] = "provider_estimated_or_counted;coverage_not_reported"
    records = []
    for source, metric, definition in [
        ("all_motor_vehicles", "AADT", "Annual average daily motor-vehicle flow, both directions"),
        ("all_hgvs", "TR_AADT", "Annual average daily heavy goods vehicle flow, both directions"),
        ("two_wheeled_motor_vehicles", "2W_AADT", "Annual average daily motorized two-wheel flow, both directions"),
    ]:
        part = out.copy()
        part["metric"], part["source_metric"], part["metric_definition"] = metric, source, definition
        part["value"] = numbers(field(df, source, required=True))
        records.append(part)
    return pd.concat(records, ignore_index=True), {"raw_rows": raw_rows, "selected_city_rows": len(df)}
