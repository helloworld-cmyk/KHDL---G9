"""Readers of the stage 3 artifacts (plan 7.9): F5, F1, city context, F8 and F2.

Every reader follows one pattern (backend/README.md, "Tích hợp artifact mới"): read_table() reads
the parquet or CSV and checks that the required columns exist, that the table has rows, that
`data_version` is one value equal to the fingerprint of the loaded traffic_clean.parquet (else
DataVersionMismatch: the capability is off with reason data_version_mismatch) and that the key is
unique. Column checks then raise ValueError (reason invalid_schema), naming the first bad row.

Readers return per-city frames in serving order. Values keep their pandas types (NaN for a missing
number, None for a missing text); services/tables.py turns them into JSON with null, never 0.
Formats come from the plan (7.1, 7.2, 7.3, 7.8, 3B.9) and were checked on 28/11 against the code on
master that writes them (assets.station_review on the real traffic_clean, assets.f1_cqr,
assets.f1_network, assets.bottleneck, context_crawl build).
"""
from __future__ import annotations

import math
import numbers
from pathlib import Path
from typing import Any, Callable, Iterable

import numpy as np
import pandas as pd
import shapely
from shapely.errors import GEOSException

from .config import FLOW_SCOPES, NETWORK_AADT_WEAK_INTERVAL_OSM_TYPES, YEAR_MAX, YEAR_MIN
from .loaders import ArtifactNotFound, DataVersionMismatch, ReaderContext

GEOMETRY = "_geom"  # shapely geometry of a row (None when unknown); never served as a property


# ---------------------------------------------------------------- shared checks


def check_data_version(frame: pd.DataFrame, context: ReaderContext) -> None:
    versions = sorted({str(v) for v in frame["data_version"].dropna().unique()})
    if len(versions) != 1:
        raise ValueError(f"data_version must be one value, found {versions or 'none'}")
    if versions[0] != context.data_fingerprint:
        raise DataVersionMismatch(f"data_version {versions[0]!r} differs from traffic_clean.parquet "
                                  f"{context.data_fingerprint!r}")


def read_table(path: Path, context: ReaderContext, columns: Iterable[str], key: tuple[str, ...],
               text: Iterable[str] = ()) -> pd.DataFrame:
    """Parquet or CSV -> frame with the required columns, rows, one matching data_version and a
    unique key. CSV `text` columns are read as text, so codes such as "0123" keep their zeros."""
    if path.suffix == ".csv":
        names = [name for name in (*text, "data_version") if name in pd.read_csv(path, nrows=0).columns]
        frame = pd.read_csv(path, encoding="utf-8", float_precision="round_trip",
                            dtype={name: "string" for name in names})
        for name in names:
            frame[name] = frame[name].astype(object).where(frame[name].notna(), None)
    else:
        frame = pd.read_parquet(path)
    return check_table(frame, context, columns, key)


def check_table(frame: pd.DataFrame, context: ReaderContext, columns: Iterable[str],
                key: tuple[str, ...]) -> pd.DataFrame:
    missing = [c for c in columns if c not in frame.columns]
    if missing:
        raise ValueError(f"missing columns {missing}")
    if frame.empty:
        raise ValueError("no rows")
    check_data_version(frame, context)
    if key:  # empty: rows may share every key column (vc_stations keeps layer 2 duplicate_key rows)
        keyed = frame.loc[:, list(key)].astype(object)
        keyed = keyed.where(keyed.notna(), None)
        duplicated = keyed.duplicated(keep="first")
        if duplicated.any():
            raise ValueError(f"duplicated {key} {tuple(keyed.loc[duplicated].iloc[0])}")
    return frame.reset_index(drop=True)


def _first_bad(frame: pd.DataFrame, column: str, bad: Iterable[bool], expected: str) -> None:
    flags = np.fromiter(bad, dtype=bool, count=len(frame))
    if flags.any():
        index = int(np.argmax(flags))
        raise ValueError(f"row {index}: {column} must be {expected}, found {frame[column].iloc[index]!r}")


def _missing(value: Any) -> bool:
    return value is None or (not isinstance(value, (list, tuple, np.ndarray)) and bool(pd.isna(value)))


