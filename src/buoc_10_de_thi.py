"""Bước 10: mở đề thi cuối (ĐÚNG MỘT LẦN).

Dùng:
  python src/buoc_10_de_thi.py thu <TP_train>   # chạy thử dây chuyền trên 1 TP train, KHÔNG in điểm
  python src/buoc_10_de_thi.py that             # đề thi thật (TP trong PREREG), từ chối nếu đã chạy
Người dùng đã gõ "Mở đề thi cuối – Bước 10" (2026-11-16).

Quy trình (không đổi gì so với các bước trước):
- Nhãn TP mục tiêu: đúng hàm Bước 3 (chay_pheu → chon_nam_theo_pham_vi "b" → quy_ve_nam_goc → gop_theo_may),
  chỉ số năm CHỈ từ máy train.
- Đặc trưng: đúng hàm Bước 6 (dac_trung_co_ban, mang_duong.chay_thanh_pho, ghep_mang_duong).
- Model: đúng cấu hình outputs/buoc_09/model_chot.json, train lại trên mọi máy train (không có TP mục tiêu).
"""
from __future__ import annotations

import json
import pickle
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from team6 import cham_diem as cd  # noqa: E402
from team6 import co_cau as cc  # noqa: E402
from team6 import dac_trung as dt  # noqa: E402
from team6 import khoang as kh  # noqa: E402
from team6 import leo_thang as lt  # noqa: E402
from team6 import mang_duong  # noqa: E402
from team6 import nhan  # noqa: E402
from team6.chia_de import doi_toa_do  # noqa: E402
from team6.de_thi import loai_thanh_pho_de_thi, ten_thanh_pho_de_thi  # noqa: E402
from team6.du_lieu import ROOT, ket_noi  # noqa: E402

OUT = ROOT / "outputs" / "buoc_10"
BANG_NAM = ROOT / "outputs" / "buoc_03" / "nhan_theo_nam.parquet"
FOLDS = ROOT / "outputs" / "buoc_04" / "folds.csv"
DAC = ROOT / "outputs" / "buoc_06" / "dac_trung.parquet"
CHOT = ROOT / "outputs" / "buoc_09" / "model_chot.json"
GOI = ROOT / "outputs" / "buoc_09" / "model_chot.pkl"
TRONG_SO = ROOT / "outputs" / "buoc_08" / "trong_so.csv"


def doc_tho_thanh_pho(city: str) -> pd.DataFrame:
    """Đọc dữ liệu gốc CHỈ của 1 thành phố (cùng cột như Bước 3)."""
    ten = city.replace("'", "''")
    q = f"SELECT {', '.join(nhan.COT_DOC)} FROM clean WHERE lower(trim(city)) = lower('{ten}')"
    return ket_noi().execute(q).df()


