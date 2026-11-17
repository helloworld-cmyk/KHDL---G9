"""Bước 6: ghép bảng đặc trưng KHÔNG phụ thuộc nhãn → outputs/buoc_06/dac_trung.parquet + bảng thiếu.

Chạy sau `src/buoc_06_mang_duong.py tat_ca`. Không đọc cột nhãn nào (aadt/log10/value).
Thêm: tỷ lệ máy test có hàng xóm train trong r km (chỉ dùng tọa độ, nhãn giả = 0).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from team6 import dac_trung as dt  # noqa: E402
from team6.de_thi import loai_thanh_pho_de_thi  # noqa: E402
from team6.du_lieu import ROOT  # noqa: E402

OUT = ROOT / "outputs" / "buoc_06"
COT_DOC = ["city", "country", "location_id", "osm_type", "osm_lanes", "osm_maxspeed", "osm_oneway_implied",
           "flow_scope", "lon", "lat"]  # KHÔNG có cột nhãn


def main() -> None:
    may = loai_thanh_pho_de_thi(pd.read_parquet(ROOT / "outputs" / "buoc_03" / "nhan.parquet", columns=COT_DOC))
    folds = loai_thanh_pho_de_thi(pd.read_csv(ROOT / "outputs" / "buoc_04" / "folds.csv",
                                              dtype={"location_id": str, "osmid": str}))
    d = dt.dac_trung_co_ban(may)
    d = dt.ghep_mang_duong(d, OUT / "mang_duong")
    d = d.merge(folds[["city", "location_id", "x", "y"]], on=["city", "location_id"], how="left")
    assert d.x.notna().all() and not d.duplicated(["city", "location_id"]).any()
    d.to_parquet(OUT / "dac_trung.parquet", index=False)

    # tỷ lệ thiếu từng đặc trưng theo loại đường
    cot = [c for c in dt.COT_KHONG_NHAN if c in d.columns]
    nhom = d.osm_type.fillna("(thiếu)")
    thieu = d[cot].isna().groupby(nhom).mean().mul(100).round(1)
    thieu.insert(0, "n_may", nhom.value_counts())
    thieu["it_may_khong_dang_tin"] = thieu.n_may < 10
    thieu = thieu.sort_values("n_may", ascending=False)
    tong = d[cot].isna().mean().mul(100).round(1).rename("TONG").to_frame().T
    tong.insert(0, "n_may", len(d)); tong["it_may_khong_dang_tin"] = False
    pd.concat([tong, thieu]).to_csv(OUT / "thieu_theo_loai.csv", index_label="osm_type")

    # độ phủ hàng xóm train (chỉ tọa độ)
    f = folds.merge(d[["city", "location_id"]], on=["city", "location_id"])
    f["v"] = 0.0
    phu = []
    for cach, cot_f in [("spatial_5km", "fold"), ("loco", "fold_loco")]:
        for r in (0.5, 1.0, 2.0, 5.0):
            co = 0
            for k in f[cot_f].unique():
                tr, te = f[f[cot_f] != k], f[f[cot_f] == k]
                co += int((dt.tinh_do_tre_khong_gian(tr, te, r, cot_nhan="v").do_tre_n > 0).sum())
            phu.append({"cach_chia": cach, "r_km": r, "pct_may_test_co_hang_xom_train": round(100 * co / len(f), 2)})
    pd.DataFrame(phu).to_csv(OUT / "phu_hang_xom.csv", index=False)

    meta = {}
    for p in sorted((OUT / "mang_duong").glob("*.json")):
        m = json.loads(p.read_text(encoding="utf-8"))
        meta[m["city"]] = {"n_canh": m["do_thi"]["n_canh"], "giay_betweenness": m["betweenness"]["giay_betweenness"],
                           "giay_tong": m["giay_tong"], "pct_khop_osmid": m["gan_may"]["pct_khop_osmid"],
                           "n_may_thieu_mang_duong": m["gan_may"].get("n_may_thieu_mang_duong"),
                           "pct_may_trong_fua_dem": m["fua"]["pct_may_trong_fua_dem"], "k": m["betweenness"]["k"]}
    pd.DataFrame(meta).T.to_csv(OUT / "mang_duong_theo_tp.csv", index_label="city")
    print(pd.concat([tong, thieu]).to_string()); print(pd.DataFrame(phu).to_string()); print(pd.DataFrame(meta).T.to_string())


if __name__ == "__main__":
    main()
