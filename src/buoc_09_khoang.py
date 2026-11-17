"""Bước 9: đổi về xe/ngày (Duan) + khoảng 80% (CQR) + chốt model.

Dùng: python src/buoc_09_khoang.py duan | cqr <spatial|loco> [mau10] | tong | chot
Luật chốt trước khi chạy: xem src/team6/khoang.py.
"""
from __future__ import annotations

import hashlib
import json
import pickle
import subprocess
import sys
import time
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from team6 import cham_diem as cd  # noqa: E402
from team6 import khoang as kh  # noqa: E402
from team6 import leo_thang as lt  # noqa: E402
from team6.de_thi import loai_thanh_pho_de_thi, ten_thanh_pho_de_thi  # noqa: E402
from team6.du_lieu import ROOT  # noqa: E402

OUT = ROOT / "outputs" / "buoc_09"
B7 = ROOT / "outputs" / "buoc_07"
BANG_NAM = ROOT / "outputs" / "buoc_03" / "nhan_theo_nam.parquet"
FOLDS = ROOT / "outputs" / "buoc_04" / "folds.csv"
DAC = ROOT / "outputs" / "buoc_06" / "dac_trung.parquet"
CACH = {"spatial": "fold", "loco": "fold_loco"}
BO = "duong_vitri_mang"


def tham_so_cuoi() -> str:
    return json.loads((B7 / "tham_so_chon.json").read_text(encoding="utf-8"))["tham_so_model_cuoi"]


def doc():
    bn = loai_thanh_pho_de_thi(pd.read_parquet(BANG_NAM))
    folds = loai_thanh_pho_de_thi(pd.read_csv(FOLDS, dtype={"location_id": str, "osmid": str}))
    dac = loai_thanh_pho_de_thi(pd.read_parquet(DAC)).drop(columns=["x", "y"])
    dac["log_kc_trung_tam"] = np.log1p(dac.kc_trung_tam_km)
    return bn, folds, dac


def doc_oof_nac3(cach: str) -> pd.DataFrame:
    return loai_thanh_pho_de_thi(pd.read_parquet(B7 / "nac_3" / f"oof_{cach}.parquet"))


# ---------- 1–2. Duan ----------
def _tong(g: pd.DataFrame, D: float) -> dict:
    that, tho = (10 ** g.y).sum(), (10 ** g.pred).sum()
    return {"n_may": len(g), "tong_that_xe": that, "tong_tho_xe": tho, "tong_duan_xe": tho * D,
            "lech_tho_pct": 100 * (tho / that - 1), "lech_duan_pct": 100 * (tho * D / that - 1),
            "it_may_khong_dang_tin": len(g) < cd.MIN_MAY}


def duan() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    o = doc_oof_nac3("spatial")
    D = kh.duan(o.y - o.pred)
    ol = doc_oof_nac3("loco")
    D_loco = kh.duan(ol.y - ol.pred)
    rows = []
    for cach, oo in (("spatial", o), ("loco", ol)):
        rows.append({"cach_chia": cach, "pham_vi": "chung", "nhom": "tat_ca", **_tong(oo, D)})
        if cach == "spatial":
            for k, g in oo.groupby(oo.fold.astype(str)):
                rows.append({"cach_chia": cach, "pham_vi": "fold", "nhom": k, **_tong(g, D)})
        for t, g in oo.groupby(oo.osm_type.fillna("(thiếu)")):
            rows.append({"cach_chia": cach, "pham_vi": "loai_duong", "nhom": t, **_tong(g, D),
                         "duan_rieng_loai_tham_khao": kh.duan(g.y - g.pred)})
    t = pd.DataFrame(rows)
    t.to_csv(OUT / "duan.csv", index=False)
    e = o.y - o.pred
    tt = {"duan_spatial_chot": D, "duan_loco_tham_khao": D_loco,
          "phan_du_spatial": {"tb": float(e.mean()), "sd": float(e.std()), "trung_vi": float(e.median()),
                              "p01": float(e.quantile(0.01)), "p99": float(e.quantile(0.99))},
          "ti_le_trung_binh_xe_that_tren_10_mu_pred": float((10 ** o.y).mean() / (10 ** o.pred).mean())}
    (OUT / "duan_tom_tat.json").write_text(json.dumps(tt, ensure_ascii=False, indent=2), encoding="utf-8")
    pd.set_option("display.width", 220)
    print(json.dumps(tt, ensure_ascii=False, indent=2))
    print(t[t.pham_vi != "loai_duong"].round(3).to_string())
    print(t[(t.pham_vi == "loai_duong") & (t.cach_chia == "spatial")].round(3).to_string())


# ---------- 3. CQR ----------
def cqr(cach: str, mau10: bool = False) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    bn, folds, dac = doc()
    hau = ""
    if mau10:
        may = folds[cd.KHOA].drop_duplicates().sample(frac=0.1, random_state=42)
        folds = folds.merge(may, on=cd.KHOA)
        hau = "_mau10"
        print(f"MẪU 10%: {len(folds)} máy", flush=True)
    cs, cl = lt.BO_DAC_TRUNG[BO]
    t0 = time.time()
    print(f"== CQR {cach}{hau}, tham số {tham_so_cuoi()}", flush=True)
    o, q = kh.cqr_long_nhau(bn, folds, dac, CACH[cach], cs, cl, tham_so_cuoi())
    o.to_parquet(OUT / f"cqr_oof_{cach}{hau}.parquet", index=False)
    q.to_csv(OUT / f"cqr_q_hat_{cach}{hau}.csv", index=False)
    print(f"[CQR {cach}{hau}] thô {kh.do_phu(o.y, o.lo_tho, o.hi_tho)['phu_pct']:.1f}%, "
          f"CQR {kh.do_phu(o.y, o.lo_cqr, o.hi_cqr)['phu_pct']:.1f}%, {time.time() - t0:.0f}s", flush=True)