def nhan_muc_tieu(city: str, bn_train: pd.DataFrame, may_train: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    df = doc_tho_thanh_pho(city)
    p1 = nhan.dong_pheu("1_doc_thanh_pho", df, df)
    bang_nam, pheu = nhan.chay_pheu(df)
    bn = nhan.chon_nam_theo_pham_vi(bang_nam, "b")  # PREREG Sửa đổi Bước 3
    pheu = pd.concat([p1, pheu, nhan.dong_pheu("6b_pham_vi_cach_b", bang_nam, bn)], ignore_index=True)
    cs = nhan.chi_so_nam(bn_train, may_train)        # chỉ số năm CHỈ từ máy train
    may = nhan.gop_theo_may(nhan.quy_ve_nam_goc(bn, cs))
    return may, pheu


def dac_trung_muc_tieu(city: str, may: pd.DataFrame, thu_muc: Path) -> tuple[pd.DataFrame, dict]:
    d = dt.dac_trung_co_ban(may)
    md, meta = mang_duong.chay_thanh_pho(city, may, may.country.iloc[0])
    (thu_muc / "mang_duong").mkdir(parents=True, exist_ok=True)
    md.to_parquet(thu_muc / "mang_duong" / f"{city.lower()}.parquet", index=False)
    d = dt.ghep_mang_duong(d, thu_muc / "mang_duong")
    d["log_kc_trung_tam"] = np.log1p(d.kc_trung_tam_km)
    return d, meta


def chay(city: str, that: bool) -> None:
    t0 = time.time()
    thu_muc = OUT if that else OUT / f"_thu_{city.lower()}"
    thu_muc.mkdir(parents=True, exist_ok=True)
    chot = json.loads(CHOT.read_text(encoding="utf-8"))
    cs, cl, ts = chot["dac_trung_so"], chot["dac_trung_loai"], chot["model_diem"]["tham_so"]
    D, q = chot["doi_ve_xe"]["duan"], chot["khoang_80"]["q_hat"]

    # --- train: mọi máy train, bỏ TP mục tiêu (với đề thật: = 19.800 máy của model chốt) ---
    bn = loai_thanh_pho_de_thi(pd.read_parquet(BANG_NAM))
    folds = loai_thanh_pho_de_thi(pd.read_csv(FOLDS, dtype={"location_id": str, "osmid": str}))
    dac = loai_thanh_pho_de_thi(pd.read_parquet(DAC)).drop(columns=["x", "y"])
    dac["log_kc_trung_tam"] = np.log1p(dac.kc_trung_tam_km)
    bn, folds, dac = (x[x.city != city] for x in (bn, folds, dac))
    lab = cd.nhan_trong_fold(bn, folds[cd.KHOA])
    dtr = lt.ghep(lab, folds, dac)
    mh, m = lt.tao_model_cuoi("lgbm", cs, cl, ts, dtr, dtr.log10_aadt.to_numpy())
    goi_pv = kh.fit_phan_vi(dtr, cs, cl, ts)
    bl = cd.BaselineMedian(theo_tp=True).fit(dtr, dtr.log10_aadt)
    print(f"train: {len(dtr)} máy, {dtr.city.nunique()} TP ({time.time() - t0:.0f}s)", flush=True)
    if that:
        assert len(dtr) == chot["so_may_train"] and dtr.city.nunique() == chot["so_thanh_pho_train"]

    # --- nhãn + đặc trưng TP mục tiêu ---
    may, pheu = nhan_muc_tieu(city, bn, folds)
    pheu.to_csv(thu_muc / "pheu_loc.csv", index=False)
    d, meta = dac_trung_muc_tieu(city, may, thu_muc)
    (thu_muc / "mang_duong" / f"{city.lower()}.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    te = may[cd.KHOA + ["log10_aadt", "lon", "lat", "n_nam"]].merge(d, on=cd.KHOA, how="left")
    assert len(te) == len(may) and not te.duplicated(cd.KHOA).any()
    print(f"{city}: {len(te)} máy ({time.time() - t0:.0f}s)", flush=True)

    # --- dự đoán ---
    pred = m.predict(mh.transform(te))
    lo_t, hi_t = kh.du_doan_phan_vi(goi_pv, te)
    b = bl.predict(te)
    x, y = doi_toa_do(te.lon, te.lat)
    out = te[cd.KHOA + ["osm_type", "lon", "lat", "n_nam"]].assign(
        x_m=x, y_m=y, y=te.log10_aadt, pred=pred, lo=lo_t - q, hi=hi_t + q, lo_tho=lo_t, hi_tho=hi_t,
        pred_baseline=b.pred.to_numpy(), lo_baseline=b.lo.to_numpy(), hi_baseline=b.hi.to_numpy(),
        nguon_baseline=b.nguon.to_numpy(),
        xe_that=10 ** te.log10_aadt, xe_tho=10 ** pred, xe_duan=10 ** pred * D,
        xe_lo=10 ** (lo_t - q), xe_hi=10 ** (hi_t + q))
    out["phan_du"] = out.y - out.pred
    out.to_csv(thu_muc / "du_doan_may.csv", index=False)

    kiem = {}
    if that:  # model train lại phải trùng gói đã chốt
        with open(GOI, "rb") as f:
            g = pickle.load(f)
        p0 = g["diem"]["model"].predict(g["diem"]["ma_hoa"].transform(te))
        pv = g["phan_vi"]
        lo0 = pv["q10"].predict(pv["ma_hoa"].transform(te))
        kiem = {"lech_max_pred_so_goi_chot": float(np.max(np.abs(p0 - pred))),
                "lech_max_q10_so_goi_chot": float(np.max(np.abs(np.minimum(lo0, pv["q90"].predict(pv["ma_hoa"].transform(te))) - lo_t)))}
        print(kiem, flush=True)

    tong_hop(out, thu_muc, city, D, q, that, kiem, chot, time.time() - t0)


def tong_hop(o: pd.DataFrame, thu_muc: Path, city: str, D: float, q: float, that: bool, kiem: dict,
             chot: dict, giay: float) -> None:
    w = cc.gan_trong_so(o.osm_type, pd.read_csv(TRONG_SO).set_index("loai").trong_so)
    rows = []
    for ten, p, lo, hi in (("model_chot", o.pred, o.lo, o.hi), ("baseline_B", o.pred_baseline, o.lo_baseline, o.hi_baseline)):
        r = {"model": ten, **cd.thuoc_do(o.y, p, lo, hi), "MAE_log10_co_trong_so": cc.mae_co_trong_so(o.y, p, w),
             "n_hieu_dung_trong_so": cc.co_mau_hieu_dung(w), "tong_xe_that": float(o.xe_that.sum()),
             "tong_xe_tho": float((10 ** p).sum())}
        r["lech_tong_tho_pct"] = 100 * (r["tong_xe_tho"] / r["tong_xe_that"] - 1)
        if ten == "model_chot":
            r["tong_xe_duan"] = float(o.xe_duan.sum())
            r["lech_tong_duan_pct"] = 100 * (r["tong_xe_duan"] / r["tong_xe_that"] - 1)
            r["phu_80_tho_chua_cqr_pct"] = kh.do_phu(o.y, o.lo_tho, o.hi_tho)["phu_pct"]
            r["rong_80_xe_trung_vi"] = float(np.median(o.xe_hi - o.xe_lo))
        rows.append(r)
    t = pd.DataFrame(rows)
    mb = t.set_index("model").MAE_log10
    t["so_baseline_pct"] = 100 * (t.MAE_log10 / mb["baseline_B"] - 1)
    t["nghi_ro_ri_luat10"] = (t.R2_log10 > 0.95) | (t.so_baseline_pct < -50)
    # so với CV (đọc từ file kết quả, không gõ tay)
    b7 = pd.read_csv(ROOT / "outputs" / "buoc_07" / "bang_leo_thang.csv", dtype={"nac": str}).set_index(["nac", "cach_chia"])
    t["MAE_spatial_cv"] = [b7.loc[("3", "spatial"), "MAE"], b7.loc[("0", "spatial"), "MAE"]]
    t["MAE_loco_gop"] = [b7.loc[("3", "loco"), "MAE"], b7.loc[("0", "loco"), "MAE"]]
    loco = pd.read_csv(ROOT / "outputs" / "buoc_07" / "nac_3" / "diem_loco.csv", dtype={"fold": str})
    loco = loco[~loco.fold.isin(["gop_moi_may", "tb_cac_fold", "sd_cac_fold"])]
    t["MAE_loco_tp_min"], t["MAE_loco_tp_max"] = loco.MAE_log10.min(), loco.MAE_log10.max()
    t.insert(0, "thanh_pho", city)
    ten_kq = "ket_qua_cuoi.csv" if that else "ket_qua_thu.csv"
    t.to_csv(thu_muc / ten_kq, index=False)
    oo = o.assign(lo=o.lo, hi=o.hi)
    lo_ai = cd.theo_nhom(oo, "osm_type").merge(
        cd.theo_nhom(o.assign(pred=o.pred_baseline, lo=o.lo_baseline, hi=o.hi_baseline), "osm_type")
        [["osm_type", "MAE_log10", "phu_80_pct"]].rename(columns={"MAE_log10": "MAE_log10_baseline",
                                                                  "phu_80_pct": "phu_80_baseline_pct"}), on="osm_type")
    lo_ai = lo_ai.sort_values("n_may", ascending=False)
    lo_ai.to_csv(thu_muc / "theo_loai_duong.csv", index=False)
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    tt = {"thanh_pho": city, "de_thi_that": that, "commit_luc_chay": head,
          "commit_model_chot": "8e664df", "sha256_goi_chot": chot["sha256_goi"], "duan": D, "q_hat": q,
          "kiem_tra_trung_goi_chot": kiem, "giay": round(giay, 1)}
    (thu_muc / "tom_tat.json").write_text(json.dumps(tt, ensure_ascii=False, indent=2), encoding="utf-8")
    if that:
        pd.set_option("display.width", 250)
        print(t.T.to_string()); print(lo_ai.round(3).to_string())
    else:
        print(f"[THỬ {city}] chạy xong, {len(o)} máy, {len(lo_ai)} loại đường, {giay:.0f}s — KHÔNG in điểm.")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "thu":
        assert a[1].casefold() != ten_thanh_pho_de_thi().casefold(), "chạy thử phải là TP train"
        chay(a[1], that=False)
    elif a[0] == "that":
        if (OUT / "ket_qua_cuoi.csv").exists():
            raise SystemExit("ĐÃ mở đề thi một lần (outputs/buoc_10/ket_qua_cuoi.csv tồn tại) — không chạy lại.")
        mang_duong.MO_DE_THI = True
        chay(ten_thanh_pho_de_thi(), that=True)