def text(frame: pd.DataFrame, column: str, nullable: bool = False) -> pd.Series:
    """Non-empty strings. When nullable, a missing or blank value is None."""
    values = frame[column].astype(object)
    if nullable:
        values = values.map(lambda v: None if _missing(v) or (isinstance(v, str) and not v.strip()) else v)
    _first_bad(frame, column, ((not nullable) if _missing(v) else not (isinstance(v, str) and v.strip())
                               for v in values), "a non-empty string" + (" or null" if nullable else ""))
    return values.where(values.map(lambda v: not _missing(v)), None)


def identifier(frame: pd.DataFrame, column: str, nullable: bool = False) -> pd.Series:
    """Ids written as text or as integers (OSM edge and node ids) -> text. A whole float is taken as
    an integer: pandas stores integer ids mixed with None as float64 (node_id of cuts.parquet)."""
    def integral_float(v: Any) -> bool:
        return isinstance(v, numbers.Real) and not isinstance(v, (bool, numbers.Integral)) \
            and math.isfinite(v) and float(v).is_integer() and abs(v) <= 2 ** 53

    def ok(v: Any) -> bool:
        if _missing(v):
            return nullable
        return ((isinstance(v, str) and bool(v.strip())) or integral_float(v)
                or (isinstance(v, numbers.Integral) and not isinstance(v, bool)))

    def convert(v: Any) -> str | None:
        if _missing(v):
            return None
        return str(int(v)) if integral_float(v) else str(v)
    _first_bad(frame, column, (not ok(v) for v in frame[column].astype(object)), "an id (text or integer)")
    return frame[column].astype(object).map(convert)


def number(frame: pd.DataFrame, column: str, minimum: float | None = None, maximum: float | None = None,
           nullable: bool = True) -> pd.Series:
    """Real numbers within [minimum, maximum]; missing and +-Inf become NaN (served as null)."""
    raw = frame[column].astype(object)
    _first_bad(frame, column, (not _missing(v) and (isinstance(v, bool) or not isinstance(v, numbers.Real))
                               for v in raw), "a number")
    numeric = pd.to_numeric(frame[column], errors="coerce").to_numpy(dtype=float, na_value=np.nan)
    values = pd.Series(numeric, index=frame.index).replace([math.inf, -math.inf], np.nan)
    if not nullable:
        _first_bad(frame, column, values.isna(), "a finite number")
    expected = f"between {minimum} and {maximum}" if maximum is not None else f">= {minimum}"
    if minimum is not None:
        _first_bad(frame, column, (values < minimum).fillna(False), expected)
    if maximum is not None:
        _first_bad(frame, column, (values > maximum).fillna(False), expected)
    return values


def integer(frame: pd.DataFrame, column: str, minimum: int | None = None, maximum: int | None = None,
            nullable: bool = True) -> pd.Series:
    values = number(frame, column, minimum, maximum, nullable)
    _first_bad(frame, column, (values.notna() & (values != values.round())), "an integer")
    return values.astype("Int64")


TRUE_TEXT = {"true", "1", "yes"}
FALSE_TEXT = {"false", "0", "no"}


def flag(frame: pd.DataFrame, column: str, nullable: bool = True, osm: bool = False) -> pd.Series:
    """Booleans; CSV text true/false/1/0/yes/no is accepted. osm=True: any other OSM tag value
    (bridge=viaduct, tunnel=building_passage) means the tag is set, so True."""
    def convert(v: Any) -> Any:
        if _missing(v):
            return None
        if isinstance(v, (bool, np.bool_)):
            return bool(v)
        if isinstance(v, str) and v.strip().lower() in TRUE_TEXT | FALSE_TEXT:
            return v.strip().lower() in TRUE_TEXT
        if isinstance(v, numbers.Integral) and v in (0, 1):
            return bool(v)
        if osm and isinstance(v, str) and v.strip():
            return True
        return "bad"
    values = frame[column].astype(object).map(convert)
    _first_bad(frame, column, ((v == "bad") if v is not None else not nullable for v in values),
               "true or false" + (" or null" if nullable else ""))
    return values


def choice(frame: pd.DataFrame, column: str, allowed: Iterable[str], nullable: bool = False) -> pd.Series:
    allowed = tuple(allowed)
    values = frame[column].astype(object)
    _first_bad(frame, column, ((not nullable) if _missing(v) else v not in allowed for v in values),
               f"one of {list(allowed)}" + (" or null" if nullable else ""))
    return values.where(values.map(lambda v: not _missing(v)), None)


