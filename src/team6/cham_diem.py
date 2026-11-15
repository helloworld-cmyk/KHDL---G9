"""Chấm điểm dùng chung (Bước 5 trở đi) + nhãn trong fold + baseline A/B.

Thước đo theo PREREG mục 3: chính MAE log10; phụ MAPE (%) trên xe/ngày, MAE theo loại đường,
độ phủ và độ rộng khoảng 80%. Thêm MdAPE và R² log10 để tham khảo.
"""
from __future__ import annotations

from typing import Callable, Iterable

import numpy as np
import pandas as pd

from team6 import nhan

KHOA = nhan.KHOA_MAY
MIN_MAY = 10  # PREREG mục 4 + luật 8


# ---------- nhãn trong fold (luật 5) ----------
def nhan_trong_fold(bang_nam: pd.DataFrame, may_train: pd.DataFrame) -> pd.DataFrame:
    """Chỉ số năm CHỈ từ máy train → quy mọi máy (train + test) về năm gốc → 1 dòng/máy."""
    cs = nhan.chi_so_nam(bang_nam, may_train)
    return nhan.gop_theo_may(nhan.quy_ve_nam_goc(bang_nam, cs))


# ---------- baseline ----------
class BaselineMedian:
    """A: median log10 theo osm_type (fallback median chung khi < 10 máy train hoặc thiếu osm_type).
    B (theo_tp=True): median theo osm_type × city, fallback A khi nhóm < 10 máy train.
    Khoảng 80% = phân vị 10%–90% của chính nhóm được dùng."""

    def __init__(self, theo_tp: bool = False, min_may: int = MIN_MAY):
        self.theo_tp, self.min_may = theo_tp, min_may

    @staticmethod
    def _tk(g):
        return pd.DataFrame({"m": g.median(), "lo": g.quantile(.1), "hi": g.quantile(.9), "n": g.size()})

    def fit(self, d: pd.DataFrame, y: pd.Series):
        y = pd.Series(np.asarray(y), index=d.index)
        self.chung = pd.Series({"m": y.median(), "lo": y.quantile(.1), "hi": y.quantile(.9)})
        a = self._tk(y.groupby(d.osm_type))
        self.a = a[a.n >= self.min_may]
        if self.theo_tp:
            b = self._tk(y.groupby([d.osm_type, d.city]))
            self.b = b[b.n >= self.min_may]
        return self

    def predict(self, d: pd.DataFrame) -> pd.DataFrame:
        out = pd.DataFrame(index=d.index, columns=["pred", "lo", "hi"], dtype=float)
        out["nguon"] = "chung"
        out[["pred", "lo", "hi"]] = self.chung[["m", "lo", "hi"]].to_numpy()
        ka = d.osm_type
        co_a = ka.isin(self.a.index)
        out.loc[co_a, ["pred", "lo", "hi"]] = self.a.loc[ka[co_a], ["m", "lo", "hi"]].to_numpy()
        out.loc[co_a, "nguon"] = "A_osm_type"
        if self.theo_tp:
            kb = pd.MultiIndex.from_arrays([d.osm_type, d.city])
            co_b = np.asarray(kb.isin(self.b.index))
            out.loc[co_b, ["pred", "lo", "hi"]] = self.b.loc[kb[co_b], ["m", "lo", "hi"]].to_numpy()
            out.loc[co_b, "nguon"] = "B_osm_type_x_tp"
        return out


# ---------- thước đo ----------
def thuoc_do(y_log10, pred_log10, lo=None, hi=None) -> dict:
    y, p = np.asarray(y_log10, float), np.asarray(pred_log10, float)
    that, doan = 10 ** y, 10 ** p
    ape = np.abs(doan - that) / that * 100
    r = {"n_may": int(len(y)), "MAE_log10": float(np.mean(np.abs(y - p))),
         "MAPE_pct": float(np.mean(ape)), "MdAPE_pct": float(np.median(ape)),
         "R2_log10": float(1 - np.sum((y - p) ** 2) / np.sum((y - y.mean()) ** 2)) if len(y) > 1 else np.nan}
    if lo is not None and hi is not None:
        lo, hi = np.asarray(lo, float), np.asarray(hi, float)
        r["phu_80_pct"] = float(np.mean((y >= lo) & (y <= hi)) * 100)
        r["rong_80_log10"] = float(np.mean(hi - lo))
    r["it_may_khong_dang_tin"] = r["n_may"] < MIN_MAY
    return r


