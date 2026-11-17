"""Bước 4: chia fold theo không gian → outputs/buoc_04/."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from team6 import chia_de  # noqa: E402
from team6.de_thi import loai_thanh_pho_de_thi  # noqa: E402
from team6.du_lieu import ROOT  # noqa: E402

OUT = ROOT / "outputs" / "buoc_04"
NHAN = ROOT / "outputs" / "buoc_03" / "nhan.parquet"
LOAI_CHINH = ["motorway", "trunk", "primary", "secondary", "tertiary", "residential", "unclassified"]


def main() -> None:
    t0 = time.time()
    (OUT / "fig").mkdir(parents=True, exist_ok=True)
    may = pd.read_parquet(NHAN, columns=["city", "location_id", "osmid", "lon", "lat", "osm_type"])
    may = loai_thanh_pho_de_thi(may)
    f = chia_de.chia(may)
    f.drop(columns=["osm_type"]).to_csv(OUT / "folds.csv", index=False)

    # cơ cấu loại đường × fold
    cc = pd.crosstab(f.osm_type.fillna("(thiếu)"), f.fold)
    pct = (100 * cc / cc.sum()).round(1)
    bang = cc.add_prefix("n_f").join(pct.add_prefix("pct_f"))
    bang["n_tong"] = cc.sum(1)
    bang = bang.sort_values("n_tong", ascending=False)
    bang.to_csv(OUT / "co_cau_fold.csv")
    loco = f.groupby(["fold_loco", "city"]).size().rename("n_may").reset_index()
    loco["it_may_khong_dang_tin"] = loco.n_may < 10
    loco.to_csv(OUT / "loco.csv", index=False)

    so_fold_osmid = f.dropna(subset=["osmid"]).groupby("osmid").fold.nunique()
    so_o_osmid = f.dropna(subset=["osmid"]).groupby("osmid").o.nunique()
    kt_nhom = f.nhom.value_counts()
    kt_o = f.o_nha.value_counts()
    n_fold = f.fold.value_counts().sort_index()
    thieu = {int(k): [t for t in LOAI_CHINH if cc.loc[t, k] == 0] if True else [] for k in cc.columns}
    tom = {"n_may": int(len(f)), "n_thanh_pho": int(f.city.nunique()), "n_o": int(f.o.nunique()),
           "n_nhom": int(f.nhom.nunique()), "n_osmid": int(so_o_osmid.size),
           "n_osmid_vat_nhieu_o": int((so_o_osmid > 1).sum()),
           "n_osmid_nhieu_fold": int((so_fold_osmid > 1).sum()),
           "n_may_doi_sang_o_nha": int((f.o != f.o_nha).sum()), "n_o_nha": int(f.o_nha.nunique()),
           "n_may_thieu_osmid": int(f.osmid.isna().sum()),
           "may_moi_fold": {int(k): int(v) for k, v in n_fold.items()},
           "pct_moi_fold": {int(k): round(100 * v / len(f), 2) for k, v in n_fold.items()},
           "nhom_lon_nhat": {"n_may": int(kt_nhom.iloc[0]),
                             "thanh_pho": f[f.nhom == kt_nhom.index[0]].city.value_counts().to_dict(),
                             "n_o": int(f[f.nhom == kt_nhom.index[0]].o.nunique())},
           "o_dong_nhat": {"o": kt_o.index[0], "n_may": int(kt_o.iloc[0]),
                           "thanh_pho": f[f.o_nha == kt_o.index[0]].city.iloc[0]},
           "so_nhom_moi_fold": {int(k): int(v) for k, v in f.groupby("fold").nhom.nunique().items()},
           "loai_chinh_thieu_theo_fold": thieu,
           "thoi_gian_s": round(time.time() - t0, 1)}
    (OUT / "tom_tat.json").write_text(json.dumps(tom, ensure_ascii=False, indent=2), encoding="utf-8")

    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    tps = f.city.value_counts().index[:6]
    fig, axs = plt.subplots(2, 3, figsize=(15, 9))
    for ax, tp in zip(axs.flat, tps):
        g = f[f.city == tp]
        for k in range(chia_de.N_FOLD):
            h = g[g.fold == k]
            ax.scatter(h.x / 1000, h.y / 1000, s=3, color=f"C{k}", label=f"fold {k}")
        x0, x1 = np.floor(g.x.min() / 5000) * 5, np.ceil(g.x.max() / 5000) * 5
        y0, y1 = np.floor(g.y.min() / 5000) * 5, np.ceil(g.y.max() / 5000) * 5
        for v in np.arange(x0, x1 + 1, 5):
            ax.axvline(v, color="0.85", lw=.5, zorder=0)
        for v in np.arange(y0, y1 + 1, 5):
            ax.axhline(v, color="0.85", lw=.5, zorder=0)
        ax.set_title(f"{tp} ({len(g)} máy)"); ax.set_aspect("equal"); ax.set_xlabel("x km (EPSG:3035)")
    axs.flat[0].legend(markerscale=4, fontsize=8)
    fig.suptitle("Fold không gian, ô 5 km (lưới xám) — 6 thành phố nhiều máy nhất")
    fig.tight_layout(); fig.savefig(OUT / "fig" / "folds.png", dpi=110)
    print(json.dumps(tom, ensure_ascii=False, indent=1))
    print(bang.head(12).to_string())


if __name__ == "__main__":
    main()
