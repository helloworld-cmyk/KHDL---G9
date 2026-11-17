"""Bước 1 — Tạo notebooks/thi_nghiem_DU_LIEU_THAT.ipynb từ notebook sandbox (bản sandbox giữ nguyên).

Mọi chỗ sửa theo ánh xạ đã duyệt ở outputs/buoc_00/bang_cot.csv (cột quyet_dinh_da_duyet).
Mỗi phép thay phải khớp đúng 1 lần, nếu không script dừng.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "notebooks" / "thi_nghiem_tu_duy_du_lieu_team6.ipynb"
DST = ROOT / "notebooks" / "thi_nghiem_DU_LIEU_THAT.ipynb"

# Duyệt 2026-11-15: tên giả → thành phố thật
CITY_MAP = {"Alderton": "London", "Brenov": "Brno", "Corvik": "Oslo", "Dunholm": "Hamburg",
            "Esparra": "Madrid", "Fleuron": "Lyon", "Gravenmeer": "Amsterdam"}
# Ô Big Data (TN 7.x) tự sinh dữ liệu mô phỏng → giữ tên giả
KEEP_FAKE_NAMES = {35, 37}

C0 = '''import os, sys, time, warnings
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats

warnings.filterwarnings("ignore")
pd.set_option("display.width", 160, "display.max_columns", 30)
SEED = 42
rng = np.random.default_rng(SEED)

# Bản DỮ LIỆU THẬT — tạo tự động bởi src/buoc_01_tao_notebook.py, đừng sửa tay.
SANDBOX = False
ROOT = Path.cwd() if (Path.cwd() / "harmonized_traffic_data").exists() else Path.cwd().parent
sys.path.insert(0, str(ROOT / "src"))
DATA_DIR = ROOT / "harmonized_traffic_data"
MAU = float(os.environ.get("TEAM6_MAU", "1.0"))      # 0.1 = chạy thử 10% số máy
OUT = ROOT / "outputs" / "buoc_01" / ("mau_10" if MAU < 1 else "toan_bo")
OUT.mkdir(parents=True, exist_ok=True)

def luu(ten, obj):
    """Lưu bảng kết quả của một TN vào OUT/<ten>.csv."""
    if isinstance(obj, dict):
        obj = pd.Series(obj, dtype=object)
    obj.to_csv(OUT / f"{ten}.csv", encoding="utf-8")

clean = pd.read_parquet(DATA_DIR / "traffic_clean.parquet",
                        columns=["city", "country", "year", "location_id", "location_id_kind", "direction",
                                 "metric_type", "value", "data_kind", "flow_scope", "osmid", "osm_type",
                                 "osm_lanes", "osm_oneway_implied", "osm_maxspeed", "months_covered",
                                 "lon", "lat", "quality_flags", "ml_label_ok"])
# (Bước 2 trở đi: lọc bỏ thành phố đề thi ở đây. Bước 1 chưa khóa đề nên giữ đủ.)
if MAU < 1:   # chọn mẫu THEO MÁY (city, location_id), seed 42
    may = clean[["city", "location_id"]].drop_duplicates()
    chon = may.sample(frac=MAU, random_state=SEED)
    clean = clean.merge(chon, on=["city", "location_id"])
# Ánh xạ đã duyệt (Bước 0): duplicate_key là cờ trong quality_flags
clean["duplicate_key"] = clean.quality_flags.fillna("").str.contains("duplicate_key")
KEY = ["city", "location_id", "year", "direction", "metric_type"]
n_may = clean[["city", "location_id"]].drop_duplicates().shape[0]
print(f"MAU={MAU} · {len(clean):,} dòng · {n_may:,} máy (city, location_id) · {clean.city.nunique()} thành phố")
'''

# (ô code, chuỗi cũ, chuỗi mới)
REPLACE = [
    # TN 1.2: thiếu city trong khóa máy (location_id trùng giữa thành phố)
    (3, 'groupby(["location_id", "direction"]).value.transform("median")',
        'groupby(["city", "location_id", "direction"]).value.transform("median")'),
    (3, 'c.groupby(["location_id", "direction"]).ref.transform("max")',
        'c.groupby(["city", "location_id", "direction"]).ref.transform("max")'),
    # TN 1.3: bỏ dòng TR_/2W_
    (4, 'audit = (clean.groupby(',
        'audit = (clean[~clean.metric_type.str.match(r"^(TR|2W)_")].groupby('),
    # TN 3.1: định nghĩa "đường nhỏ" đã duyệt
    (11, 'T.osm_type.isin(["tertiary", "residential"])',
         'T.osm_type.isin(["tertiary", "residential", "unclassified", "living_street", "service"])'),
    # TN 3.1: một thành phố lỗi (vd. thiếu năm 2019) không làm mất kết quả gộp
    (12, '''    d = T if c == "(gộp 4 TP)" else T[T.city == c]
    med, lo, hi, n_bal = balanced_index(d, window)
    out[c] = pd.DataFrame({"a_thô": raw_index(d), "b_balanced": med, "b_CI_lo": lo, "b_CI_hi": hi,
                           "c_FE": fe_index(d)})''',
         '''    d = T if c == "(gộp 4 TP)" else T[T.city == c]
    try:
        med, lo, hi, n_bal = balanced_index(d, window)
        out[c] = pd.DataFrame({"a_thô": raw_index(d), "b_balanced": med, "b_CI_lo": lo, "b_CI_hi": hi,
                               "c_FE": fe_index(d)})
    except Exception as e:
        print(f"LỖI {c}: {type(e).__name__}: {e}")
        loi31[c] = f"bỏ qua: {type(e).__name__}: {e}"   # (a) duyệt 2026-11-15: ghi chú TP bị bỏ
        continue'''),
    (12, 'window = (2017, 2024)\nout = {}', 'window = (2017, 2024)\nout = {}\nloi31 = {}'),
    # Sửa đã duyệt sau chạy mẫu 10% (2026-11-15):
    # (1) TN 2.4: .astype(int) chỉ để in, lỗi khi có ô trống
    (9, 'print(r[["whole_road", "one_direction"]].round(0).astype(int).assign(',
        'print(r[["whole_road", "one_direction"]].round(0).assign('),
    # (3) TN 6.6: thành phố < 7 máy
    (30, 'nn = NearestNeighbors(n_neighbors=7).fit(', 'nn = NearestNeighbors(n_neighbors=min(7, len(ix))).fit('),
    (30, '    print(f"{name:30s} MAE_log = {np.abs(D.y - p).mean():.3f}")',
         '    print(f"{name:30s} MAE_log = {np.abs(D.y - p).mean():.3f}")\n'
         '    tn66[name] = np.abs(D.y - p).mean()'),
    (30, 'lag = np.zeros(len(D))', 'tn66 = {}\nlag = np.zeros(len(D))'),
    # (4) TN 5.1–5.2: bỏ máy thiếu osm_type (phần dư theo cấp đường không tính được)
    (21, 'S = per_loc[(per_loc.city == "Esparra")].copy()',
         'S = per_loc[(per_loc.city == "Esparra") & per_loc.osm_type.notna()].copy()'),
    # TN 6: tâm thành phố (cột city_name), osm_oneway_implied rỗng, osmid rỗng
    (24, 'centers = pd.read_csv("assets/cities_metadata.csv").set_index("city")',
         'centers = pd.read_csv(ROOT / "assets" / "cities_metadata.csv").set_index("city_name")'),
    (24, '    d["osm_oneway_implied"] = d.osm_oneway_implied.astype(int)',
         '    d["osm_oneway_missing"] = d.osm_oneway_implied.isna().astype(int)\n'
         '    d["osm_oneway_implied"] = d.osm_oneway_implied.fillna(False).astype(int)'),
    (24, '    road = d.city + "_osm_" + d.osmid.astype(str)',
         '    # osmid rỗng → mỗi máy là một "con đường" riêng (không gộp chung thành \'nan\')\n'
         '    road = d.city + "_osm_" + d.osmid.astype(str).where(d.osmid.notna(), "loc_" + d.location_id.astype(str))'),
    (24, '       "osm_lanes_missing", "osm_maxspeed_missing"]',
         '       "osm_lanes_missing", "osm_maxspeed_missing", "osm_oneway_missing"]'),
]

# Lưu bảng của từng TN (thêm vào cuối ô)
APPEND = {
    1: 'luu("tn0_grain", grain)',
    3: 'luu("tn1_2_loc_do_phu", cmp_)\nluu("tn1_2_ratio", c.groupby(c.months_covered >= 9).ratio.describe())',
    4: 'luu("tn1_3_audit", audit)',
    5: 'luu("tn2_0_flow_scope_theo_tp", per_loc.groupby(["city", "flow_scope"]).size().unstack(fill_value=0))',
    6: 'luu("tn2_1", {"mean": v.mean(), "median": v.median(), "mean_over_median": v.mean() / v.median(),\n'
       '                "skew": stats.skew(v), "skew_log10": stats.skew(np.log10(v)),\n'
       '                "top1pct_share": v.nlargest(int(len(v) * 0.01)).sum() / v.sum()})',
    7: 'luu("tn2_2", {"city": city0, "fp_rows": fp_rows / R, "fp_loc": fp_loc / R, "n_may": len(locs0)})',
    8: 'luu("tn2_3_co_cau", comp)\nluu("tn2_3_bang", table)',
    9: 'luu("tn2_4_ty_le", r)\nluu("tn2_4_cong_hai_chieu", {"n_vi_tri_nam_du_2_chieu": len(summed)})',
    10: 'luu("tn2_5", {"H": H, "p": p, "eps2": eps2, "n": n, "rho": rho, "ci_lo": np.percentile(boots, 2.5),\n'
        '                "ci_hi": np.percentile(boots, 97.5), "n_co_lanes": len(ok)})\n'
        'luu("tn2_5_thieu_lanes_theo_loai", X.groupby("osm_type").osm_lanes.apply(lambda s: s.isna().mean()))',
    11: 'luu("tn3_0_so_tram_theo_nam", n_by_year)\nluu("tn3_0_ty_le_duong_nho", minor_share)',
    12: 'luu("tn3_1_chi_so_gop", g)\n'
        'luu("tn3_1_n_bal", {c: f"{out[c].attrs[\'n_bal\']}/{out[c].attrs[\'n_all\']}" for c in out})\n'
        'luu("tn3_1_loi", pd.Series(loi31, dtype=object))',
    13: 'luu("tn3_2_cua_so", pd.DataFrame(rows).set_index("cửa_sổ"))',
    14: 'luu("tn3_3", {"hits5": hits5, "hits11": hits11})',
    16: 'luu("tn4_1", {"spearman_gop": stats.spearmanr(E.btw, E.log_traffic).statistic})',
    18: 'luu("tn4_3", D.groupby("band", observed=True).apply(lambda g: stats.spearmanr(g.btw_cut, g.btw_full).statistic))',
    19: 'luu("tn4_4", {"slope": slope})',
    21: 'luu("tn5_1", {"city": "Madrid", "n": len(S),\n'
        '               "n_bo_thieu_osm_type": int(((per_loc.city == "Madrid") & per_loc.osm_type.isna()).sum())})',
    30: 'luu("tn6_6", pd.Series(tn66))',
    22: 'luu("tn5_2_correlogram", pd.DataFrame([{"km": f"{lo}-{hi}", "tuong_quan": prod[(dd > lo) & (dd <= hi)].mean(),\n'
        '                                        "n_cap": int(((dd > lo) & (dd <= hi)).sum())}\n'
        '                                       for lo, hi in [(0, .3), (.3, 1), (1, 2), (2, 5), (5, 10)]]))',
    23: 'luu("tn5_3", {"I_khong_gop": I_dup, "share0": share0, "I_da_gop": I_ok, "share0_ok": share0_ok})',
    24: '# Số bắt buộc cho Bước 6: tỷ lệ thiếu osm_lanes theo loại đường (mọi thành phố, đơn vị máy–chiều)\n'
        'luu("tn6_0_thieu_lanes_theo_loai", D.groupby("osm_type").agg(n=("osm_lanes", "size"),\n'
        '                                                             thieu=("osm_lanes", lambda s: s.isna().mean())))',
    25: 'luu("tn6_1_thang_ro_ri", pd.DataFrame(ladder).T)',
    26: 'luu("tn6_2_kich_thuoc_o", pd.DataFrame(blk).T)',
    27: 'luu("tn6_3_bac_thang_model", R6)',
    28: 'luu("tn6_4", pd.Series(cmp6))',
    29: 'luu("tn6_5", {"tong_that_over_expm1": np.expm1(D.y).sum() / naive.sum(), "smear": smear,\n'
        '                "tong_that_over_smear": np.expm1(D.y).sum() / (np.exp(p) * smear - 1).sum()})',
    31: 'luu("tn6_7", {"phu_tho": cov_raw.mean(), "phu_cqr": cov_c.mean()})',
    32: 'tn68 = D.groupby("city").agg(err_loco=("err_loco", "mean"), DI=("DI", "mean"),\n'
        '                             n_may=("location_id", "nunique"))\n'
        'tn68["ghi_chu"] = np.where(tn68.n_may < 10, "ít máy, không đáng tin", "")\n'
        'luu("tn6_8_loco_theo_tp", tn68)',
    34: 'luu("tn6_10_importance", pd.Series(pi.importances_mean, FEATS).sort_values(ascending=False))',
}


def main():
    nb = json.loads(SRC.read_text(encoding="utf-8"))
    code = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert len(code) == 42, len(code)
    src = ["".join(c["source"]) for c in code]
    src[0] = C0
    for i, old, new in REPLACE:
        assert src[i].count(old) == 1, f"c{i}: không khớp đúng 1 lần: {old[:60]}"
        src[i] = src[i].replace(old, new)
    for i in range(1, len(src)):
        if i not in KEEP_FAKE_NAMES:
            for fake, real in CITY_MAP.items():   # cả tên trong chuỗi in ra
                src[i] = src[i].replace(fake, real)
    for i, extra in APPEND.items():
        src[i] = src[i].rstrip("\n") + "\n" + extra + "\n"
    for c, s in zip(code, src):
        c["source"] = s.splitlines(keepends=True)
        c["outputs"], c["execution_count"] = [], None
    nb["cells"].insert(0, {"cell_type": "markdown", "metadata": {}, "source": [
        "> **Bản DỮ LIỆU THẬT** — tạo tự động bởi `src/buoc_01_tao_notebook.py` từ notebook sandbox. "
        "Đừng sửa tay. Chạy thử 10%: đặt biến môi trường `TEAM6_MAU=0.1`."]})
    DST.write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Đã ghi", DST)


if __name__ == "__main__":
    main()
