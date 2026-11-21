"""Bước 7: leo thang model với CV lồng nhau.

Nhánh chính (PREREG Sửa đổi Bước 6): KHÔNG dùng đặc trưng hàng xóm, KHÔNG dùng `city`/`country`.
Nhánh phụ: + độ trễ không gian (r chọn ở vòng trong) và kriging phần dư.

CV lồng nhau (luật 6):
- vòng ngoài: fold spatial (5) hoặc LOCO (24);
- vòng trong: chia lại phần train ngoài theo không gian (spatial: 4 fold còn lại; LOCO: 4 nhóm thành phố);
- MỌI thứ phụ thuộc nhãn (chỉ số năm, độ trễ không gian, nhóm loại đường hiếm, trung vị điền thiếu)
  tính lại từ máy train của đúng vòng đó.
"""
from __future__ import annotations

import itertools
import time

import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from sklearn.linear_model import Ridge

from team6 import cham_diem as cd
from team6.dac_trung import tinh_do_tre_khong_gian

KHOA = cd.KHOA
SEED = 42
MIN_LOAI = 10  # loại đường < 10 máy train → "khac" (luật 8)

COT_DUONG_SO = ["osm_lanes", "osm_maxspeed", "osm_oneway_implied", "thieu_lan", "thieu_toc_do",
                "thieu_oneway", "thieu_osm_type"]
COT_LOAI = ["osm_type", "flow_scope"]
COT_VI_TRI_MANG = ["log_kc_trung_tam", "mat_do_duong_1km", "betweenness_pct", "thieu_mang_duong"]
COT_TRE = ["do_tre_tb", "log_do_tre_n", "thieu_do_tre"]

BO_DAC_TRUNG = {
    "duong": (COT_DUONG_SO, COT_LOAI),
    "duong_vitri_mang": (COT_DUONG_SO + COT_VI_TRI_MANG, COT_LOAI),
}

LUOI_RIDGE = [{"alpha": a} for a in (0.1, 1.0, 10.0, 100.0)]
LUOI_LGBM = [{"num_leaves": nl, "min_child_samples": mc, "n_estimators": ne}
             for nl, mc, ne in itertools.product((15, 31, 63), (20, 50), (200, 500))]
R_LUOI_KM = (0.5, 1.0, 2.0, 5.0)


# ---------- mã hóa (học từ train) ----------
class MaHoa:
    def __init__(self, cot_so, cot_loai, mot_nong: bool):
        self.cot_so, self.cot_loai, self.mot_nong = list(cot_so), list(cot_loai), mot_nong

    def fit(self, d: pd.DataFrame):
        self.loai = {}
        for c in self.cot_loai:
            vc = d[c].value_counts()
            self.loai[c] = sorted(vc[vc >= MIN_LOAI].index.astype(str)) + ["khac"]
        so = d[self.cot_so].astype(float)
        self.trung_vi = so.median()
        if self.mot_nong:
            x = so.fillna(self.trung_vi)
            self.tb, self.sd = x.mean(), x.std(ddof=0).replace(0, 1.0)
        return self

    def transform(self, d: pd.DataFrame) -> pd.DataFrame:
        so = d[self.cot_so].astype(float)
        out = {}
        if self.mot_nong:
            x = (so.fillna(self.trung_vi) - self.tb) / self.sd
            out.update({c: x[c].to_numpy() for c in self.cot_so})
        else:
            out.update({c: so[c].to_numpy() for c in self.cot_so})
        for c in self.cot_loai:
            v = d[c].astype("string").fillna("khac")
            v = v.where(v.isin(self.loai[c]), "khac")
            if self.mot_nong:
                for k in self.loai[c]:
                    out[f"{c}={k}"] = (v == k).astype(float).to_numpy()
            else:
                out[c] = pd.Categorical(v, categories=self.loai[c])
        return pd.DataFrame(out, index=d.index)


