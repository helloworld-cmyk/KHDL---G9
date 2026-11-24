"""Phân bổ máy đếm theo loại đường cho F2 (mục 7.2, phần 1)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import pandas as pd

from pipeline.utils.fingerprint import file_fingerprint


CITIES = ("Vienna", "Zurich", "Hamburg", "Oslo")
TIERS = {
    "motorway_trunk": ("motorway", "motorway_link", "trunk", "trunk_link"),
    "primary": ("primary",),
    "secondary": ("secondary",),
    "tertiary": ("tertiary",),
    "residential": ("residential",),
    "unclassified_living_street": ("unclassified", "living_street"),
}
TIER_BY_TAG = {tag: tier for tier, tags in TIERS.items() for tag in tags}
STATION_KEY = ["city", "location_id", "year"]
TRAFFIC_COLUMNS = STATION_KEY + [
    "direction", "metric_type", "value", "ml_label_ok", "months_covered", "osm_type", "lon", "lat",
]
TRUSTED = {"tin_cay", "dung_duoc_co_ghi_chu"}
OUTPUT_COLUMNS = [
    "city", "tang", "km", "ty_le_km", "n_may_hien_co", "sd_aadt", "nguon_sd", "n_nen_them",
    "phuong_sai_giam", "data_version",
]
DEFAULT_BUDGET = 25


class MissingInputs(Exception):
    """Đầu vào hợp lệ nhưng thiếu dữ liệu cần cho việc phân bổ."""


def latest_station_aadt(traffic: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Lấy năm AADT hợp lệ mới nhất và gộp mỗi máy thành một số đo."""
    eligible = (
        traffic[STATION_KEY].notna().all(axis=1)
        & traffic["metric_type"].eq("AADT")
        & traffic["ml_label_ok"].fillna(False)
        & np.isfinite(traffic["value"])
        & traffic["value"].gt(0)
        & (traffic["months_covered"].isna() | traffic["months_covered"].ge(9))
        & traffic["lon"].between(-180, 180)
        & traffic["lat"].between(-90, 90)
    )
    labels = traffic.loc[eligible].copy()
    years = labels.groupby("city")["year"].max()
    labels = labels.loc[labels["year"].eq(labels["city"].map(years))].copy()
    labels["tang"] = labels["osm_type"].astype("string").str.strip().str.lower().map(TIER_BY_TAG)
    labels["is_total_or_unknown"] = labels["direction"].isin(["both", "unknown"])
    grouped = labels.groupby(STATION_KEY).agg(
        aadt=("value", "sum"),
        tang=("tang", "first"),
        n_tiers=("tang", "nunique"),
        n_typed=("tang", "count"),
        n_rows=("value", "size"),
        n_directions=("direction", "nunique"),
        has_total_or_unknown=("is_total_or_unknown", "any"),
    )
    # Giữ dòng đơn hoặc các chiều khác nhau, cùng tầng và không kèm số tổng.
    valid = grouped["n_tiers"].eq(1) & grouped["n_typed"].eq(grouped["n_rows"]) & (
        grouped["n_rows"].eq(1)
        | (grouped["n_rows"].eq(grouped["n_directions"]) & ~grouped["has_total_or_unknown"])
    )
    return grouped.loc[valid, ["tang", "aadt"]].reset_index(), years


def apply_f5(stations: pd.DataFrame, review_path: Path, version: str) -> tuple[pd.DataFrame, set[tuple[str, int]]]:
    review = pd.read_parquet(review_path, columns=STATION_KEY + ["metric_type", "muc_tin_cay", "data_version"])
    if review.empty or review["data_version"].isna().any() or set(review["data_version"]) != {version}:
        raise ValueError("F5 data_version must match the traffic input.")
    review = review.loc[review["metric_type"].eq("AADT"), STATION_KEY + ["muc_tin_cay"]].copy()
    review["location_id"] = review["location_id"].astype("string")
    reviewed_city_years = set(review[["city", "year"]].itertuples(index=False, name=None))
    stations = stations.assign(location_id=stations["location_id"].astype("string"))
    joined = stations.merge(review, on=STATION_KEY, how="left", validate="one_to_one")
    has_review = pd.MultiIndex.from_frame(joined[["city", "year"]]).isin(reviewed_city_years)
    trusted = ~has_review | joined["muc_tin_cay"].isin(TRUSTED)
    return joined.loc[trusted, stations.columns], reviewed_city_years


def allocate(tiers: pd.DataFrame, budget: int) -> pd.DataFrame:
    """Cấp ngân sách cho một thành phố và tính tổng giảm phương sai theo tầng."""
    if budget < 0:
        raise ValueError("Budget must be nonnegative.")
    counts = tiers["n_may_hien_co"].to_numpy(dtype=np.int64)
    weight = (tiers["ty_le_km"].to_numpy(dtype=float) * tiers["sd_aadt"].to_numpy(dtype=float)) ** 2
    eligible = np.flatnonzero(weight > 0)
    if not len(eligible):
        eligible = np.flatnonzero(tiers["ty_le_km"].to_numpy() > 0)
    if not len(eligible):
        raise MissingInputs("No road tier with positive length.")

    added = np.zeros(len(tiers), dtype=np.int64)
    for _ in range(budget):
        current = counts + added
        low = eligible[current[eligible] < 2]
        if len(low):
            pick = min(low, key=lambda i: (current[i], -weight[i], i))
        else:
            pick = max(eligible, key=lambda i: weight[i] / float(current[i]) / (current[i] + 1))
        added[pick] += 1

    gain = np.full(len(tiers), np.nan)
    known = counts > 0
    gain[known] = weight[known] * added[known] / counts[known] / (counts + added)[known]
    return tiers.assign(n_nen_them=added, phuong_sai_giam=gain)


