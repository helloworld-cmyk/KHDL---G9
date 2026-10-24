import json
import re
import unicodedata
from pathlib import Path
from .config import City
from .network import provenance, write_json, sha256

class NeedsInput(RuntimeError):
    pass


def source_files(path):
    if path.suffix.lower() != '.json':
        return [path]
    manifest = json.loads(path.read_text(encoding='utf-8'))
    files = []
    for entry in manifest['files']:
        name = entry['filename']
        if Path(name).name != name:
            raise ValueError('Source manifest filenames must stay in the raw folder')
        file = path.parent / name
        if not file.is_file() or sha256(file) != entry['sha256']:
            raise ValueError(f'Missing or changed source file: {name}')
        files.append(file)
    if not files:
        raise ValueError('Empty source manifest')
    return files


def normalized(value) -> str:
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().lower())


def save_features(path: Path, features: list, source: str, **metadata) -> Path:
    write_json(path, {"type": "FeatureCollection", "features": features})
    provenance(path, source, **metadata)
    return path


def imported_input(root: Path, city: City) -> Path | None:
    config = city.folder(root) / "raw" / "manual_input.json"
    if config.exists():
        candidate = city.folder(root) / "raw" / json.loads(config.read_text(encoding="utf-8"))["filename"]
        if not candidate.is_file():
            raise FileNotFoundError(candidate)
        return candidate
    return None


def locate(root, city):
    manual = imported_input(root, city)
    if manual:
        return manual
    raw = city.folder(root) / "raw"
    active = raw / "active_input.json"
    if active.exists():
        filename = json.loads(active.read_text(encoding="utf-8"))["filename"]
        if Path(filename).name != filename or not (raw / filename).is_file():
            raise ValueError(f"Invalid or missing active input for {city.name}")
        return raw / filename
    names = ["dft_aadf.csv", "dft_aadf_api.csv"] if city.country == "United Kingdom" else {
        "malmo": ["traffic_measurements.csv", "traffic_measurements.geojson"],
        "zurich": ["traffic_hourly_2024.csv"], "geneva": ["traffic_counts.geojson"],
        "stockholm": ["annual_traffic.geojson"],
        "helsinki": ["hki_liikennemaarat.csv"],
        "luxembourg": ["donneestrafic-2023.xlsx", "donneestrafic-2023.csv"],
        "amsterdam": ["traffic_model.geojson"],
        "oslo": ["annual_traffic.csv"],
        "lisbon": ["trafegoall.csv"],
        "barcelona": ["weekday_traffic.geojson"],
        "madrid": ["hourly_traffic.csv"],
        "valencia": ["monthly_traffic.geojson"],
    }[city.key]
    for name in names:
        if (raw / name).exists():
            return raw / name
    if city.key == 'madrid':
        archives = sorted(raw.glob('*2024*.zip'))
        if archives:
            return archives[0]
    raise NeedsInput(f"No local source for {city.name}. Run download, or import an official provider file.")
