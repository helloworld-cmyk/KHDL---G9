"""F2 counter placement (plan 7.2): /placement/allocation and /placement/candidates."""
from __future__ import annotations

import math
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from ..config import PLACEMENT_MIN_DISTANCE_KM
from ..errors import ApiError, ErrorCode
from ..schemas import PlacementAllocationResponse, PlacementCandidatesResponse
from . import envelope_fields, require_capability
from .tables import city_table, features, records

if TYPE_CHECKING:
    from ..loaders import DataStore

ALLOCATION_FIELDS = ("tang", "km", "ty_le_km", "n_may_hien_co", "sd_aadt", "nguon_sd", "n_nen_them",
                     "phuong_sai_giam")
CANDIDATE_PROPERTIES = ("city", "edge_id", "tang", "osm_type", "length_m", "khoang_trong_dac_trung",
                        "khoang_trong_dia_ly", "bat_dinh", "diem", "hang", "ly_do", "lon", "lat")
COMPONENTS = ("khoang_trong_dac_trung", "khoang_trong_dia_ly", "bat_dinh")
EARTH_RADIUS_KM = 6371.0088


def allocate(tiers: pd.DataFrame, n: int) -> np.ndarray:
    """Counters to add per tier for a budget n (plan 7.2 part 1). V = sum W_h^2 S_h^2 / n_h; each
    counter goes where V drops most (incremental Neyman), but tiers with fewer than 2 counters
    come first, fewest counters then largest W_h S_h. A tier of zero length or zero spread gains
    nothing and only receives counters when every tier is like that. The result sums to n."""
    weight = (tiers["ty_le_km"].to_numpy(dtype=float) * tiers["sd_aadt"].to_numpy(dtype=float)) ** 2
    counts = tiers["n_may_hien_co"].to_numpy(dtype=np.int64)
    added = np.zeros(len(tiers), dtype=np.int64)
    useful = weight > 0
    order = np.arange(len(tiers))  # file order breaks ties
    for _ in range(n):
        current = counts + added
        low = useful & (current < 2)
        if low.any():
            pick = min(np.flatnonzero(low), key=lambda i: (current[i], -weight[i], order[i]))
        else:
            pool = np.flatnonzero(useful) if useful.any() else order
            gain = {i: (weight[i] / current[i] - weight[i] / (current[i] + 1)) if current[i] else math.inf
                    for i in pool}
            pick = min(pool, key=lambda i: (-gain[i], order[i]))
        added[pick] += 1
    return added


def variance_drop(tiers: pd.DataFrame, added: np.ndarray) -> list[float | None]:
    weight = (tiers["ty_le_km"].to_numpy(dtype=float) * tiers["sd_aadt"].to_numpy(dtype=float)) ** 2
    counts = tiers["n_may_hien_co"].to_numpy(dtype=np.int64)
    return [None if c == 0 else float(w * (1 / c - 1 / (c + a))) for w, c, a in zip(weight, counts, added)]


def get_placement_allocation(store: DataStore, city: str, n: int | None) -> PlacementAllocationResponse:
    """Allocation of the artifact (n omitted) or recomputed for the budget n from W_h, S_h, n_h."""
    store.city_frame(city)
    require_capability(store, "placement")
    tiers = city_table(store.artifacts["placement_allocation"], city, "allocation")
    if n is not None:
        added = allocate(tiers, n)
        tiers = tiers.assign(n_nen_them=added, phuong_sai_giam=variance_drop(tiers, added))
    rows = records(tiers, ALLOCATION_FIELDS)
    return PlacementAllocationResponse(**envelope_fields(), data={
        "city": city, "n": int(sum(row["n_nen_them"] for row in rows)), "rows": rows})


def scores(rows: pd.DataFrame, weights: dict[str, float]) -> pd.Series:
    """Weighted mean of the component scores a row has (bat_dinh may be missing, plan 7.2)."""
    total = pd.Series(0.0, index=rows.index)
    used = pd.Series(0.0, index=rows.index)
    for column, weight in weights.items():
        present = rows[column].notna()
        total += rows[column].fillna(0.0) * weight
        used += present * weight
    return (total / used).where(used > 0)


def distance_km(lon: float, lat: float, lons: np.ndarray, lats: np.ndarray) -> np.ndarray:
    lon1, lat1, lon2, lat2 = map(np.radians, (lon, lat, lons, lats))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(a))


def select(rows: pd.DataFrame, k: int, min_km: float) -> pd.DataFrame:
    """Greedy pick by score; a segment closer than min_km to one already picked is skipped."""
    picked: list[int] = []
    lons, lats = rows["lon"].to_numpy(dtype=float), rows["lat"].to_numpy(dtype=float)
    for position in range(len(rows)):
        if len(picked) == k:
            break
        if picked and distance_km(lons[position], lats[position], lons[picked], lats[picked]).min() < min_km:
            continue
        picked.append(position)
    return rows.iloc[picked]


def get_placement_candidates(store: DataStore, city: str, k: int, w_dac_trung: float, w_dia_ly: float,
                             w_bat_dinh: float) -> PlacementCandidatesResponse:
    weights = {"khoang_trong_dac_trung": w_dac_trung, "khoang_trong_dia_ly": w_dia_ly, "bat_dinh": w_bat_dinh}
    if not all(math.isfinite(w) for w in weights.values()) or sum(weights.values()) <= 0:
        raise ApiError(ErrorCode.INVALID_FILTER, "weights must be finite, >= 0 and not all 0",
                       {"w_dac_trung": w_dac_trung, "w_dia_ly": w_dia_ly, "w_bat_dinh": w_bat_dinh})
    store.city_frame(city)
    require_capability(store, "placement_candidates")
    table = city_table(store.artifacts["placement_candidates"], city, "placement candidates")
    ranked = table.assign(diem=scores(table, weights))
    ranked = ranked.sort_values(["diem", "edge_id"], ascending=[False, True], kind="mergesort", na_position="last")
    chosen = select(ranked, k, PLACEMENT_MIN_DISTANCE_KM)
    chosen = chosen.assign(hang=np.arange(1, len(chosen) + 1))
    return PlacementCandidatesResponse(
        **envelope_fields(), data={"features": features(chosen, CANDIDATE_PROPERTIES)}, total=len(table),
        returned=len(chosen), truncated=len(table) > len(chosen),
        weights={"dac_trung": w_dac_trung, "dia_ly": w_dia_ly, "bat_dinh": w_bat_dinh},
        min_distance_km=PLACEMENT_MIN_DISTANCE_KM)
