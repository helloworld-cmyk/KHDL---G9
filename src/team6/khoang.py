"""Bước 9: đổi log10 → xe/ngày (Duan) và khoảng 80% (CQR).

Luật chốt TRƯỚC khi chạy (người dùng đồng ý a–c, 2026-11-16):
a. Duan = một hệ số chung = mean(10^phần dư OOF spatial của model cuối).
b. Model phân vị (10%, 90%) dùng tham số cố định của model cuối, không dò.
c. Tiêu chí "phủ 75–85%" chấm trên spatial; LOCO báo thêm.
Chốt thêm trước khi chạy: q̂ của model chốt lấy từ LOCO (đề thi = TP mới); bản spatial lưu kèm.

CQR (Romano 2019): điểm lệch E = max(lo − y, y − hi) trên dữ liệu hiệu chỉnh;
q̂ = phân vị bậc ceil((n+1)(1−α))/n của E; khoảng [lo − q̂, hi + q̂].
Hiệu chỉnh lồng nhau: q̂ cho fold ngoài k chỉ dùng điểm lệch OOF của vòng trong trên máy train ngoài.
"""
from __future__ import annotations

import time

import lightgbm as lgb
import numpy as np
import pandas as pd

from team6 import cham_diem as cd
from team6 import leo_thang as lt

SEED = 42
ALPHA = 0.2          # khoảng 80%
Q_THAP, Q_CAO = 0.1, 0.9


def duan(phan_du_log10) -> float:
    """Hệ số Duan trên thang log10: mean(10^e)."""
    return float(np.mean(10.0 ** np.asarray(phan_du_log10, float)))


def q_hat(diem_lech, alpha: float = ALPHA) -> float:
    e = np.sort(np.asarray(diem_lech, float))
    n = len(e)
    k = int(np.ceil((n + 1) * (1 - alpha)))
    return float(e[min(k, n) - 1])


def diem_lech(y, lo, hi) -> np.ndarray:
    y, lo, hi = map(lambda a: np.asarray(a, float), (y, lo, hi))
    return np.maximum(lo - y, y - hi)


def _tham_so(tham_so: str) -> dict:
    p = dict(kv.split("=") for kv in tham_so.split(";"))
    return {"num_leaves": int(p["num_leaves"]), "min_child_samples": int(p["min_child_samples"]),
            "n_estimators": int(p["n_estimators"])}


def fit_phan_vi(d: pd.DataFrame, cs, cl, tham_so: str):
    """Trả (mã hóa, model q10, model q90), học chỉ từ d."""
    mh = lt.MaHoa(cs, cl, mot_nong=False).fit(d)
    X, y = mh.transform(d), d.log10_aadt.to_numpy()
    p = _tham_so(tham_so)
    ms = []
    for a in (Q_THAP, Q_CAO):
        m = lgb.LGBMRegressor(objective="quantile", alpha=a, learning_rate=0.05, subsample=0.8, subsample_freq=1,
                              colsample_bytree=0.8, random_state=SEED, n_jobs=-1, verbose=-1, **p)
        ms.append(m.fit(X, y))
    return mh, ms[0], ms[1]


def du_doan_phan_vi(goi, d: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    mh, m_lo, m_hi = goi
    X = mh.transform(d)
    lo, hi = m_lo.predict(X), m_hi.predict(X)
    return np.minimum(lo, hi), np.maximum(lo, hi)   # chống phân vị cắt nhau


def cqr_long_nhau(bn, folds, dac, cot_fold: str, cs, cl, tham_so: str, log=print) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Vòng ngoài chấm, vòng trong tạo điểm lệch OOF để tính q̂. Trả (oof, bảng q̂ theo fold)."""
    oof, bang = [], []
    cache = {}

    def nhan(may):
        k = frozenset(map(tuple, may[cd.KHOA].itertuples(index=False, name=None)))
        if k not in cache:
            cache[k] = cd.nhan_trong_fold(bn, may[cd.KHOA])
        return cache[k]

    for k in sorted(folds[cot_fold].unique()):
        t0 = time.time()
        may_tr, may_te = folds[folds[cot_fold] != k], folds[folds[cot_fold] == k]
        f_trong = lt.chia_trong(may_tr, cot_fold)
        e_trong = []
        for j in sorted(f_trong.unique()):
            tr_i, va_i = may_tr[f_trong != j], may_tr[f_trong == j]
            lab = nhan(tr_i)
            a, b = lt.ghep(lab, tr_i, dac), lt.ghep(lab, va_i, dac)
            lo, hi = du_doan_phan_vi(fit_phan_vi(a, cs, cl, tham_so), b)
            e_trong.append(diem_lech(b.log10_aadt, lo, hi))
        q = q_hat(np.concatenate(e_trong))
        lab = nhan(may_tr)
        a, b = lt.ghep(lab, may_tr, dac), lt.ghep(lab, may_te, dac)
        lo, hi = du_doan_phan_vi(fit_phan_vi(a, cs, cl, tham_so), b)
        oof.append(pd.DataFrame({**{c: b[c].to_numpy() for c in cd.KHOA}, "osm_type": b.osm_type.to_numpy(),
                                 "fold": str(k), "y": b.log10_aadt.to_numpy(), "lo_tho": lo, "hi_tho": hi,
                                 "lo_cqr": lo - q, "hi_cqr": hi + q}))
        bang.append({"fold": str(k), "q_hat": q, "n_hieu_chinh": int(sum(map(len, e_trong))),
                     "giay": round(time.time() - t0, 1)})
        log(f"  fold {k}: q̂ = {q:+.4f} (n hiệu chỉnh {bang[-1]['n_hieu_chinh']}, {bang[-1]['giay']}s)")
    return pd.concat(oof, ignore_index=True), pd.DataFrame(bang)


def do_phu(y, lo, hi) -> dict:
    y, lo, hi = map(lambda a: np.asarray(a, float), (y, lo, hi))
    trong = (y >= lo) & (y <= hi)
    return {"n_may": int(len(y)), "phu_pct": float(100 * trong.mean()),
            "duoi_lo_pct": float(100 * (y < lo).mean()), "tren_hi_pct": float(100 * (y > hi).mean()),
            "rong_log10_tb": float(np.mean(hi - lo)),
            "ti_le_hi_tren_lo_trung_vi": float(np.median(10 ** (hi - lo))),
            "rong_xe_trung_vi": float(np.median(10 ** hi - 10 ** lo)),
            "it_may_khong_dang_tin": bool(len(y) < cd.MIN_MAY)}