def codes(frame: pd.DataFrame, column: str) -> pd.Series:
    """Signal codes: a list of text or one ';'-separated text (as quality_flags); missing -> []."""
    def convert(v: Any) -> Any:
        if isinstance(v, (list, tuple, np.ndarray)):
            items = [str(x).strip() for x in v if isinstance(x, str)]
            return items if len(items) == len(v) else None
        if _missing(v):
            return []
        if isinstance(v, str):
            return [part.strip() for part in v.split(";") if part.strip()]
        return None
    values = frame[column].astype(object).map(convert)
    _first_bad(frame, column, values.isna(), "a list of codes or ';'-separated codes")
    return values


def year(frame: pd.DataFrame) -> pd.Series:
    return integer(frame, "year", YEAR_MIN, YEAR_MAX, nullable=False)


def lon_lat(frame: pd.DataFrame, nullable: bool = True) -> tuple[pd.Series, pd.Series]:
    return (number(frame, "lon", -180, 180, nullable), number(frame, "lat", -90, 90, nullable))


def points(lon: pd.Series, lat: pd.Series) -> np.ndarray:
    known = (lon.notna() & lat.notna()).to_numpy()
    out = np.full(len(lon), None, dtype=object)
    out[known] = shapely.points(lon.to_numpy()[known], lat.to_numpy()[known])
    return out


def wkb_geometry(frame: pd.DataFrame) -> np.ndarray:
    """`geometry` as WKB (GeoParquet or plain parquet, EPSG:4326) -> shapely geometries."""
    raw = frame["geometry"].astype(object).to_numpy()
    out = np.full(len(raw), None, dtype=object)
    known = np.fromiter((not _missing(value) for value in raw), dtype=bool, count=len(raw))
    for index in np.flatnonzero(known):
        if not isinstance(raw[index], (bytes, bytearray, memoryview)):
            raise ValueError(f"row {index}: geometry must be WKB bytes (EPSG:4326)")
    values = np.array([bytes(value) for value in raw[known]], dtype=object)
    try:
        # One vectorised call: decoding row by row takes ~20 s for London's 384k F1 edges.
        out[known] = shapely.from_wkb(values)
    except (GEOSException, TypeError, ValueError):
        for index in np.flatnonzero(known):  # find the bad row for the message
            try:
                shapely.from_wkb(bytes(raw[index]))
            except (GEOSException, TypeError, ValueError) as exc:
                raise ValueError(f"row {index}: geometry is not valid WKB ({exc})") from None
        raise
    bounds = shapely.bounds(out)
    outside = ~np.isnan(bounds[:, 0]) & ((bounds[:, [0, 2]] < -180).any(axis=1) | (bounds[:, [0, 2]] > 180).any(axis=1)
                                         | (bounds[:, [1, 3]] < -90).any(axis=1) | (bounds[:, [1, 3]] > 90).any(axis=1))
    if outside.any():
        raise ValueError(f"row {int(np.argmax(outside))}: geometry outside EPSG:4326 degrees")
    return out


def by_city(table: pd.DataFrame, order: list[str], key: Callable[[str], str] = lambda c: c
            ) -> dict[str, pd.DataFrame]:
    ordered = table.sort_values(order, kind="mergesort", na_position="last")
    return {key(city): group.reset_index(drop=True) for city, group in ordered.groupby("city", sort=True)}


# ---------------------------------------------------------------- F5 (plan 7.1)

MUC_TIN_CAY = ("khong_nen_dung", "dung_duoc_co_ghi_chu", "tin_cay", "chua_du_thong_tin")
STATION_REVIEW_COLUMNS = ("city", "location_id", "year", "metric_type", "lon", "lat", "osm_type", "signals",
                          "signals_checked", "months_covered", "coverage_ratio", "yoy_log_change",
                          "city_median_log_change", "yoy_robust_z", "muc_tin_cay", "can_kiem_tra", "ly_do",
                          "data_version")


