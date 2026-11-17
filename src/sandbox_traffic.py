"""
Sandbox dữ liệu giao thông giả lập — cùng tên cột với traffic_clean.parquet (Lớp 2)
nhưng BIẾT TRƯỚC SỰ THẬT (ground truth), để tự kiểm tra xem một phương pháp có
tìm ra sự thật hay bị bẫy đánh lừa.

Các bẫy được cài có chủ đích (giống những gì Team 1–5 đã gặp ở dữ liệu thật):
  B1  flow_scope: một số vị trí đo từng chiều (one_direction) -> giá trị ~ 1/2 cả đường
  B2  Cơ cấu mẫu: mỗi thành phố đặt cảm biến trên cơ cấu cấp đường khác nhau
  B3  Tập trạm đổi theo năm: trạm mới chủ yếu là đường nhỏ -> median thô giảm giả
  B4  Tự tương quan không gian: một "trường ẩn" mượt + hiệu ứng cùng con đường (osmid)
  B5  Rò rỉ theo năm: giá trị năm sau gần như chép năm trước (nhiễu năm rất nhỏ)
  B6  metric_type khác nhau: một thành phố chỉ có AAWT (~1,08 × AADT), một thành phố modelled
  B7  Độ phủ: năm thiếu tháng có giá trị lệch; một thành phố không có months_covered (NaN)
  B8  Bản sao same_value_copies; thiếu osm_lanes/osm_maxspeed KHÔNG ngẫu nhiên
  B9  Dữ liệu giờ (raw) có khoảng trống để tập tổng hợp lên AADT (Team 1)

Chạy:  python sandbox_traffic.py --out sandbox_data
Sinh:  traffic_clean.parquet, truth_locations.parquet, truth_year_index.csv,
       hourly_raw.parquet (dữ liệu giờ của 60 trạm, 1 năm)
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
YEARS = list(range(2015, 2026))

# Hệ số năm THẬT (chung cho mọi thành phố, log-scale); 2019 = 1
TRUE_YEAR_FACTOR = {2015: 0.97, 2016: 0.98, 2017: 0.99, 2018: 1.00, 2019: 1.00,
                    2020: 0.84, 2021: 0.91, 2022: 0.96, 2023: 0.98, 2024: 0.99, 2025: 1.00}

ROAD_TYPES = ["motorway", "primary", "secondary", "tertiary", "residential"]
# log10 AADT nền của từng cấp đường (đường cả hai chiều)
BASE_LOG10 = {"motorway": 4.55, "primary": 4.15, "secondary": 3.85, "tertiary": 3.55, "residential": 3.0}
LANES_MEAN = {"motorway": 5.5, "primary": 3.6, "secondary": 2.6, "tertiary": 2.1, "residential": 1.6}
SPEED = {"motorway": [80, 100, 120], "primary": [50, 60, 70], "secondary": [50, 50, 60],
         "tertiary": [30, 50, 50], "residential": [20, 30, 30]}
ONEWAY_P = {"motorway": 0.6, "primary": 0.15, "secondary": 0.15, "tertiary": 0.25, "residential": 0.35}

# Thành phố: tên giả, tâm (lon, lat), hiệu ứng thật (log10), cơ cấu cấp đường của MẠNG ĐO
CITIES = {
    #  name        lon    lat   city_eff  n_loc  composition (mw, pri, sec, ter, res)   flow rule
    "Alderton":  (-0.10, 51.50, +0.00, 900, (0.05, 0.55, 0.25, 0.10, 0.05), "mixed"),
    "Brenov":    (16.60, 49.20, +0.00, 500, (0.05, 0.25, 0.25, 0.25, 0.20), "unknown"),
    "Corvik":    (10.75, 59.91, +0.05, 450, (0.10, 0.30, 0.25, 0.20, 0.15), "mixed"),
    "Dunholm":   (10.00, 53.55, -0.05, 400, (0.05, 0.20, 0.25, 0.25, 0.25), "whole"),
    "Esparra":   (-3.70, 40.42, +0.00, 1100, (0.02, 0.18, 0.25, 0.25, 0.30), "whole"),
    "Fleuron":   (4.84, 45.76, +0.02, 350, (0.05, 0.30, 0.30, 0.20, 0.15), "whole"),  # chỉ AAWT
    "Gravenmeer": (4.90, 52.37, +0.00, 300, (0.05, 0.30, 0.30, 0.20, 0.15), "whole"),  # modelled
}
AAWT_CITY = "Fleuron"
MODELLED_CITY = "Gravenmeer"
PROVIDER_ANNUAL_CITY = "Brenov"   # không có months_covered
SAME_VALUE_COPIES_CITY = "Esparra"


def _latent_field(rng, n_bumps=25, scale_km=2.5):
    """Trường ẩn mượt trong không gian (km) — thứ mô hình KHÔNG nhìn thấy trực tiếp."""
    cx = rng.uniform(-12, 12, n_bumps)
    cy = rng.uniform(-12, 12, n_bumps)
    amp = rng.normal(0, 0.12, n_bumps)

    def f(x, y):
        d2 = (x[:, None] - cx) ** 2 + (y[:, None] - cy) ** 2
        return (amp * np.exp(-d2 / (2 * scale_km ** 2))).sum(axis=1)
    return f


def make_locations(rng) -> pd.DataFrame:
    rows = []
    for city, (lon0, lat0, ceff, n_loc, comp, flow_rule) in CITIES.items():
        field = _latent_field(rng)
        # Đường (osmid): mỗi đường là một đoạn thẳng, nhiều cảm biến có thể nằm trên cùng đường
        n_roads = int(n_loc * 0.55)
        road_type = rng.choice(ROAD_TYPES, size=n_roads, p=comp)
        road_x0 = rng.normal(0, 6, n_roads)
        road_y0 = rng.normal(0, 6, n_roads)
        road_ang = rng.uniform(0, np.pi, n_roads)
        road_eff = rng.normal(0, 0.10, n_roads)     # hiệu ứng riêng của con đường (B4)
        road_oneway = rng.random(n_roads) < np.array([ONEWAY_P[t] for t in road_type])
        osmid = rng.choice(10**8, n_roads, replace=False) + 10**8

        loc_road = rng.integers(0, n_roads, n_loc)
        t = rng.normal(0, 0.6, n_loc)  # vị trí dọc con đường (km)
        x = road_x0[loc_road] + t * np.cos(road_ang[loc_road]) + rng.normal(0, 0.05, n_loc)
        y = road_y0[loc_road] + t * np.sin(road_ang[loc_road]) + rng.normal(0, 0.05, n_loc)
        rt = road_type[loc_road]
        dist = np.sqrt(x ** 2 + y ** 2)

        lanes = np.clip(np.round(rng.normal([LANES_MEAN[r] for r in rt], 0.9)), 1, 8)
        speed = np.array([rng.choice(SPEED[r]) for r in rt], dtype=float)
        oneway = road_oneway[loc_road]

        # log10 AADT thật cho CẢ ĐƯỜNG (whole_road)
        true_log10 = (np.array([BASE_LOG10[r] for r in rt]) + ceff
                      + 0.10 * (lanes - np.array([LANES_MEAN[r] for r in rt]))
                      + 0.004 * (speed - np.array([np.mean(SPEED[r]) for r in rt]))
                      - np.where(np.isin(rt, ["motorway", "primary"]), 0.035, 0.01) * dist  # trục chính đông hơn gần tâm
                      + field(x, y)
                      + road_eff[loc_road]
                      + rng.normal(0, 0.10, n_loc))
        true_log10 -= 0.12 * oneway  # đường một chiều thường nhỏ hơn chút

        # Năm hoạt động: trạm "cũ" (từ 2015) phần lớn là đường lớn; trạm mới thêm dần là đường nhỏ (B3)
        minor = np.isin(rt, ["tertiary", "residential"])
        p_new = np.where(minor, 0.75, 0.25)
        is_new = rng.random(n_loc) < p_new
        start = np.where(is_new, rng.integers(2017, 2025, n_loc), 2015)
        end = np.where(rng.random(n_loc) < 0.15, rng.integers(2018, 2026, n_loc), 2025)
        end = np.maximum(end, start)

        # flow_scope (B1)
        if flow_rule == "unknown":
            scope = np.array(["unknown"] * n_loc, dtype=object)
        elif flow_rule == "mixed":
            one_dir = (rng.random(n_loc) < 0.35) & ~oneway
            scope = np.where(oneway, "both_on_oneway_way", np.where(one_dir, "one_direction", "whole_road")).astype(object)
        else:
            scope = np.where(oneway, "both_on_oneway_way", "whole_road").astype(object)

        # Thiếu không ngẫu nhiên (B8): đường nhỏ thiếu nhiều hơn
        p_miss_lanes = np.where(minor, 0.55, 0.15)
        p_miss_speed = np.where(minor, 0.45, 0.10)
        lanes_obs = np.where(rng.random(n_loc) < p_miss_lanes, np.nan, lanes)
        speed_obs = np.where(rng.random(n_loc) < p_miss_speed, np.nan, speed)

        km_per_deg_lat = 111.32
        km_per_deg_lon = 111.32 * np.cos(np.radians(lat0))
        for i in range(n_loc):
            rows.append(dict(
                city=city, location_id=f"{city[:3].upper()}_{i:05d}",
                osm_type=rt[i], osm_lanes=lanes_obs[i], osm_maxspeed=speed_obs[i],
                osm_oneway_implied=bool(oneway[i]), osmid=str(osmid[loc_road[i]]),
                lon=lon0 + x[i] / km_per_deg_lon, lat=lat0 + y[i] / km_per_deg_lat,
                x_km=x[i], y_km=y[i], dist_to_center_km=dist[i],
                flow_scope=scope[i], start_year=int(start[i]), end_year=int(end[i]),
                true_log10_whole=true_log10[i], true_lanes=lanes[i], true_maxspeed=speed[i],
                hidden_field=field(x[i:i+1], y[i:i+1])[0], road_eff=road_eff[loc_road[i]],
            ))
    return pd.DataFrame(rows)


def make_annual(locs: pd.DataFrame, rng) -> pd.DataFrame:
    out = []
    for _, L in locs.iterrows():
        # nhiễu riêng trạm theo năm rất nhỏ -> năm sau ~ chép năm trước (B5)
        yr_noise = np.cumsum(rng.normal(0, 0.012, len(YEARS)))
        for k, yr in enumerate(YEARS):
            if not (L.start_year <= yr <= L.end_year):
                continue
            base = 10 ** (L.true_log10_whole + yr_noise[k]) * TRUE_YEAR_FACTOR[yr]
            base *= np.exp(rng.normal(0, 0.03))
            if L.city == PROVIDER_ANNUAL_CITY:
                months, kind, src = np.nan, "observed", "provider_annual"
            else:
                months = 12 if rng.random() > 0.12 else int(rng.integers(3, 9))
                kind, src = "observed", "computed"
            # Năm thiếu tháng -> lệch (thiếu mùa đông thì cao, thiếu mùa hè thì thấp) (B7)
            if not np.isnan(months) and months < 9:
                base *= np.exp(rng.normal(0.0, 0.18)) * 1.08
            metric = "AADT"
            if L.city == AAWT_CITY:
                metric, base = "AAWT", base * 1.08
            if L.city == MODELLED_CITY:
                metric, kind = "AADT_modelled", "modelled"
                base = 10 ** (BASE_LOG10[L.osm_type] + 0.02) * TRUE_YEAR_FACTOR[yr]  # mô hình "trơn"
            dirs = [("1", 0.5), ("2", 0.5)] if L.flow_scope == "one_direction" else [("0", 1.0)]
            for d, share in dirs:
                v = base * share * np.exp(rng.normal(0, 0.04)) if d != "0" else base
                out.append(dict(city=L.city, location_id=L.location_id, year=yr, direction=d,
                                metric_type=metric, value=float(round(max(v, 2.0))), data_kind=kind,
                                months_covered=months, coverage_source=src))
    df = pd.DataFrame(out)
    # same_value_copies (B8)
    cp = df[(df.city == SAME_VALUE_COPIES_CITY)].sample(frac=0.04, random_state=SEED).copy()
    cp["quality_flags"] = "same_value_copies"
    df["quality_flags"] = ""
    df = pd.concat([df, cp], ignore_index=True)
    df["duplicate_key"] = df.duplicated(["city", "location_id", "year", "direction", "metric_type"], keep="first")
    return df


def finalize(locs, ann, rng):
    cols = ["location_id", "city", "osm_type", "osm_lanes", "osm_maxspeed", "osm_oneway_implied",
            "osmid", "lon", "lat", "flow_scope"]
    df = ann.merge(locs[cols], on=["city", "location_id"], how="left")
    df["location_id_kind"] = "source_id"
    cov_ok = df.months_covered.isna() | (df.months_covered >= 9)
    df["ml_label_ok"] = (df.data_kind == "observed") & ~df.duplicate_key & (df.value >= 2)
    df["coverage_ok"] = cov_ok
    df["data_version"] = "sandbox_v1"
    df = df.sort_values(["city", "location_id", "year", "direction"]).reset_index(drop=True)
    return df


def make_hourly(locs: pd.DataFrame, rng, n_stations=60, year=2023) -> pd.DataFrame:
    """Dữ liệu giờ cho n trạm của Dunholm: có profile ngày/tuần/mùa + khoảng trống (B9)."""
    L = locs[locs.city == "Dunholm"].sample(n_stations, random_state=SEED)
    idx = pd.date_range(f"{year}-01-01", f"{year}-12-31 23:00", freq="h")
    hour = idx.hour.values
    dow = idx.dayofweek.values
    doy = idx.dayofyear.values
    hour_prof = np.array([.25, .15, .12, .12, .2, .5, 1.1, 1.8, 1.9, 1.4, 1.2, 1.2,
                          1.25, 1.25, 1.3, 1.5, 1.8, 1.9, 1.5, 1.1, .85, .7, .55, .4])
    hour_prof = hour_prof / hour_prof.mean()
    dow_prof = np.where(dow < 5, 1.08, np.where(dow == 5, 0.85, 0.72))
    season = 1 + 0.20 * np.sin(2 * np.pi * (doy - 100) / 365)  # hè cao hơn đông ~±20%
    shape = hour_prof[hour] * dow_prof * season
    shape = shape / shape.mean()
    frames = []
    for _, s in L.iterrows():
        aadt = 10 ** s.true_log10_whole * TRUE_YEAR_FACTOR[year]
        v = aadt / 24 * shape * np.exp(rng.normal(0, 0.08, len(idx)))
        v = v.round()
        mask = np.zeros(len(idx), bool)
        # khoảng trống ngắn (1–4 giờ) rải rác
        for st in rng.integers(0, len(idx) - 5, rng.integers(10, 40)):
            mask[st: st + rng.integers(1, 5)] = True
        # một số trạm hỏng dài (vài tuần đến vài tháng), ưu tiên mùa đông
        if rng.random() < 0.35:
            st = int(rng.choice([rng.integers(0, 20 * 24), rng.integers(290 * 24, 320 * 24)]))
            mask[st: st + int(rng.integers(45, 120)) * 24] = True
        v = np.where(mask, np.nan, v)
        frames.append(pd.DataFrame({"location_id": s.location_id, "timestamp": idx, "count": v}))
    hourly = pd.concat(frames, ignore_index=True)
    truth = L[["location_id"]].assign(true_aadt=(10 ** L.true_log10_whole * TRUE_YEAR_FACTOR[year]).round())
    return hourly, truth


def main(out: str):
    rng = np.random.default_rng(SEED)
    outp = Path(out)
    outp.mkdir(parents=True, exist_ok=True)
    locs = make_locations(rng)
    ann = make_annual(locs, rng)
    df = finalize(locs, ann, rng)
    df.to_parquet(outp / "traffic_clean.parquet", index=False)
    locs.to_parquet(outp / "truth_locations.parquet", index=False)
    pd.Series(TRUE_YEAR_FACTOR, name="true_factor").mul(100).rename_axis("year").to_csv(outp / "truth_year_index.csv")
    hourly, htruth = make_hourly(locs, rng)
    hourly.to_parquet(outp / "hourly_raw.parquet", index=False)
    htruth.to_parquet(outp / "truth_hourly_aadt.parquet", index=False)
    print(f"traffic_clean: {len(df):,} dòng, {df.location_id.nunique():,} vị trí, {df.city.nunique()} thành phố")
    print(f"hourly_raw: {len(hourly):,} dòng giờ, {hourly.location_id.nunique()} trạm")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="sandbox_data")
    main(ap.parse_args().out)