# ---------- dự đoán cho cả lưới tham số ----------
def du_doan_luoi(ho: str, cot_so, cot_loai, dtr, ytr, dva_list, w=None):
    """Fit trên dtr, trả {khóa tham số: [pred cho từng d trong dva_list]} cho mọi điểm lưới.
    w: trọng số mẫu cho train (Bước 8), None = không trọng số."""
    mh = MaHoa(cot_so, cot_loai, mot_nong=(ho == "ridge")).fit(dtr)
    Xtr = mh.transform(dtr)
    Xva = [mh.transform(d) for d in dva_list]
    out = {}
    if ho == "ridge":
        for p in LUOI_RIDGE:
            m = Ridge(alpha=p["alpha"]).fit(Xtr, ytr, sample_weight=w)
            out[_khoa(p)] = [m.predict(x) for x in Xva]
    else:
        nes = sorted({p["n_estimators"] for p in LUOI_LGBM})
        for nl, mc in sorted({(p["num_leaves"], p["min_child_samples"]) for p in LUOI_LGBM}):
            m = _lgbm(nl, mc, max(nes)).fit(Xtr, ytr, sample_weight=w)
            for ne in nes:
                out[_khoa({"num_leaves": nl, "min_child_samples": mc, "n_estimators": ne})] = \
                    [m.predict(x, num_iteration=ne) for x in Xva]
    return out


def _lgbm(nl, mc, ne):
    return lgb.LGBMRegressor(num_leaves=nl, min_child_samples=mc, n_estimators=ne, learning_rate=0.05,
                             subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
                             random_state=SEED, n_jobs=-1, verbose=-1)


def _khoa(p: dict) -> str:
    return ";".join(f"{k}={v}" for k, v in sorted(p.items()))


def tao_model_cuoi(ho: str, cot_so, cot_loai, tham_so: str, dtr, ytr, w=None):
    p = dict(kv.split("=") for kv in tham_so.split(";"))
    mh = MaHoa(cot_so, cot_loai, mot_nong=(ho == "ridge")).fit(dtr)
    X = mh.transform(dtr)
    if ho == "ridge":
        m = Ridge(alpha=float(p["alpha"])).fit(X, ytr, sample_weight=w)
    else:
        m = _lgbm(int(p["num_leaves"]), int(p["min_child_samples"]), int(p["n_estimators"])).fit(
            X, ytr, sample_weight=w)
    return mh, m


# ---------- ghép nhãn + đặc trưng ----------
def ghep(lab: pd.DataFrame, may: pd.DataFrame, dac: pd.DataFrame) -> pd.DataFrame:
    """lab: nhãn trong fold (1 dòng/máy). Chỉ lấy log10_aadt từ lab; đặc trưng từ bảng Bước 6."""
    d = may[KHOA + ["x", "y", "nhom"]].merge(lab[KHOA + ["log10_aadt"]], on=KHOA, how="inner")
    return d.merge(dac, on=KHOA, how="left")


def them_tre(dtr: pd.DataFrame, dva_list, r_km: float):
    """Độ trễ không gian: train tự tính (bỏ chính nó + cùng nhóm ô), val/test chỉ từ nhãn train."""
    def _gan(d, t):
        d = d.copy()
        d["do_tre_tb"] = t.do_tre_tb.to_numpy()
        d["log_do_tre_n"] = np.log1p(t.do_tre_n.to_numpy())
        d["thieu_do_tre"] = t.do_tre_tb.isna().astype(int).to_numpy()
        return d
    tr = _gan(dtr, tinh_do_tre_khong_gian(dtr, dtr, r_km, cot_nhan="log10_aadt", cot_nhom="nhom"))
    return tr, [_gan(d, tinh_do_tre_khong_gian(dtr, d, r_km, cot_nhan="log10_aadt")) for d in dva_list]