def read_station_review(path: Path, context: ReaderContext) -> dict[str, pd.DataFrame]:
    """outputs/quality/station_review.parquet: one row per (city, location_id, year)."""
    frame = read_table(path, context, STATION_REVIEW_COLUMNS, ("city", "location_id", "year"))
    lon, lat = lon_lat(frame)
    table = pd.DataFrame({
        "city": text(frame, "city"), "location_id": identifier(frame, "location_id"), "year": year(frame),
        "metric_type": text(frame, "metric_type"), "osm_type": text(frame, "osm_type", nullable=True),
        "signals": codes(frame, "signals"), "signals_checked": codes(frame, "signals_checked"),
        "months_covered": integer(frame, "months_covered", 0, 12),
        "coverage_ratio": number(frame, "coverage_ratio", 0, 1),
        "yoy_log_change": number(frame, "yoy_log_change"),
        "city_median_log_change": number(frame, "city_median_log_change"),
        "yoy_robust_z": number(frame, "yoy_robust_z"),
        "muc_tin_cay": choice(frame, "muc_tin_cay", MUC_TIN_CAY),
        "can_kiem_tra": flag(frame, "can_kiem_tra", nullable=False),
        "ly_do": text(frame, "ly_do", nullable=True), "lon": lon, "lat": lat,
    })
    table[GEOMETRY] = points(lon, lat)
    return by_city(table, ["year", "location_id"])


def read_city_review(path: Path, context: ReaderContext) -> dict[str, list[dict]]:
    """outputs/quality/city_review.csv: one row per (city, year). Plan 7.1 lists the content but not
    the column names, so every column but data_version is served as written."""
    frame = read_table(path, context, ("city", "year", "data_version"), ("city", "year"), text=("city",))
    table = frame.drop(columns=["data_version"]).assign(city=text(frame, "city"), year=year(frame))
    for column in table.columns:
        if column not in ("city", "year"):
            values = table[column].astype(object)
            _first_bad(table, column, (not _missing(v) and not isinstance(v, (str, numbers.Real, bool, np.bool_))
                                       for v in values), "a text, number or boolean")
    table = table.sort_values(["city", "year"], kind="mergesort")
    rows = table.astype(object).where(table.notna(), None).to_dict("records")
    out: dict[str, list[dict]] = {}
    for row in rows:
        out.setdefault(row["city"], []).append({k: (v.item() if isinstance(v, np.generic) else v)
                                                for k, v in row.items()})
    return out


# ---------------------------------------------------------------- F1 (plan 7.8)

NETWORK_AADT_COLUMNS = ("edge_id", "osm_type", "trong_pham_vi", "predicted_aadt", "q10", "q90", "model_version",
                        "data_version")


def read_network_aadt(folder: Path, context: ReaderContext) -> dict[str, pd.DataFrame]:
    """outputs/network_aadt/<city>.parquet, one row per edge of the road network N0. Keyed by the
    file name in lower case, so <city> may be written Vienna or vienna. Other parquet files of the
    folder are skipped: assets.f1_cqr writes cqr_fixed_test_predictions.parquet next to the city
    files. The plan lists no geometry column; an optional `geometry` (WKB, EPSG:4326, as in N0) is
    served when present. khoang_kem_tin_cay marks in-scope edges of a road type whose interval
    covers clearly less than 80% (config.NETWORK_AADT_WEAK_INTERVAL_OSM_TYPES)."""
    out: dict[str, pd.DataFrame] = {}
    paths = sorted(folder.glob("*.parquet"))
    for path in paths:
        if context.cities is not None and path.stem.casefold() not in context.cities:
            continue
        try:
            frame = read_table(path, context, NETWORK_AADT_COLUMNS, ("edge_id",))
            table = pd.DataFrame({
                "edge_id": identifier(frame, "edge_id"), "osm_type": text(frame, "osm_type", nullable=True),
                "trong_pham_vi": flag(frame, "trong_pham_vi", nullable=False),
                "predicted_aadt": number(frame, "predicted_aadt", 0), "q10": number(frame, "q10", 0),
                "q90": number(frame, "q90", 0), "model_version": text(frame, "model_version", nullable=True),
            })
            # Optional (PREREG_F1, 5/12): files written before it have no column, read as false.
            table["do_tin_cay_thap"] = (flag(frame, "do_tin_cay_thap", nullable=False)
                                        if "do_tin_cay_thap" in frame.columns else False)
            table["khoang_kem_tin_cay"] = (table["trong_pham_vi"].astype(bool)
                                           & table["osm_type"].isin(NETWORK_AADT_WEAK_INTERVAL_OSM_TYPES))
            table[GEOMETRY] = (wkb_geometry(frame) if "geometry" in frame.columns
                               else np.full(len(frame), None, dtype=object))
        except ValueError as exc:  # DataVersionMismatch included: keep its class, name the file
            raise type(exc)(f"{path.name}: {exc}") from None
        if path.stem.casefold() in out:
            raise ValueError(f"two files for city {path.stem!r}")
        # Highest prediction first so that a limit keeps the main roads; out-of-scope edges (null) last.
        out[path.stem.casefold()] = (table.sort_values("edge_id", kind="mergesort")
                                     .sort_values("predicted_aadt", ascending=False, kind="mergesort",
                                                  na_position="last")
                                     .reset_index(drop=True))
    if not out:
        raise ArtifactNotFound(f"no <city>.parquet named after a city of traffic_clean "
                               f"(found {[p.name for p in paths]})")
    return out


