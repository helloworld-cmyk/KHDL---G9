from pathlib import Path
import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from .common import normalized
from .config import City

def field(df, *names, required=False, default=pd.NA):
    columns = {normalized(c): c for c in df.columns}
    for name in names:
        if normalized(name) in columns:
            return df[columns[normalized(name)]]
    if required:
        raise ValueError(f"Missing source field {names}; columns: {list(df.columns)}")
    return pd.Series(default, index=df.index)


def text(values) -> pd.Series:
    result = values.astype("string").str.strip()
    return result.mask(result.str.lower().isin(["", "nan", "none", "null", "<na>"]))


def numbers(values):
    # Provider CSV uses a dot as the decimal separator.
    return pd.to_numeric(values, errors="coerce").astype(float)


def flags_join(*values) -> str:
    tokens = set()
    for value in values:
        if isinstance(value, str):
            tokens.update(v for v in value.split(";") if v)
    return ";".join(sorted(tokens))


def read_geo(path: Path) -> gpd.GeoDataFrame:
    if path.suffix.lower() == ".csv":
        df = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
        geometries = shapely.from_wkt(field(df, "geom_wkt", "geometry", required=True).fillna("").to_numpy(), on_invalid="ignore")
        return gpd.GeoDataFrame(df, geometry=geometries, crs="EPSG:4326")
    kwargs = {}
    if path.suffix.lower() == ".gpkg":
        layers = gpd.list_layers(path)["name"].tolist()
        candidates = [n for n in layers if "arstrafik" in normalized(n)]
        if len(candidates) == 1:
            kwargs["layer"] = candidates[0]
        elif len(layers) == 1:
            kwargs["layer"] = layers[0]
        else:
            raise ValueError(f"Ambiguous GeoPackage layers: {layers}; export the intended layer separately")
    result = gpd.read_file(path, **kwargs)
    if result.crs is None:
        raise ValueError("Input GIS has no declared CRS; export it with a verified CRS")
    return result.to_crs(4326)


def base_frame(df, city: City, path: Path):
    out = pd.DataFrame(index=df.index)
    out["city"] = city.name
    out["country"] = city.country
    out["station_id"] = pd.NA
    out["year"] = pd.NA
    out["metric"] = pd.NA
    out["value"] = np.nan
    out["unit"] = "vehicles/day"
    out["source_metric"] = ""
    out["metric_definition"] = ""
    out["direction"] = "unknown"
    out["road_name"] = ""
    out["longitude"] = np.nan
    out["latitude"] = np.nan
    out["geometry_wkt"] = ""
    out["source_url"] = city.source
    parts = path.parts
    out["source_file"] = str(Path(*parts[parts.index("datasets"):])) if "datasets" in parts else path.name
    out["source_record_id"] = [str(i) for i in df.index]
    out["quality_flags"] = ""
    out["measurement_method"] = "provider_published_annual_value"
    out["observed_days"] = np.nan
    out["expected_days"] = np.nan
    out["coverage_ratio"] = np.nan
    out["temporal_basis"] = "provider_definition"
    return out


def add_geometry(out, geo):
    geo = geo.reset_index(drop=True)
    points = geo.geometry.representative_point()
    out["longitude"] = points.x.to_numpy()
    out["latitude"] = points.y.to_numpy()
    out["geometry_wkt"] = geo.geometry.to_wkt().to_numpy()
