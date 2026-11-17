"""Bước 3: chạy phễu làm sạch nhãn → outputs/buoc_03/.

Ba cách xử lý "một máy nhiều kiểu đếm" (a/b/c, xem nhan.CHE_DO_PHAM_VI) đều được chạy theo yêu cầu
người dùng; so sánh CHỈ bằng đặc điểm nhãn (không dùng điểm model). nhan.parquet = cách đã chọn
(chưa chọn → chưa ghi).

nhan_<x>.parquet dùng chỉ số năm tính trên MỌI máy train (đã bỏ đề thi) — CHỈ để mô tả/vẽ/test.
CV từ Bước 4 phải dùng nhan_theo_nam_<x>.parquet + chi_so_nam(..., may_train) trong từng fold (luật 5).
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from team6 import nhan  # noqa: E402
from team6.du_lieu import ROOT  # noqa: E402

OUT = ROOT / "outputs" / "buoc_03"
# Người dùng duyệt 2026-11-15 (phương án B): 10 TP không có dòng AADT nào → được mất 100% không cần dừng
MIEN_DUNG = {"Stockholm", "Marseille", "Lille", "Toulouse", "Amsterdam", "Bordeaux",
             "Malmo", "Lyon", "Helsinki", "Valencia"}
CHE_DO_DA_CHON = "b"  # người dùng chốt 2026-11-15 (chọn bằng đặc điểm nhãn, chưa có điểm model)


def mo_ta(may: pd.DataFrame, bang_qd: pd.DataFrame, cs: pd.Series, may_tron: pd.Index) -> dict:
    q = may.log10_aadt.quantile([0, .01, .05, .25, .5, .75, .95, .99, 1]).round(4)
    lg = np.log10(bang_qd.value_quy_doi)
    sd = lg.groupby([bang_qd.city, bang_qd.location_id]).std().dropna()  # máy >= 2 năm
    k = may.set_index(["city", "location_id"])
    tron = k.index.isin(may_tron)
    return {"n_may": int(len(may)), "n_thanh_pho": int(may.city.nunique()), "n_may_nam": int(len(bang_qd)),
            "n_may_co_cong_hai_chieu": int(may.co_cong_hai_chieu.sum()),
            "log10_phan_vi": {str(i): float(v) for i, v in q.items()},
            "aadt_min": float(may.aadt.min()), "aadt_median": float(may.aadt.median()),
            "aadt_max": float(may.aadt.max()), "so_nhan_le_0": int((may.aadt <= 0).sum()),
            "chi_so_nam": {int(i): round(float(v), 2) for i, v in cs.items()},
            "sd_log10_trong_may_median_moi_may": round(float(sd.median()), 4),
            "sd_log10_trong_may_median_may_tron": round(float(sd[sd.index.isin(may_tron)].median()), 4),
            "n_may_tron_con_lai": int(tron.sum()),
            "log10_median_may_tron": round(float(k.log10_aadt[tron].median()), 4),
            "flow_scope_may_tron": k.flow_scope[tron].value_counts().to_dict()}


def ve(may: pd.DataFrame, ten: str) -> None:
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    q = may.log10_aadt.quantile([.05, .5, .95])
    fig, ax = plt.subplots(1, 2, figsize=(11, 4))
    ax[0].hist(may.log10_aadt, bins=60, color="C0")
    for v in q:
        ax[0].axvline(v, color="C3", ls="--", lw=1)
    ax[0].set_xlabel("log10(AADT quy về 2023)"); ax[0].set_ylabel("số máy")
    ax[0].set_title(f"cách {ten}: {len(may):,} máy, {may.city.nunique()} TP (đã bỏ đề thi)")
    top = may.osm_type.value_counts().index[:8]
    ax[1].boxplot([may.log10_aadt[may.osm_type == t] for t in top], tick_labels=top, vert=False)
    ax[1].set_xlabel("log10(AADT)"); ax[1].set_title("theo osm_type (8 loại nhiều máy nhất)")
    fig.tight_layout(); fig.savefig(OUT / "fig" / f"phan_phoi_nhan_{ten}.png", dpi=120); plt.close(fig)


def main() -> int:
    t0 = time.time()
    (OUT / "fig").mkdir(parents=True, exist_ok=True)
    df = nhan.doc_du_lieu()  # việc 1: loại đề thi ngay khi đọc
    pheu1 = nhan.dong_pheu("1_loai_de_thi", df, df)
    bang_nam, pheu = nhan.chay_pheu(df)
    pheu = pd.concat([pheu1, pheu], ignore_index=True)

    loai = nhan.loai_dem(bang_nam)
    kieu = loai.groupby([bang_nam.city, bang_nam.location_id]).agg(lambda s: set(s))
    may_tron = kieu[kieu.map(lambda s: "mot_chieu" in s and bool(s & {"both", "cong"}))].index

    tom, cac_may = {}, {}
    for x in nhan.CHE_DO_PHAM_VI:
        bn = nhan.chon_nam_theo_pham_vi(bang_nam, x)
        pheu = pd.concat([pheu, nhan.dong_pheu(f"6b_pham_vi_cach_{x}", bang_nam, bn)], ignore_index=True)
        cs = nhan.chi_so_nam(bn)  # mọi máy train — CHỈ để mô tả
        bqd = nhan.quy_ve_nam_goc(bn, cs)
        may = nhan.gop_theo_may(bqd)
        bn.to_parquet(OUT / f"nhan_theo_nam_{x}.parquet", index=False)
        may.to_parquet(OUT / f"nhan_{x}.parquet", index=False)
        cs.to_csv(OUT / f"chi_so_nam_mo_ta_{x}.csv")
        tom[x] = {"mo_ta": nhan.CHE_DO_PHAM_VI[x], **mo_ta(may, bqd, cs, may_tron)}
        cac_may[x] = may.set_index(["city", "location_id"]).log10_aadt
        ve(may, x)
        may.groupby("city").agg(n_may=("aadt", "size"), log10_median=("log10_aadt", "median")) \
           .assign(it_may_khong_dang_tin=lambda d: d.n_may < 10).to_csv(OUT / f"nhan_theo_thanh_pho_{x}.csv")

    pheu.to_csv(OUT / "pheu_loc.csv", index=False)
    # chỉ xét cách đã chọn (cách không chọn vẫn ghi trong pheu_loc.csv để tham khảo)
    xet = ~pheu.buoc_loc.str.startswith("6b_") | (pheu.buoc_loc == f"6b_pham_vi_cach_{CHE_DO_DA_CHON}")
    vi_pham = pheu[xet & (pheu.pct_mat > 50) & ~pheu.thanh_pho.isin(MIEN_DUNG)]
    if len(vi_pham):
        vi_pham.to_csv(OUT / "canh_bao_mat_50.csv", index=False)
        print("DỪNG: thành phố mất > 50% ngoài danh sách miễn:\n", vi_pham.to_string())

    # so sánh nhãn từng máy giữa các cách
    ss = pd.concat(cac_may, axis=1)
    doi = {f"{x}_vs_a": {"n_may_doi_nhan": int((ss[x] - ss["a"]).abs().gt(1e-9).sum()),
                         "chenh_log10_median_may_doi": round(float((ss[x] - ss["a"])[(ss[x] - ss["a"]).abs() > 1e-9].median()), 4)
                         if ((ss[x] - ss["a"]).abs() > 1e-9).any() else 0.0,
                         "n_may_mat": int(ss[x].isna().sum())} for x in ["b", "c"]}
    tom["so_sanh"] = {"n_may_tron_ban_dau": int(len(may_tron)), **doi}
    tom["thoi_gian_s"] = round(time.time() - t0, 1)
    (OUT / "so_sanh_cach_abc.json").write_text(json.dumps(tom, ensure_ascii=False, indent=2), encoding="utf-8")

    if CHE_DO_DA_CHON:
        import shutil
        for a, b in [(f"nhan_{CHE_DO_DA_CHON}.parquet", "nhan.parquet"),
                     (f"nhan_theo_nam_{CHE_DO_DA_CHON}.parquet", "nhan_theo_nam.parquet"),
                     (f"fig/phan_phoi_nhan_{CHE_DO_DA_CHON}.png", "fig/phan_phoi_nhan.png")]:
            shutil.copyfile(OUT / a, OUT / b)
    print(json.dumps(tom, ensure_ascii=False, indent=1))
    return 2 if len(vi_pham) else 0


if __name__ == "__main__":
    sys.exit(main())
