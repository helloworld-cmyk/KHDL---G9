"""Bước 0 — Khám phá dữ liệu thật (CHỈ ĐỌC). Ghi kết quả vào outputs/buoc_00/."""
from __future__ import annotations

import hashlib
import json
import sys

import pandas as pd
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from team6.du_lieu import DATA_DIR, LABEL_SQL, ROOT, ket_noi  # noqa: E402

OUT = ROOT / "outputs" / "buoc_00"
OUT.mkdir(parents=True, exist_ok=True)
con = ket_noi()

# 1. Danh sách file + kiểm tra SHA256
sums = {}
for ln in (DATA_DIR / "SHA256SUMS").read_text().splitlines():
    h, name = ln.split(maxsplit=1)
    sums[name.lstrip("*")] = h
rows = []
for f in sorted(DATA_DIR.iterdir()):
    sha_ok = ""
    if f.name in sums:
        sha_ok = hashlib.sha256(f.read_bytes()).hexdigest() == sums[f.name]
    rows.append(dict(file=f.name, dinh_dang="".join(f.suffixes) or "(không đuôi)",
                     dung_luong_MB=round(f.stat().st_size / 1e6, 3), sha256_khop=sha_ok))
pd.DataFrame(rows).to_csv(OUT / "danh_sach_file.csv", index=False)

# 2. Đếm theo thành phố: mọi dòng và riêng dòng nhãn AADT
q = """
SELECT city,
  COUNT(*) AS n_dong,
  COUNT(DISTINCT location_id) AS n_may,
  COUNT(DISTINCT location_id || '|' || direction) AS n_may_chieu,
  COUNT(DISTINCT osmid) AS n_osmid,
  MIN(year) AS nam_min, MAX(year) AS nam_max,
  SUM(CASE WHEN location_id IS NULL THEN 1 ELSE 0 END) AS n_dong_thieu_location_id,
  SUM(CASE WHEN {lab} THEN 1 ELSE 0 END) AS n_dong_nhan_aadt,
  COUNT(DISTINCT CASE WHEN {lab} THEN location_id END) AS n_may_nhan_aadt,
  COUNT(DISTINCT CASE WHEN {lab} THEN location_id || '|' || direction END) AS n_may_chieu_nhan_aadt,
  COUNT(DISTINCT CASE WHEN {lab} THEN osmid END) AS n_osmid_nhan_aadt,
  STRING_AGG(DISTINCT metric_type, ';' ORDER BY metric_type) AS cac_metric_type
FROM clean GROUP BY city ORDER BY n_dong DESC
""".format(lab=LABEL_SQL)
per_city = con.sql(q).df()
per_city["it_may_khong_dang_tin"] = per_city.n_may_nhan_aadt.between(1, 9)
per_city.to_csv(OUT / "dem_theo_thanh_pho.csv", index=False)

tong = con.sql(f"""
SELECT COUNT(*) AS n_dong, COUNT(DISTINCT city) AS n_thanh_pho,
  COUNT(DISTINCT city || '|' || location_id) AS n_may,
  COUNT(DISTINCT city || '|' || location_id || '|' || direction) AS n_may_chieu,
  COUNT(DISTINCT city || '|' || osmid) AS n_osmid,
  MIN(year) AS nam_min, MAX(year) AS nam_max,
  SUM(CASE WHEN ml_label_ok THEN 1 ELSE 0 END) AS n_ml_label_ok,
  SUM(CASE WHEN {LABEL_SQL} THEN 1 ELSE 0 END) AS n_dong_nhan_aadt,
  COUNT(DISTINCT CASE WHEN {LABEL_SQL} THEN city || '|' || location_id END) AS n_may_nhan_aadt
FROM clean""").df().iloc[0].to_dict()

# 3. Phân bố vài cột quan trọng (để so với sandbox)
def phan_bo(col, where="TRUE"):
    return con.sql(f"SELECT {col} AS gia_tri, COUNT(*) AS n FROM clean WHERE {where} "
                   f"GROUP BY 1 ORDER BY n DESC").df()

pb = {
    "metric_type": phan_bo("metric_type"),
    "data_kind": phan_bo("data_kind"),
    "flow_scope_nhan": phan_bo("flow_scope", LABEL_SQL),
    "direction_nhan_top": phan_bo("direction", LABEL_SQL).head(15),
    "osm_type_nhan_top": phan_bo("osm_type", LABEL_SQL).head(25),
    "location_id_kind": phan_bo("location_id_kind"),
    "osm_match_status": phan_bo("osm_match_status"),
}
flags = con.sql("""
SELECT f AS co, COUNT(*) AS n FROM (
  SELECT UNNEST(STRING_SPLIT(quality_flags, ';')) AS f FROM clean WHERE quality_flags IS NOT NULL AND quality_flags <> '')
GROUP BY 1 ORDER BY n DESC""").df()
pb["quality_flags"] = flags
for k, v in pb.items():
    v.to_csv(OUT / f"phan_bo_{k}.csv", index=False)

# Tỷ lệ thiếu ở tập nhãn (so với giả định sandbox về osm_lanes)
thieu = con.sql(f"""
SELECT COUNT(*) AS n,
  AVG(CASE WHEN osm_lanes IS NULL THEN 1.0 ELSE 0 END) AS thieu_osm_lanes,
  AVG(CASE WHEN osm_maxspeed IS NULL THEN 1.0 ELSE 0 END) AS thieu_osm_maxspeed,
  AVG(CASE WHEN osm_type IS NULL THEN 1.0 ELSE 0 END) AS thieu_osm_type,
  AVG(CASE WHEN osm_oneway_implied IS NULL THEN 1.0 ELSE 0 END) AS thieu_osm_oneway_implied,
  AVG(CASE WHEN osmid IS NULL THEN 1.0 ELSE 0 END) AS thieu_osmid,
  AVG(CASE WHEN lon IS NULL OR lat IS NULL THEN 1.0 ELSE 0 END) AS thieu_lonlat,
  AVG(CASE WHEN months_covered IS NULL THEN 1.0 ELSE 0 END) AS thieu_months_covered
FROM clean WHERE {LABEL_SQL}""").df().iloc[0].to_dict()

# Một số đo có thể gắn nhiều osmid? một osmid có nhiều máy?
mot_may_nhieu_osmid = con.sql(f"""
SELECT COUNT(*) FROM (SELECT city, location_id FROM clean WHERE {LABEL_SQL}
GROUP BY 1,2 HAVING COUNT(DISTINCT osmid) > 1)""").fetchall()[0][0]

(OUT / "tong_hop.json").write_text(json.dumps(
    dict(tong=tong, thieu_tap_nhan=thieu, so_may_nhan_co_nhieu_osmid=mot_may_nhieu_osmid),
    ensure_ascii=False, indent=2, default=float), encoding="utf-8")
print(json.dumps(dict(tong=tong, thieu=thieu, nhieu_osmid=mot_may_nhieu_osmid), ensure_ascii=False, indent=1, default=float))