# ---------- vòng trong ----------
def chia_trong(may_tr: pd.DataFrame, cot_fold: str) -> pd.Series:
    """Nhãn fold vòng trong cho máy train ngoài. Spatial: giữ fold gốc (4 còn lại).
    LOCO: 4 nhóm thành phố, gán tham lam theo số máy (lớn trước, vào nhóm nhỏ nhất)."""
    if cot_fold == "fold":
        return may_tr["fold"].astype(int)
    n = may_tr.city.value_counts()
    tong, gan = [0, 0, 0, 0], {}
    for c, k in sorted(n.items(), key=lambda t: (-t[1], t[0])):
        j = int(np.argmin(tong)); gan[c] = j; tong[j] += k
    return may_tr.city.map(gan).astype(int)


def chay_long_nhau(bn, folds, dac, cot_fold: str, ho: str, cot_so, cot_loai,
                   dung_tre: bool = False, nhan_cache: dict | None = None, log=print,
                   w_train=None, w_cham=None):
    """Trả (oof ngoài, bảng tham số chọn, phần dư vòng trong cho máy train ngoài).
    Bước 8 (tùy chọn): w_train(d_train) → trọng số mẫu tính TỪ máy train của đúng vòng đó;
    w_cham(d) → trọng số chấm điểm vòng trong (MAE có trọng số). None = như Bước 7."""
    nhan_cache = {} if nhan_cache is None else nhan_cache

    def nhan(may_tr):
        k = frozenset(map(tuple, may_tr[KHOA].itertuples(index=False, name=None)))
        if k not in nhan_cache:
            nhan_cache[k] = cd.nhan_trong_fold(bn, may_tr[KHOA])
        return nhan_cache[k]

    cs = list(cot_so) + (COT_TRE if dung_tre else [])
    r_luoi = R_LUOI_KM if dung_tre else (None,)
    oof, chon, du_trong = [], [], []
    for k in sorted(folds[cot_fold].unique()):
        t0 = time.time()
        may_tr = folds[folds[cot_fold] != k]
        may_te = folds[folds[cot_fold] == k]
        f_trong = chia_trong(may_tr, cot_fold)
        diem = {}       # (r, khóa) → list MAE theo fold trong
        du = {}         # (r, khóa) → list DataFrame phần dư vòng trong
        for j in sorted(f_trong.unique()):
            tr_i, va_i = may_tr[f_trong != j], may_tr[f_trong == j]
            lab = nhan(tr_i)
            dtr, dva = ghep(lab, tr_i, dac), ghep(lab, va_i, dac)
            for r in r_luoi:
                a, b = (them_tre(dtr, [dva], r) if r else (dtr, [dva]))
                wa = w_train(a) if w_train else None
                wc = w_cham(b[0]) if w_cham else np.ones(len(b[0]))
                for kh, (p,) in du_doan_luoi(ho, cs, cot_loai, a, a.log10_aadt.to_numpy(), b, w=wa).items():
                    e = b[0].log10_aadt.to_numpy() - p
                    diem.setdefault((r, kh), []).append(float(np.sum(wc * np.abs(e)) / np.sum(wc)))
                    du.setdefault((r, kh), []).append(pd.DataFrame({**{c: b[0][c].to_numpy() for c in KHOA},
                                                                    "x": b[0].x.to_numpy(), "y": b[0].y.to_numpy(),
                                                                    "du": e}))
        tb = {kk: float(np.mean(v)) for kk, v in diem.items()}
        best = min(tb, key=lambda kk: (tb[kk], str(kk)))
        r_best, kh_best = best
        du_best = pd.concat(du[best], ignore_index=True)
        q10, q90 = np.quantile(du_best.du, [0.1, 0.9])
        # refit trên toàn bộ train ngoài
        lab = nhan(may_tr)
        dtr, dte = ghep(lab, may_tr, dac), ghep(lab, may_te, dac)
        if r_best:
            dtr, (dte,) = them_tre(dtr, [dte], r_best)
        mh, m = tao_model_cuoi(ho, cs, cot_loai, kh_best, dtr, dtr.log10_aadt.to_numpy(),
                               w=w_train(dtr) if w_train else None)
        p = m.predict(mh.transform(dte))
        oof.append(pd.DataFrame({**{c: dte[c].to_numpy() for c in KHOA}, "osm_type": dte.osm_type.to_numpy(),
                                 "x_m": dte.x.to_numpy(), "y_m": dte.y.to_numpy(), "fold": k,
                                 "y_true": dte.log10_aadt.to_numpy(), "pred": p, "lo": p + q10, "hi": p + q90,
                                 "nguon": f"{ho}"}))
        du_best["fold_ngoai"] = k
        du_trong.append(du_best)
        chon.append({"fold": str(k), "r_km": r_best, "tham_so": kh_best, "mae_trong": tb[best],
                     "q10": float(q10), "q90": float(q90), "giay": round(time.time() - t0, 1)})
        log(f"  fold {k}: {kh_best} r={r_best} MAE trong {tb[best]:.4f} ({time.time() - t0:.1f}s)")
    o = pd.concat(oof, ignore_index=True).rename(columns={"y_true": "y"})
    return o, pd.DataFrame(chon), pd.concat(du_trong, ignore_index=True)


