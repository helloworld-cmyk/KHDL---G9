"""Bước 8: sửa lệch cơ cấu mẫu.

Dùng: python src/buoc_08_co_cau.py co_cau | diem | train | tong
- co_cau: đọc mạng đường `drive` (Bước 6, 24 TP train) → co_cau.csv, trong_so.csv, km_theo_tp_loai.csv
- diem:   MAE có trọng số cho baseline B, nấc 3, P1 (OOF Bước 7, không train lại) → diem_co_trong_so.csv
- train:  nấc 3 train có trọng số, CV lồng nhau spatial → nac_3w/
- tong:   so nấc 3w với nấc 3 theo MAE có trọng số, luật 1 sd theo cặp fold → ket_luan.json
Luật a–e chốt trước khi chạy: xem src/team6/co_cau.py.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from team6 import cham_diem as cd  # noqa: E402
from team6 import co_cau as cc  # noqa: E402
from team6 import leo_thang as lt  # noqa: E402
from team6.de_thi import loai_thanh_pho_de_thi, ten_thanh_pho_de_thi  # noqa: E402
from team6.du_lieu import ROOT  # noqa: E402

OUT = ROOT / "outputs" / "buoc_08"
B7 = ROOT / "outputs" / "buoc_07"
CACHE = ROOT / "outputs" / "buoc_06" / "cache"
BANG_NAM = ROOT / "outputs" / "buoc_03" / "nhan_theo_nam.parquet"
FOLDS = ROOT / "outputs" / "buoc_04" / "folds.csv"
DAC = ROOT / "outputs" / "buoc_06" / "dac_trung.parquet"


def doc_may() -> pd.DataFrame:
    """Máy train (không có TP đề thi): khóa + fold + osm_type."""
    f = loai_thanh_pho_de_thi(pd.read_csv(FOLDS, dtype={"location_id": str, "osmid": str}))
    d = loai_thanh_pho_de_thi(pd.read_parquet(DAC))[cd.KHOA + ["osm_type"]]
    return f[cd.KHOA + ["fold"]].merge(d, on=cd.KHOA, how="left")


def p_mang() -> pd.Series:
    t = pd.read_csv(OUT / "co_cau.csv")
    t = t[t.km > 0].set_index("loai")
    return cc.ty_le_mang(t.km)


def w_toan_cuc() -> pd.Series:
    return pd.read_csv(OUT / "trong_so.csv").set_index("loai").trong_so


# ---------- 1–2. cơ cấu + trọng số ----------
def co_cau() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    may = doc_may()
    de_thi = ten_thanh_pho_de_thi()
    cities = sorted(may.city.unique())
    assert de_thi not in cities
    rows = []
    for c in cities:
        p = CACHE / f"vung_{c.lower()}.graphml"
        assert c != de_thi
        t0 = time.time()
        e = cc.doc_canh_graphml(p)
        g = e.groupby(e.loai.fillna("(thiếu)"), dropna=False).km.sum()
        rows += [{"city": c, "loai": k, "km": v} for k, v in g.items()]
        print(f"{c}: {len(e):,} cạnh, {e.km.sum():,.0f} km, {time.time() - t0:.1f}s", flush=True)
    km = pd.DataFrame(rows)
    km.to_csv(OUT / "km_theo_tp_loai.csv", index=False)

    km_loai = km.groupby("loai").km.sum()
    n_may = may.osm_type.fillna("(thiếu)").value_counts()
    t = pd.DataFrame({"km": km_loai, "n_may": n_may}).fillna(0.0)
    t["n_may"] = t.n_may.astype(int)
    t["ty_le_km"] = t.km / t.km.sum()
    t["ty_le_may"] = t.n_may / t.n_may.sum()
    t["mang_co_may"] = (t.km > 0) & (t.n_may > 0)
    t["ty_le_km_phu"] = np.where(t.mang_co_may, t.km / t.km[t.mang_co_may].sum(), np.nan)
    t["ty_le_may_phu"] = np.where(t.mang_co_may, t.n_may / t.n_may[t.mang_co_may].sum(), np.nan)
    t["it_may_khong_dang_tin"] = t.n_may.between(1, 9)
    t = t.sort_values("km", ascending=False).rename_axis("loai").reset_index()
    t.to_csv(OUT / "co_cau.csv", index=False)

    pm = cc.ty_le_mang(t[t.km > 0].set_index("loai").km)
    w = cc.trong_so_theo_loai(may.osm_type, pm)
    tw = pd.DataFrame({"trong_so": w, "truoc_chan": (t.set_index("loai").ty_le_km_phu
                                                     / t.set_index("loai").ty_le_may_phu).reindex(w.index)})
    tw["bi_chan_10"] = tw.truoc_chan > cc.TRAN
    tw = tw.rename_axis("loai").reset_index().sort_values("trong_so", ascending=False)
    tw.to_csv(OUT / "trong_so.csv", index=False)
    wm = cc.gan_trong_so(may.osm_type, w)
    tt = {"so_tp": len(cities), "tong_km": float(t.km.sum()),
          "km_loai_khong_co_may_pct": float(100 * t.km[t.n_may == 0].sum() / t.km.sum()),
          "may_trong_so_0": int((wm == 0).sum()),
          "may_trong_so_0_theo_loai": may.osm_type.fillna("(thiếu)")[wm == 0].value_counts().to_dict(),
          "co_mau_hieu_dung_kish": cc.co_mau_hieu_dung(wm), "so_may": len(may)}
    (OUT / "tom_tat_co_cau.json").write_text(json.dumps(tt, ensure_ascii=False, indent=2), encoding="utf-8")
    print(t.round(4).to_string()); print(tw.round(3).to_string()); print(json.dumps(tt, ensure_ascii=False, indent=2))


# ---------- 3. MAE có trọng số trên OOF Bước 7 ----------
def _diem(oof: pd.DataFrame, w_loai: pd.Series) -> pd.DataFrame:
    o = oof.copy()
    o["w"] = cc.gan_trong_so(o.osm_type, w_loai)
    o["ae"] = (o.y - o.pred).abs()
    rows = []
    for k, g in list(o.groupby(o.fold.astype(str))) + [("gop_moi_may", o)]:
        rows.append({"fold": k, "n_may": len(g), "n_hieu_dung": cc.co_mau_hieu_dung(g.w),
                     "MAE_thuong": g.ae.mean(), "MAE_co_trong_so": cc.mae_co_trong_so(g.y, g.pred, g.w)})
    return pd.DataFrame(rows)


def diem(them: tuple[str, ...] = ()) -> None:
    w = w_toan_cuc()
    nacs = {"0": "Baseline B", "3": "LightGBM nấc 3 (model chính)", "P1": "P1 (phụ: + hàng xóm)", **dict(them)}
    out = []
    for n, mo_ta in nacs.items():
        p = (OUT if n.endswith("w") else B7) / f"nac_{n}" / "oof_spatial.parquet"
        if not p.exists():
            continue
        d = _diem(pd.read_parquet(p), w)
        d.insert(0, "nac", n); d.insert(1, "model", mo_ta)
        out.append(d)
    t = pd.concat(out, ignore_index=True)
    g = t[t.fold == "gop_moi_may"].set_index("nac")
    t["so_baseline_thuong_%"] = t.nac.map(100 * (g.MAE_thuong / g.loc["0", "MAE_thuong"] - 1))
    t["so_baseline_trong_so_%"] = t.nac.map(100 * (g.MAE_co_trong_so / g.loc["0", "MAE_co_trong_so"] - 1))
    t.to_csv(OUT / "diem_co_trong_so.csv", index=False)
    print(t.round(4).to_string())


# ---------- 4. train có trọng số ----------
def train() -> None:
    bn = loai_thanh_pho_de_thi(pd.read_parquet(BANG_NAM))
    folds = loai_thanh_pho_de_thi(pd.read_csv(FOLDS, dtype={"location_id": str, "osmid": str}))
    dac = loai_thanh_pho_de_thi(pd.read_parquet(DAC)).drop(columns=["x", "y"])
    dac["log_kc_trung_tam"] = np.log1p(dac.kc_trung_tam_km)
    pm, wg = p_mang(), w_toan_cuc()

    def w_train(d):  # trọng số tính lại từ máy train của đúng vòng đó
        return cc.gan_trong_so(d.osm_type, cc.trong_so_theo_loai(d.osm_type, pm))

    def w_cham(d):
        return cc.gan_trong_so(d.osm_type, wg)

    cs, cl = lt.BO_DAC_TRUNG["duong_vitri_mang"]
    t0 = time.time()
    o, chon, _ = lt.chay_long_nhau(bn, folds, dac, "fold", "lgbm", cs, cl, False, {}, w_train=w_train, w_cham=w_cham)
    d = OUT / "nac_3w"
    d.mkdir(parents=True, exist_ok=True)
    o.to_parquet(d / "oof_spatial.parquet", index=False)
    chon.to_csv(d / "tham_so_spatial.csv", index=False)
    print(f"nấc 3w spatial: {time.time() - t0:.0f}s", flush=True)
    diem((("3w", "LightGBM nấc 3 train có trọng số"),))


def tong() -> None:
    t = pd.read_csv(OUT / "diem_co_trong_so.csv", dtype={"fold": str})
    f = t[t.fold != "gop_moi_may"]
    kq = {}
    for cot in ("MAE_co_trong_so", "MAE_thuong"):
        a = f[f.nac == "3w"].set_index("fold")[cot]
        b = f[f.nac == "3"].set_index("fold")[cot]
        kq[cot] = cd.giu_nac(a, b)
    giu = bool(kq["MAE_co_trong_so"]["giu"])
    out = {"so_sanh": "nấc 3w (train có trọng số) vs nấc 3", "luat": "PREREG mục 6 + đề xuất e: MAE có trọng số, 1 sd theo cặp fold",
           **{k: {kk: (float(vv) if not isinstance(vv, (bool, np.bool_)) else bool(vv)) for kk, vv in v.items()}
              for k, v in kq.items()},
           "giu_3w": giu, "model_chinh_sau_buoc_8": "3w" if giu else "3"}
    (OUT / "ket_luan.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    {"co_cau": co_cau, "diem": diem, "train": train, "tong": tong}[sys.argv[1]]()
