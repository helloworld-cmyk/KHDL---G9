"""Bước 5: baseline A (osm_type) và B (osm_type × TP) trên spatial CV 5 fold và LOCO."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from team6 import cham_diem as cd  # noqa: E402
from team6.de_thi import loai_thanh_pho_de_thi  # noqa: E402
from team6.du_lieu import ROOT  # noqa: E402

OUT = ROOT / "outputs" / "buoc_05"
BANG_NAM = ROOT / "outputs" / "buoc_03" / "nhan_theo_nam.parquet"   # cách b (PREREG Sửa đổi Bước 3)
FOLDS = ROOT / "outputs" / "buoc_04" / "folds.csv"


def main() -> None:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    bn = loai_thanh_pho_de_thi(pd.read_parquet(BANG_NAM))
    folds = loai_thanh_pho_de_thi(pd.read_csv(FOLDS, dtype={"location_id": str, "osmid": str}))
    diem, loai, oofs = [], [], []
    for ten, tp in [("A_osm_type", False), ("B_osm_type_x_tp", True)]:
        for cach, cot in [("spatial_5km", "fold"), ("loco", "fold_loco")]:
            oof = cd.chay_cv(bn, folds, cot, lambda tp=tp: cd.BaselineMedian(theo_tp=tp))
            if cach == "loco":
                oof["fold"] = oof.fold.map(folds.groupby("fold_loco").city.first())
            t = cd.tong_hop(oof); t.insert(0, "cach_chia", cach); t.insert(0, "baseline", ten)
            diem.append(t)
            l = cd.theo_nhom(oof, "osm_type"); l.insert(0, "cach_chia", cach); l.insert(0, "baseline", ten)
            loai.append(l)
            oof["baseline"], oof["cach_chia"] = ten, cach
            oofs.append(oof)
            print(f"{ten:16s} {cach:12s} {time.time() - t0:5.1f}s", flush=True)
    diem = pd.concat(diem, ignore_index=True)
    loai = pd.concat(loai, ignore_index=True)
    oofs = pd.concat(oofs, ignore_index=True)
    oofs["fold"] = oofs.fold.astype(str)
    diem.to_csv(OUT / "diem.csv", index=False)
    loai.to_csv(OUT / "diem_theo_loai_duong.csv", index=False)
    oofs.to_parquet(OUT / "du_doan_ngoai_fold.parquet", index=False)
    nguon = oofs.groupby(["baseline", "cach_chia"]).nguon.value_counts(normalize=True).mul(100).round(2)
    nguon.rename("pct_may").reset_index().to_csv(OUT / "nguon_du_doan.csv", index=False)

    tom = {}
    for (b, c), g in diem.groupby(["baseline", "cach_chia"]):
        g = g.set_index("fold")
        tom[f"{b}|{c}"] = {k: round(float(g.loc[k, "MAE_log10"]), 4) for k in ["gop_moi_may", "tb_cac_fold", "sd_cac_fold"]}
    tom["thoi_gian_s"] = round(time.time() - t0, 1)
    (OUT / "tom_tat.json").write_text(json.dumps(tom, ensure_ascii=False, indent=2), encoding="utf-8")
    cols = ["baseline", "cach_chia", "fold", "n_may", "MAE_log10", "MAPE_pct", "MdAPE_pct", "R2_log10",
            "phu_80_pct", "rong_80_log10"]
    print(diem[diem.cach_chia == "spatial_5km"][cols].round(4).to_string())
    print(diem[(diem.cach_chia == "loco") & diem.fold.isin(["gop_moi_may", "tb_cac_fold", "sd_cac_fold"])][cols].round(4).to_string())
    print(nguon.to_string())


if __name__ == "__main__":
    main()