# ---------------------------------------------------------------- city context (plan 3B.9, 7.6)

CONTEXT_CODES = ("nuts2", "nuts3", "uk_lad", "uk_itl3")
# column -> (minimum, maximum); temperature may be negative
CONTEXT_NUMBERS = {
    "fuel_petrol_eur_l": (0, None), "fuel_diesel_eur_l": (0, None), "fuel_petrol_real": (0, None),
    "fuel_diesel_real": (0, None), "cars_stock": (0, None), "cars_per_1000": (0, None), "population": (0, None),
    "gdp_meur": (0, None), "gdp_per_capita_real": (0, None), "no2_mean_ugm3": (0, None),
    "no2_n_stations": (0, None), "rain_days_1mm": (0, 366), "snow_days": (0, 366), "temp_mean_c": (None, None),
}
CONTEXT_SCOPES = ("vehicles_scope", "pop_scope", "gdp_scope")
SCOPE_VALUES = ("city", "nuts3", "nuts2", "uk_lad", "country")
# Backup work (D2 lockdown index, holidays): blank or absent when nobody did it
CONTEXT_OPTIONAL = {"stringency_mean": (0, 100), "stringency_mean_workday": (0, 100), "days_ge_70": (0, 366),
                    "holidays_workday": (0, 366)}
CONTEXT_COLUMNS = ("city", "country", "year", *CONTEXT_CODES, *CONTEXT_NUMBERS, *CONTEXT_SCOPES, "snapshot_date",
                   "data_version")
CONTEXT_YEAR_FIELDS = ("year", *CONTEXT_NUMBERS, *CONTEXT_SCOPES, *CONTEXT_OPTIONAL, "snapshot_date")


def read_city_year_context(path: Path, context: ReaderContext) -> dict[str, dict]:
    """city_year_context.csv (3B.9): one row per city x year; an empty cell stays null."""
    frame = read_table(path, context, CONTEXT_COLUMNS, ("city", "year"),
                       text=("city", "country", *CONTEXT_CODES, *CONTEXT_SCOPES, "snapshot_date"))
    table = pd.DataFrame({"city": text(frame, "city"), "country": text(frame, "country"), "year": year(frame)})
    for column in CONTEXT_CODES:
        table[column] = text(frame, column, nullable=True)
    for column, (low, high) in {**CONTEXT_NUMBERS, **CONTEXT_OPTIONAL}.items():
        table[column] = number(frame, column, low, high) if column in frame.columns else np.nan
    for column in CONTEXT_SCOPES:
        table[column] = choice(frame, column, SCOPE_VALUES, nullable=True)
    table["snapshot_date"] = text(frame, "snapshot_date", nullable=True)
    out = {}
    for city, group in table.sort_values(["city", "year"], kind="mergesort").groupby("city", sort=True):
        latest = group.iloc[::-1]
        codes_ = {c: next((v for v in latest[c] if v is not None), None) for c in CONTEXT_CODES}
        countries = set(group["country"])
        if len(countries) != 1:
            raise ValueError(f"{city}: more than one country {sorted(countries)}")
        out[city] = {"city": city, "country": countries.pop(), **codes_,
                     "years": group.loc[:, list(CONTEXT_YEAR_FIELDS)].reset_index(drop=True)}
    return out


# ---------------------------------------------------------------- F8 (plan 7.3)

VC_STATION_COLUMNS = ("city", "location_id", "year", "metric_type", "direction", "flow_scope", "lon", "lat",
                      "osm_type", "edge_id", "lanes_used", "lanes_imputed", "capacity_vph", "k", "peak_vph",
                      "vc_doan", "co_den", "vc_co_den", "vc_rank_city", "data_version")