def build_allocation(
    input_path: Path, lengths_path: Path, review_path: Path | None, budget: int,
) -> tuple[pd.DataFrame, dict[str, int], set[tuple[str, int]]]:
    lengths = pd.read_csv(lengths_path, usecols=["city", "loai", "km"], dtype={"city": "string", "loai": "string"})
    lengths["km"] = pd.to_numeric(lengths["km"], errors="raise")
    if lengths[["city", "loai"]].isna().any().any() or not lengths["km"].ge(0).all() or not np.isfinite(lengths["km"]).all():
        raise ValueError("Road lengths contain missing keys or invalid km values.")
    if lengths.duplicated(["city", "loai"]).any():
        raise ValueError("Duplicate road-length keys (city, loai).")
    pool_cities = sorted(lengths["city"].unique())
    lengths["tang"] = lengths["loai"].str.strip().str.lower().map(TIER_BY_TAG)
    km_by_tier = lengths.groupby(["city", "tang"])["km"].sum()
    target_index = pd.MultiIndex.from_product([CITIES, TIERS], names=["city", "tang"])
    stats = km_by_tier.reindex(target_index, fill_value=0.0).to_frame()
    city_km = stats.groupby(level="city")["km"].transform("sum")
    if city_km.eq(0).any():
        cities = stats.index.get_level_values("city")[city_km.eq(0)].unique()
        raise MissingInputs(f"Missing road lengths for {', '.join(cities)}.")
    stats["ty_le_km"] = stats["km"] / city_km

    version = file_fingerprint(input_path)
    traffic = pd.read_parquet(input_path, columns=TRAFFIC_COLUMNS, filters=[("city", "in", pool_cities)])
    stations, years = latest_station_aadt(traffic)
    missing_cities = sorted(set(CITIES) - set(years.index))
    if missing_cities:
        raise MissingInputs(f"No eligible AADT stations for {', '.join(missing_cities)}.")

    # Mẫu tham chiếu của Bước 8 dùng AADT đủ điều kiện ở cả 24 thành phố.
    pooled_sd = stations.groupby("tang")["aadt"].std()
    reviewed_city_years = set()
    if review_path is not None:
        stations, reviewed_city_years = apply_f5(stations, review_path, version)

    by_city = stations.groupby(["city", "tang"])["aadt"]
    stats["n_may_hien_co"] = by_city.size().reindex(target_index, fill_value=0).astype("int64")
    has_local_sd = stats["n_may_hien_co"].ge(10)
    stats["sd_aadt"] = by_city.std().reindex(target_index).where(
        has_local_sd, stats.index.get_level_values("tang").map(pooled_sd),
    )
    stats["nguon_sd"] = np.where(has_local_sd, "thanh_pho", "gop")
    if stats["sd_aadt"].isna().any():
        tiers = stats.index.get_level_values("tang")[stats["sd_aadt"].isna()].unique()
        raise MissingInputs(f"Insufficient AADT samples for pooled SD in {', '.join(tiers)}.")

    allocated = pd.concat([allocate(group, budget) for _, group in stats.groupby(level="city", sort=False)])
    result = allocated.assign(data_version=version).reset_index()
    return result[OUTPUT_COLUMNS], {city: int(years[city]) for city in CITIES}, reviewed_city_years


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Allocate F2 traffic counters across road tiers.")
    parser.add_argument("--input", type=Path, required=True, help="Path to traffic_clean.parquet")
    parser.add_argument("--road-lengths", type=Path, required=True, help="Path to km_theo_tp_loai.csv")
    parser.add_argument("--station-review", type=Path, help="Path to the optional F5 station_review.parquet")
    parser.add_argument("--output", type=Path, required=True, help="Directory for allocation.csv")
    parser.add_argument("--budget", type=int, default=DEFAULT_BUDGET, help="Counters to add per city (default: 25)")
    args = parser.parse_args(argv)
    if args.budget < 0:
        parser.error("--budget must be nonnegative")

    review_path = args.station_review
    standard_review = args.output.parent / "quality" / "station_review.parquet"
    if review_path is None and standard_review.is_file():
        review_path = standard_review

    temp_path = None
    try:
        result, years, reviewed = build_allocation(args.input, args.road_lengths, review_path, args.budget)
        args.output.mkdir(parents=True, exist_ok=True)
        output_path = args.output / "allocation.csv"
        with NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=args.output, delete=False) as stream:
            temp_path = Path(stream.name)
            result.to_csv(stream, index=False, lineterminator="\n")
        temp_path.replace(output_path)
    except MissingInputs as error:
        print(error)
        return 10
    except (OSError, ValueError) as error:
        print(f"Allocation failed. {error}", file=sys.stderr)
        return 1
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)

    review_cities = [city for city, year in years.items() if (city, year) in reviewed]
    print(f"{output_path} | {len(result)} rows | N={args.budget} per city | data_version={result['data_version'].iat[0]}")
    print("AADT years: " + ", ".join(f"{city} {year}" for city, year in years.items()))
    print("Cities using F5: " + (", ".join(review_cities) if review_cities else "none"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