# ---------- 4. độ phủ ----------
def tong() -> None:
    rows = []
    for cach in ("spatial", "loco"):
        o = pd.read_parquet(OUT / f"cqr_oof_{cach}.parquet")
        b7 = doc_oof_nac3(cach)[cd.KHOA + ["lo", "hi"]]
        o = o.merge(b7, on=cd.KHOA, how="left")
        assert o.lo.notna().all()
        o["loai"] = o.osm_type.fillna("(thiếu)")
        for ten, lo, hi in (("tho_phan_vi", "lo_tho", "hi_tho"), ("cqr", "lo_cqr", "hi_cqr"),
                            ("buoc7_phan_du", "lo", "hi")):
            nhom = [("tat_ca", o)] + list(o.groupby("loai"))
            if cach == "loco":
                nhom += [(f"TP:{c}", g) for c, g in o.groupby("city")]
            else:
                nhom += [(f"fold:{k}", g) for k, g in o.groupby("fold")]
            for n, g in nhom:
                rows.append({"cach_chia": cach, "khoang": ten, "nhom": n, **kh.do_phu(g.y, g[lo], g[hi])})
    t = pd.DataFrame(rows)
    t["lech_khoi_80"] = t.phu_pct - 80
    t.to_csv(OUT / "do_phu.csv", index=False)
    pd.set_option("display.width", 220)
    print(t[t.nhom == "tat_ca"].round(3).to_string())
    s = t[(t.cach_chia == "spatial") & (t.khoang == "cqr") & ~t.nhom.str.contains(":")]
    print(s.round(3).to_string())


# ---------- 5. chốt ----------
def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def chot() -> None:
    bn, folds, dac = doc()
    cs, cl = lt.BO_DAC_TRUNG[BO]
    ts = tham_so_cuoi()
    t0 = time.time()
    lab = cd.nhan_trong_fold(bn, folds[cd.KHOA])
    d = lt.ghep(lab, folds, dac)
    goi_pv = kh.fit_phan_vi(d, cs, cl, ts)
    with open(B7 / "model_cuoi.pkl", "rb") as f:
        diem = pickle.load(f)
    assert diem["tham_so"] == ts and diem["cot_so"] == cs and diem["cot_loai"] == cl
    q = {}
    for cach in ("spatial", "loco"):
        o = pd.read_parquet(OUT / f"cqr_oof_{cach}.parquet")
        q[cach] = kh.q_hat(kh.diem_lech(o.y, o.lo_tho, o.hi_tho))
    D = json.loads((OUT / "duan_tom_tat.json").read_text(encoding="utf-8"))["duan_spatial_chot"]
    goi = {"diem": diem, "phan_vi": {"ma_hoa": goi_pv[0], "q10": goi_pv[1], "q90": goi_pv[2]},
           "duan": D, "q_hat": q["loco"], "q_hat_spatial": q["spatial"]}
    p = OUT / "model_chot.pkl"
    with open(p, "wb") as f:
        pickle.dump(goi, f)
    hash_code = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    j = {
        "ngay_chot": time.strftime("%Y-%m-%d"),
        "commit_truoc_khi_chot": hash_code,
        "thanh_pho_de_thi_chua_mo": ten_thanh_pho_de_thi(),
        "nhan": "log10 AADT quy về năm gốc 2023 (PREREG mục 5); chỉ số năm từ mọi máy train",
        "so_may_train": int(len(d)), "so_thanh_pho_train": int(d.city.nunique()),
        "model_diem": {"ho": "lightgbm", "nac": "3", "tham_so": ts, "learning_rate": 0.05, "subsample": 0.8,
                       "colsample_bytree": 0.8, "seed": 42, "file": "outputs/buoc_07/model_cuoi.pkl",
                       "sha256": _sha(B7 / "model_cuoi.pkl")},
        "dac_trung_so": cs, "dac_trung_loai": cl,
        "khong_dung": "city, country, đặc trưng hàng xóm (PREREG Sửa đổi Bước 6)",
        "doi_ve_xe": {"cong_thuc": "xe/ngày = 10^pred × duan", "duan": D,
                      "nguon": "phần dư OOF spatial nấc 3 (luật a)"},
        "khoang_80": {"cach": "CQR, LightGBM phân vị 0,1 / 0,9 cùng tham số model điểm (luật b)",
                      "cong_thuc": "[q10 − q_hat, q90 + q_hat] trên log10; xe/ngày = 10^cận (không nhân Duan)",
                      "q_hat": q["loco"], "nguon_q_hat": "điểm lệch OOF LOCO (đề thi = TP mới; chốt trước khi chạy)",
                      "q_hat_spatial_tp_da_co_may": q["spatial"]},
        "file_goi": "outputs/buoc_09/model_chot.pkl (không commit, .gitignore)", "sha256_goi": _sha(p),
        "phien_ban": {k: version(k) for k in ("lightgbm", "scikit-learn", "pandas", "numpy")},
        "python": sys.version.split()[0],
    }
    (OUT / "model_chot.json").write_text(json.dumps(j, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(j, ensure_ascii=False, indent=2)); print(f"{time.time() - t0:.0f}s")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "cqr":
        cqr(a[1], "mau10" in a[2:])
    else:
        {"duan": duan, "tong": tong, "chot": chot}[a[0]]()