def read_bottleneck_stations(path: Path, context: ReaderContext) -> dict[str, pd.DataFrame]:
    """outputs/bottleneck/vc_stations.parquet: V/C at counting stations (F8 M1), one row per row of
    traffic_clean. Rows may share (city, location_id, year, metric_type, direction): assets.bottleneck
    keeps the layer 2 rows flagged duplicate_key (3 266 AADT and AAWT rows of Madrid in the frozen
    data), and /traffic serves them too."""
    frame = read_table(path, context, VC_STATION_COLUMNS, ())
    lon, lat = lon_lat(frame)
    table = pd.DataFrame({
        "city": text(frame, "city"), "location_id": identifier(frame, "location_id"), "year": year(frame),
        "metric_type": text(frame, "metric_type"), "direction": text(frame, "direction"),
        "flow_scope": choice(frame, "flow_scope", FLOW_SCOPES), "osm_type": text(frame, "osm_type", nullable=True),
        "edge_id": identifier(frame, "edge_id", nullable=True), "lanes_used": number(frame, "lanes_used", 0),
        "lanes_imputed": flag(frame, "lanes_imputed"), "capacity_vph": number(frame, "capacity_vph", 0),
        "k": number(frame, "k", 0, 1), "peak_vph": number(frame, "peak_vph", 0),
        "vc_doan": number(frame, "vc_doan", 0), "co_den": flag(frame, "co_den"),
        "vc_co_den": number(frame, "vc_co_den", 0), "vc_rank_city": integer(frame, "vc_rank_city", 1),
        "lon": lon, "lat": lat,
    })
    table[GEOMETRY] = points(lon, lat)
    return by_city(table, ["year", "location_id", "metric_type", "direction"])


BIEN_THE = ("chi_doan", "co_nut")
CUT_COLUMNS = ("city", "cut_id", "zone_pair", "bien_the", "osm_type", "bridge", "tunnel", "capacity_vph",
               "has_counter", "observed_peak_vph", "data_version", "geometry")


def read_bottleneck_cuts(path: Path, context: ReaderContext) -> dict[str, pd.DataFrame]:
    """outputs/bottleneck/cuts.parquet: elements (edge or node) of the minimum cuts (F8 M2, M2b)."""
    raw = pd.read_parquet(path)
    if "edge_id" not in raw.columns and "node_id" not in raw.columns:
        raise ValueError("missing columns: one of edge_id, node_id")
    for column in ("edge_id", "node_id"):
        if column not in raw.columns:
            raw[column] = None
    frame = check_table(raw, context, CUT_COLUMNS, ("city", "cut_id", "bien_the", "edge_id", "node_id"))
    table = pd.DataFrame({
        "city": text(frame, "city"), "cut_id": identifier(frame, "cut_id"), "zone_pair": text(frame, "zone_pair"),
        "bien_the": choice(frame, "bien_the", BIEN_THE), "edge_id": identifier(frame, "edge_id", nullable=True),
        "node_id": identifier(frame, "node_id", nullable=True), "osm_type": text(frame, "osm_type", nullable=True),
        "bridge": flag(frame, "bridge", osm=True), "tunnel": flag(frame, "tunnel", osm=True),
        "capacity_vph": number(frame, "capacity_vph", 0), "has_counter": flag(frame, "has_counter"),
        "observed_peak_vph": number(frame, "observed_peak_vph", 0),
    })
    _first_bad(table, "edge_id", table["edge_id"].isna() & table["node_id"].isna(), "set when node_id is null")
    table[GEOMETRY] = wkb_geometry(frame)
    return by_city(table, ["zone_pair", "bien_the", "cut_id", "edge_id", "node_id"])


NODE_COLUMNS = ("city", "node_id", "lon", "lat", "node_type", "n_pha", "y_critical", "y_critical_q10",
                "max_vc_doan_vao", "nguon_luu_luong", "nut_co_chai_an", "data_version")


