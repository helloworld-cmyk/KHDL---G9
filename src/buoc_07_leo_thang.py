"""Bước 7: leo thang model, CV lồng nhau.

Dùng: python src/buoc_07_leo_thang.py <nac> [spatial|loco|ca_hai]
  nac ∈ {0, 1, 2, 3, P1, P2, tong, cuoi}
Mỗi nấc ghi outputs/buoc_07/nac_<nac>/ (oof_*.parquet, tham_so_*.csv, tom_tat.json).
`tong` → bang_leo_thang.csv + chọn model cuối theo PREREG mục 6. `cuoi` → model_cuoi.pkl + SHAP.
"""
from __future__ import annotations

import json
import pickle
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from team6 import cham_diem as cd  # noqa: E402
from team6 import leo_thang as lt  # noqa: E402
from team6.de_thi import loai_thanh_pho_de_thi  # noqa: E402
from team6.du_lieu import ROOT  # noqa: E402

OUT = ROOT / "outputs" / "buoc_07"
BANG_NAM = ROOT / "outputs" / "buoc_03" / "nhan_theo_nam.parquet"
FOLDS = ROOT / "outputs" / "buoc_04" / "folds.csv"
DAC = ROOT / "outputs" / "buoc_06" / "dac_trung.parquet"

NAC = {  # nấc: (mô tả, họ model, bộ đặc trưng, dùng độ trễ)
    "1": ("Ridge: đường + cờ thiếu", "ridge", "duong", False),
    "2": ("Ridge: + vị trí, mạng đường", "ridge", "duong_vitri_mang", False),
    "3": ("LightGBM: cùng đặc trưng nấc 2", "lgbm", "duong_vitri_mang", False),
}
CACH = {"spatial": "fold", "loco": "fold_loco"}


def doc():
    bn = loai_thanh_pho_de_thi(pd.read_parquet(BANG_NAM))
    folds = loai_thanh_pho_de_thi(pd.read_csv(FOLDS, dtype={"location_id": str, "osmid": str}))
    dac = loai_thanh_pho_de_thi(pd.read_parquet(DAC)).drop(columns=["x", "y"])
    dac["log_kc_trung_tam"] = np.log1p(dac.kc_trung_tam_km)
    return bn, folds, dac