# ---------- kriging phần dư (nhánh phụ) ----------
def kriging_phan_du(oof: pd.DataFrame, du_trong: pd.DataFrame, max_diem: int = 2000) -> np.ndarray:
    """Cộng thêm phần dư dự đoán bằng GP (Matern ν=0,5 + nhiễu trắng) theo từng (fold ngoài, TP).
    Chỉ học từ phần dư VÒNG TRONG của máy train ngoài (ngoài mẫu)."""
    from sklearn.gaussian_process import GaussianProcessRegressor
    from sklearn.gaussian_process.kernels import ConstantKernel, Matern, WhiteKernel
    them = np.zeros(len(oof))
    rng = np.random.default_rng(SEED)
    oof = oof.reset_index(drop=True)
    for (k, c), g in oof.groupby(["fold", "city"]):
        tr = du_trong[(du_trong.fold_ngoai.astype(str) == str(k)) & (du_trong.city == c)]
        if len(tr) < MIN_LOAI:
            continue
        if len(tr) > max_diem:
            tr = tr.iloc[rng.choice(len(tr), max_diem, replace=False)]
        X = tr[["x", "y"]].to_numpy() / 1000  # du_trong: x, y = tọa độ
        tam = X.mean(0)
        ker = ConstantKernel(0.01, (1e-4, 1)) * Matern(1.0, (0.05, 50), nu=0.5) + WhiteKernel(0.05, (1e-4, 1))
        gp = GaussianProcessRegressor(ker, normalize_y=False, random_state=SEED).fit(X - tam, tr.du.to_numpy())
        them[g.index.to_numpy()] = gp.predict(g[["x_m", "y_m"]].to_numpy() / 1000 - tam)
    return them


# ---------- Moran's I phần dư ----------
def moran_phan_du(oof: pd.DataFrame, k: int = 8) -> float:
    """Moran's I toàn cục, trọng số k láng giềng gần nhất CÙNG thành phố, chuẩn hóa theo dòng.
    oof: y (nhãn), pred, x_m, y_m (tọa độ mét), city."""
    z = (oof.y - oof.pred).to_numpy()
    z = z - z.mean()
    tu, mau = 0.0, 0.0
    for _, g in oof.reset_index(drop=True).groupby("city"):
        if len(g) <= k:
            continue  # TP quá ít máy: bỏ khỏi Moran
        idx = g.index.to_numpy()
        _, nb = cKDTree(g[["x_m", "y_m"]].to_numpy()).query(g[["x_m", "y_m"]].to_numpy(), k=k + 1)
        nb = idx[nb[:, 1:]]
        tu += float(np.sum(z[idx] * z[nb].mean(1)))
        mau += float(np.sum(z[idx] ** 2))
    return tu / mau if mau else np.nan  # trọng số chuẩn hóa dòng → n/S0 = 1