def read_bottleneck_nodes(path: Path, context: ReaderContext) -> dict[str, pd.DataFrame]:
    """outputs/bottleneck/nodes.parquet: signalised nodes with their critical ratio Y (F8 M3)."""
    frame = read_table(path, context, NODE_COLUMNS, ("city", "node_id"))
    lon, lat = lon_lat(frame, nullable=False)
    table = pd.DataFrame({
        "city": text(frame, "city"), "node_id": identifier(frame, "node_id"),
        "node_type": text(frame, "node_type", nullable=True), "n_pha": integer(frame, "n_pha", 1),
        "y_critical": number(frame, "y_critical", 0), "y_critical_q10": number(frame, "y_critical_q10", 0),
        "max_vc_doan_vao": number(frame, "max_vc_doan_vao", 0),
        "nguon_luu_luong": choice(frame, "nguon_luu_luong", ("do_that", "f1")),
        "nut_co_chai_an": choice(frame, "nut_co_chai_an", ("chac", "co_the"), nullable=True),
        "lon": lon, "lat": lat,
    })
    table[GEOMETRY] = points(lon, lat)
    # strongest Y first; nodes without Y last
    table["_y"] = -table["y_critical"]
    tables = by_city(table, ["_y", "node_id"])
    return {city: t.drop(columns=["_y"]) for city, t in tables.items()}


# ---------------------------------------------------------------- F2 (plan 7.2)

ALLOCATION_COLUMNS = ("city", "tang", "km", "ty_le_km", "n_may_hien_co", "sd_aadt", "nguon_sd", "n_nen_them",
                      "phuong_sai_giam", "data_version")


def read_placement_allocation(path: Path, context: ReaderContext) -> dict[str, pd.DataFrame]:
    """outputs/placement/allocation.csv: W_h, S_h, n_h of each road tier (F2 part 1), in file order."""
    frame = read_table(path, context, ALLOCATION_COLUMNS, ("city", "tang"), text=("city", "tang", "nguon_sd"))
    table = pd.DataFrame({
        "city": text(frame, "city"), "tang": text(frame, "tang"), "km": number(frame, "km", 0),
        "ty_le_km": number(frame, "ty_le_km", 0, 1, nullable=False),
        "n_may_hien_co": integer(frame, "n_may_hien_co", 0, nullable=False),
        "sd_aadt": number(frame, "sd_aadt", 0, nullable=False),
        "nguon_sd": choice(frame, "nguon_sd", ("thanh_pho", "gop")),
        "n_nen_them": integer(frame, "n_nen_them", 0, nullable=False),
        "phuong_sai_giam": number(frame, "phuong_sai_giam"),
    })
    return {city: group.reset_index(drop=True) for city, group in table.groupby("city", sort=True)}


CANDIDATE_COLUMNS = ("city", "edge_id", "tang", "osm_type", "length_m", "lon", "lat", "khoang_trong_dac_trung",
                     "khoang_trong_dia_ly", "bat_dinh", "diem", "hang", "ly_do", "data_version")


def read_placement_candidates(path: Path, context: ReaderContext) -> dict[str, pd.DataFrame]:
    """outputs/placement/candidates.parquet: best candidate segments of each city (F2 part 2). The
    backend re-ranks them, so lon/lat are required for the minimum distance."""
    frame = read_table(path, context, CANDIDATE_COLUMNS, ("city", "edge_id"))
    lon, lat = lon_lat(frame, nullable=False)
    table = pd.DataFrame({
        "city": text(frame, "city"), "edge_id": identifier(frame, "edge_id"), "tang": text(frame, "tang"),
        "osm_type": text(frame, "osm_type", nullable=True), "length_m": number(frame, "length_m", 0),
        "khoang_trong_dac_trung": number(frame, "khoang_trong_dac_trung", 0),
        "khoang_trong_dia_ly": number(frame, "khoang_trong_dia_ly", 0),
        "bat_dinh": number(frame, "bat_dinh", 0), "diem": number(frame, "diem", 0),
        "hang": integer(frame, "hang", 1), "ly_do": text(frame, "ly_do", nullable=True), "lon": lon, "lat": lat,
    })
    table[GEOMETRY] = wkb_geometry(frame) if "geometry" in frame.columns else points(lon, lat)
    return by_city(table, ["edge_id"])


EXTENSION_READERS: dict[str, Callable[[Path, ReaderContext], Any]] = {
    "station_review": read_station_review,
    "city_review": read_city_review,
    "network_aadt": read_network_aadt,
    "city_year_context": read_city_year_context,
    "bottleneck_stations": read_bottleneck_stations,
    "bottleneck_cuts": read_bottleneck_cuts,
    "bottleneck_nodes": read_bottleneck_nodes,
    "placement_allocation": read_placement_allocation,
    "placement_candidates": read_placement_candidates,
}