def luu(nac: str, cach: str, oof: pd.DataFrame, chon: pd.DataFrame | None, giay: float, them: dict | None = None):
    d = OUT / f"nac_{nac}"
    d.mkdir(parents=True, exist_ok=True)
    oof.to_parquet(d / f"oof_{cach}.parquet", index=False)
    if chon is not None:
        chon.to_csv(d / f"tham_so_{cach}.csv", index=False)
    t = cd.tong_hop(oof.assign(fold=oof.fold.astype(str)))
    t.to_csv(d / f"diem_{cach}.csv", index=False)
    cd.theo_nhom(oof, "osm_type").to_csv(d / f"diem_theo_loai_{cach}.csv", index=False)
    tt = {"nac": nac, "cach": cach, "giay": round(giay, 1), "moran_I_phan_du": lt.moran_phan_du(oof),
          **{f"{r.fold}": {"MAE_log10": r.MAE_log10, "MdAPE_pct": r.MdAPE_pct, "phu_80_pct": r.phu_80_pct}
             for r in t.itertuples() if r.fold in ("gop_moi_may", "tb_cac_fold", "sd_cac_fold")},
          **(them or {})}
    (d / f"tom_tat_{cach}.json").write_text(json.dumps(tt, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[nấc {nac} {cach}] MAE gộp {tt['gop_moi_may']['MAE_log10']:.4f}, TB fold "
          f"{tt['tb_cac_fold']['MAE_log10']:.4f} ± {tt['sd_cac_fold']['MAE_log10']:.4f}, "
          f"Moran {tt['moran_I_phan_du']:.3f}, {giay:.0f}s", flush=True)


def main(nac: str, cachs: list[str], mau10: bool = False) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    bn, folds, dac = doc()
    hau = ""
    if mau10:  # chạy thử: 10% máy, chọn theo máy, seed 42 (CLAUDE.md mục 6); ghi ra thư mục riêng
        may = folds[cd.KHOA].drop_duplicates().sample(frac=0.1, random_state=42)
        folds = folds.merge(may, on=cd.KHOA)
        hau = "_mau10"
        print(f"MẪU 10%: {len(folds)} máy", flush=True)
    cache = {}
    for cach in cachs:
        t0 = time.time()
        print(f"== nấc {nac} / {cach}", flush=True)
        if nac == "0":
            o = cd.chay_cv(bn, folds, CACH[cach], lambda: cd.BaselineMedian(theo_tp=True))
            o = o.merge(folds[cd.KHOA + ["x", "y"]].rename(columns={"x": "x_m", "y": "y_m"}), on=cd.KHOA)
            luu("0", cach, o, None, time.time() - t0)
        elif nac in NAC:
            _, ho, bo, tre = NAC[nac]
            cs, cl = lt.BO_DAC_TRUNG[bo]
            o, chon, _ = lt.chay_long_nhau(bn, folds, dac, CACH[cach], ho, cs, cl, tre, cache)
            luu(nac, cach, o, chon, time.time() - t0)
        elif nac in ("P1", "P2"):
            cuoi = json.loads((OUT / "chon_model_cuoi.json").read_text(encoding="utf-8"))
            ho, bo = cuoi["ho_nhanh_phu"], cuoi["bo_nhanh_phu"]
            cs, cl = lt.BO_DAC_TRUNG[bo]
            o, chon, du = lt.chay_long_nhau(bn, folds, dac, CACH[cach], ho, cs, cl, True, cache)
            luu("P1" + hau, cach, o, chon, time.time() - t0, {"ho": ho, "bo": bo})
            t1 = time.time()
            o2 = o.copy()
            them = lt.kriging_phan_du(o2, du)
            o2["pred"], o2["lo"], o2["hi"] = o2.pred + them, o2.lo + them, o2.hi + them
            luu("P2" + hau, cach, o2, chon, time.time() - t0,
                {"ho": ho, "bo": bo, "giay_kriging": round(time.time() - t1, 1)})
        else:
            raise SystemExit(f"nấc lạ: {nac}")


# ---------- tổng hợp + chọn model cuối (PREREG mục 6) ----------
MO_TA = {"0": "Baseline B (median osm_type × TP)", **{k: v[0] for k, v in NAC.items()},
         "P1": "Phụ: model chính tốt nhất + độ trễ không gian", "P2": "Phụ: P1 + kriging phần dư"}


def _mae_fold(nac, cach):
    d = pd.read_csv(OUT / f"nac_{nac}" / f"diem_{cach}.csv", dtype={"fold": str})
    f = d[~d.fold.isin(["gop_moi_may", "tb_cac_fold", "sd_cac_fold"])]
    return f.set_index("fold").MAE_log10, d.set_index("fold")


def tong() -> None:
    rows, giu_hien = [], "0"
    quyet = []
    for cach in ("spatial", "loco"):
        truoc = None
        for nac in ["0", "1", "2", "3", "P1", "P2"]:
            p = OUT / f"nac_{nac}" / f"tom_tat_{cach}.json"
            if not p.exists():
                continue
            tt = json.loads(p.read_text(encoding="utf-8"))
            mf, d = _mae_fold(nac, cach)
            r = {"nac": nac, "model": MO_TA[nac], "cach_chia": cach,
                 "MAE": d.loc["gop_moi_may", "MAE_log10"], "MAE_tb_fold": d.loc["tb_cac_fold", "MAE_log10"],
                 "sd_fold": d.loc["sd_cac_fold", "MAE_log10"], "R2_log10": d.loc["gop_moi_may", "R2_log10"],
                 "MdAPE_pct": d.loc["gop_moi_may", "MdAPE_pct"], "phu_80_pct": d.loc["gop_moi_may", "phu_80_pct"],
                 "moran_I_phan_du": tt["moran_I_phan_du"], "giay": tt["giay"]}
            if truoc is not None:
                r["thay_doi_%_so_nac_truoc"] = 100 * (r["MAE_tb_fold"] / truoc[1] - 1)
                g = cd.giu_nac(mf, truoc[0])
                r.update({"giam_tb_so_nac_truoc": g["giam_tb"], "sd_hieu_so_cap": g["sd_hieu"],
                          "vuot_1sd_so_nac_truoc": g["giu"]})
            mf0 = _mae_fold("0", cach)[0]
            r["thay_doi_%_so_baseline"] = 100 * (mf.mean() / mf0.mean() - 1)
            r["nghi_ro_ri_luat10"] = bool(r["R2_log10"] > 0.95 or r["thay_doi_%_so_baseline"] < -50)
            if cach == "spatial" and nac in ("1", "2", "3"):
                g = cd.giu_nac(mf, _mae_fold(giu_hien, cach)[0])
                r["so_voi_nac_dang_giu"] = giu_hien
                r["giu_theo_PREREG"] = g["giu"]
                quyet.append(f"nấc {nac} vs nấc {giu_hien}: giảm TB {g['giam_tb']:.4f}, sd hiệu {g['sd_hieu']:.4f}"
                             f" → {'GIỮ' if g['giu'] else 'không đáng thêm'}")
                if g["giu"]:
                    giu_hien = nac
                else:
                    r["ghi_chu"] = f"không đáng thêm (không vượt 1 sd so nấc đang giữ {r['so_voi_nac_dang_giu']})"
            rows.append(r)
            truoc = (mf, r["MAE_tb_fold"])
    bang = pd.DataFrame(rows)
    bang.to_csv(OUT / "bang_leo_thang.csv", index=False)
    # luật 5%: model cuối phải giảm ≥ 5% so baseline B trên spatial
    s = bang[bang.cach_chia == "spatial"].set_index("nac")
    cuoi = giu_hien
    if cuoi != "0" and s.loc[cuoi, "thay_doi_%_so_baseline"] > -5:
        quyet.append(f"nấc {cuoi} chỉ giảm {-s.loc[cuoi, 'thay_doi_%_so_baseline']:.1f}% < 5% so baseline → model không có ích")
    chinh = s.loc[[n for n in ("1", "2", "3") if n in s.index]]
    phu = cuoi if cuoi in NAC else chinh.MAE_tb_fold.idxmin()
    out = {"nac_cuoi": cuoi, "mo_ta": MO_TA[cuoi],
           "co_ich_giam_5pct": bool(cuoi != "0" and s.loc[cuoi, "thay_doi_%_so_baseline"] <= -5),
           "quyet_dinh": quyet, "nac_goc_nhanh_phu": phu,
           "ho_nhanh_phu": NAC[phu][1], "bo_nhanh_phu": NAC[phu][2]}
    (OUT / "chon_model_cuoi.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    pd.set_option("display.width", 250)
    print(bang.drop(columns=["model"]).round(4).to_string()); print(json.dumps(out, ensure_ascii=False, indent=2))


# ---------- model cuối + SHAP ----------
def cuoi() -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ch = json.loads((OUT / "chon_model_cuoi.json").read_text(encoding="utf-8"))
    nac = ch["nac_cuoi"]
    if nac not in NAC:
        print("Model cuối là baseline → không có SHAP."); return
    _, ho, bo, _ = NAC[nac]
    cs, cl = lt.BO_DAC_TRUNG[bo]
    bn, folds, dac = doc()
    t0 = time.time()
    # chọn tham số bằng CV 5 fold spatial trên toàn bộ máy train (không báo điểm từ đây)
    diem = {}
    for k in sorted(folds.fold.unique()):
        tr, va = folds[folds.fold != k], folds[folds.fold == k]
        lab = cd.nhan_trong_fold(bn, tr[cd.KHOA])
        a, b = lt.ghep(lab, tr, dac), lt.ghep(lab, va, dac)
        for kh, (p,) in lt.du_doan_luoi(ho, cs, cl, a, a.log10_aadt.to_numpy(), [b]).items():
            diem.setdefault(kh, []).append(float(np.mean(np.abs(b.log10_aadt.to_numpy() - p))))
    tb = {k: np.mean(v) for k, v in diem.items()}
    best = min(tb, key=lambda k: (tb[k], k))
    lab = cd.nhan_trong_fold(bn, folds[cd.KHOA])
    d = lt.ghep(lab, folds, dac)
    mh, m = lt.tao_model_cuoi(ho, cs, cl, best, d, d.log10_aadt.to_numpy())
    goi = {"nac": nac, "ho": ho, "cot_so": cs, "cot_loai": cl, "tham_so": best, "ma_hoa": mh, "model": m,
           "ghi_chu": "Nhãn log10 AADT quy về năm gốc 2023; không dùng city/country/hàng xóm."}
    with open(OUT / "model_cuoi.pkl", "wb") as f:
        pickle.dump(goi, f)
    (OUT / "tham_so_chon.json").write_text(json.dumps(
        {"nac_cuoi": nac, "ho": ho, "bo_dac_trung": bo, "tham_so_model_cuoi": best,
         "mae_cv_chon_tham_so": {k: round(v, 4) for k, v in sorted(tb.items(), key=lambda t: t[1])},
         "luu_y": "MAE ở đây chỉ để chọn tham số, KHÔNG phải điểm báo cáo (điểm báo cáo = vòng ngoài).",
         "tham_so_vong_ngoai": {c: pd.read_csv(OUT / f"nac_{nac}" / f"tham_so_{c}.csv").to_dict("records")
                                for c in ("spatial", "loco") if (OUT / f"nac_{nac}" / f"tham_so_{c}.csv").exists()}},
        ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    # SHAP (đóng góp từng đặc trưng; quan trọng ≠ nhân quả)
    X = mh.transform(d)
    if ho == "lgbm":
        sh = m.predict(X, pred_contrib=True)[:, :-1]
    else:
        sh = X.to_numpy() * m.coef_      # X đã chuẩn hóa (TB train = 0) → đóng góp tuyến tính
    sh = pd.DataFrame(np.abs(sh), columns=X.columns)
    goc = {c: c.split("=")[0] for c in X.columns}
    imp = sh.T.groupby(goc).sum().T.mean().sort_values()
    imp.rename("mean_abs_shap_log10").to_csv(OUT / "shap_trung_binh.csv", index_label="dac_trung")
    (OUT / "fig").mkdir(exist_ok=True)
    fig, ax = plt.subplots(figsize=(7, 0.4 * len(imp) + 1.2), dpi=150)
    ax.barh(imp.index, imp.values, color="#3a6ea5", height=0.6)
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)
    ax.grid(axis="x", color="#dddddd", lw=0.6); ax.set_axisbelow(True)
    ax.set_xlabel("Trung bình |SHAP| (log10 AADT)")
    ax.set_title(f"Mức đóng góp đặc trưng — nấc {nac} ({ho}). Quan trọng ≠ nhân quả", fontsize=10, loc="left")
    fig.tight_layout(); fig.savefig(OUT / "fig" / "shap.png"); plt.close(fig)
    mb = (OUT / "model_cuoi.pkl").stat().st_size / 1e6
    print(f"tham số {best}; model {mb:.1f} MB; {time.time() - t0:.0f}s"); print(imp.sort_values(ascending=False).round(4).to_string())


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] in ("tong", "cuoi"):
        {"tong": tong, "cuoi": cuoi}[a[0]]()
        raise SystemExit
    cach = {"spatial": ["spatial"], "loco": ["loco"], "ca_hai": ["spatial", "loco"]}[a[1] if len(a) > 1 else "ca_hai"]
    main(a[0], cach, mau10="mau10" in a[2:])