def theo_nhom(df: pd.DataFrame, nhom: str) -> pd.DataFrame:
    """df có y, pred, lo, hi + cột nhóm → bảng thước đo theo nhóm."""
    rows = []
    for k, g in df.groupby(df[nhom].fillna("(thiếu)")):
        rows.append({nhom: k, **thuoc_do(g.y, g.pred, g.lo, g.hi)})
    return pd.DataFrame(rows)


# ---------- chạy CV ----------
def chay_cv(bang_nam: pd.DataFrame, folds: pd.DataFrame, cot_fold: str,
            tao_model: Callable[[], object], dac_trung: Iterable[str] = ("osm_type", "city")) -> pd.DataFrame:
    """Trả dự đoán ngoài fold (1 dòng/máy). Nhãn + model chỉ học từ máy train của fold."""
    dt = list(dac_trung)
    oof = []
    for k in sorted(folds[cot_fold].unique()):
        tr = folds.loc[folds[cot_fold] != k, KHOA]
        te = folds.loc[folds[cot_fold] == k, KHOA]
        lab = nhan_trong_fold(bang_nam, tr)
        dtr = lab.merge(tr, on=KHOA, how="inner")
        dte = lab.merge(te, on=KHOA, how="inner")
        m = tao_model().fit(dtr[dt], dtr.log10_aadt)
        p = m.predict(dte[dt])
        oof.append(pd.DataFrame({**{c: dte[c].to_numpy() for c in KHOA + ["osm_type"]},
                                 "fold": k, "y": dte.log10_aadt.to_numpy(),
                                 "pred": p.pred.to_numpy(), "lo": p.lo.to_numpy(), "hi": p.hi.to_numpy(),
                                 "nguon": p.nguon.to_numpy()}))
    return pd.concat(oof, ignore_index=True)


def tong_hop(oof: pd.DataFrame) -> pd.DataFrame:
    """Điểm từng fold + gộp mọi máy + trung bình ± sd giữa các fold."""
    rows = [{"fold": str(k), **thuoc_do(g.y, g.pred, g.lo, g.hi)} for k, g in oof.groupby("fold")]
    f = pd.DataFrame(rows)
    gop = {"fold": "gop_moi_may", **thuoc_do(oof.y, oof.pred, oof.lo, oof.hi)}
    so = [c for c in f.columns if c not in ("fold", "n_may", "it_may_khong_dang_tin")]
    tb = {"fold": "tb_cac_fold", "n_may": int(f.n_may.sum()), **f[so].mean().to_dict(),
          "it_may_khong_dang_tin": False}
    sd = {"fold": "sd_cac_fold", "n_may": int(f.n_may.sum()), **f[so].std(ddof=1).to_dict(),
          "it_may_khong_dang_tin": False}
    return pd.concat([f, pd.DataFrame([gop, tb, sd])], ignore_index=True)


# ---------- luật giữ nấc (PREREG mục 6, Sửa đổi Bước 5) ----------
def giu_nac(mae_moi_theo_fold, mae_cu_theo_fold) -> dict:
    """d_k = MAE_mới,k − MAE_cũ,k cùng fold. Giữ nấc mới nếu −mean(d) ≥ sd(d) (ddof=1)."""
    moi = pd.Series(mae_moi_theo_fold).sort_index()
    cu = pd.Series(mae_cu_theo_fold).sort_index()
    if not moi.index.equals(cu.index):
        raise ValueError("Hai nấc phải có cùng tập fold.")
    d = moi - cu
    giam, sd = float(-d.mean()), float(d.std(ddof=1))
    return {"giam_tb": giam, "sd_hieu": sd, "giu": bool(giam >= sd and giam > 0),
            "giam_pct": float(100 * giam / cu.mean())}
