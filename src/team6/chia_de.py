"""Bước 4: chia fold theo không gian (luật 4, PREREG mục 2).

Ô vuông 5 km trên EPSG:3035. Mỗi `osmid` gán về MỘT "ô nhà" (ô có nhiều máy của osmid nhất,
hòa → tên ô nhỏ hơn) — PREREG Sửa đổi 2026-11-15 (Bước 4), tránh chuỗi ô nối nhau qua osmid.
Máy cùng ô nhà hoặc cùng `osmid` → cùng nhóm (union-find, để chắc chắn);
nhóm → 5 fold, cân bằng số máy (xáo seed 42, xếp nhóm to trước, bỏ vào fold ít máy nhất).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from pyproj import Transformer

CRS = "EPSG:3035"
O_KM = 5.0      # PREREG mục 2
N_FOLD = 5      # PREREG mục 2
SEED = 42


def doi_toa_do(lon: np.ndarray, lat: np.ndarray, crs: str = CRS) -> tuple[np.ndarray, np.ndarray]:
    tf = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    x, y = tf.transform(np.asarray(lon, float), np.asarray(lat, float))
    return np.asarray(x), np.asarray(y)


def gan_o(x: np.ndarray, y: np.ndarray, o_km: float = O_KM) -> pd.Series:
    s = o_km * 1000
    return pd.Series([f"{i}_{j}" for i, j in zip(np.floor(x / s).astype(int), np.floor(y / s).astype(int))])


def _tim(cha: np.ndarray, i: int) -> int:
    while cha[i] != i:
        cha[i] = cha[cha[i]]
        i = cha[i]
    return i


def gom_nhom(o: pd.Series, osmid: pd.Series) -> np.ndarray:
    """Union-find: cùng ô hoặc cùng osmid (không rỗng) → cùng nhóm. Trả mã nhóm 0..k-1 cho từng máy."""
    n = len(o)
    cha = np.arange(n)
    for khoa in (pd.Series(o).to_numpy(), pd.Series(osmid).to_numpy()):
        dau = {}
        for i, k in enumerate(khoa):
            if k is None or (isinstance(k, float) and np.isnan(k)) or k is pd.NA:
                continue
            if k in dau:
                a, b = _tim(cha, i), _tim(cha, dau[k])
                if a != b:
                    cha[a] = b
            else:
                dau[k] = i
    goc = np.array([_tim(cha, i) for i in range(n)])
    return pd.factorize(goc)[0]


def gan_fold(nhom: np.ndarray, n_fold: int = N_FOLD, seed: int = SEED) -> np.ndarray:
    """Nhóm → fold, cân bằng số máy. Tất định với seed."""
    kt = pd.Series(nhom).value_counts()
    rng = np.random.default_rng(seed)
    thu_tu = kt.index.to_numpy()[rng.permutation(len(kt))]
    kt = kt.reindex(thu_tu).sort_values(ascending=False, kind="stable")
    tai = np.zeros(n_fold, dtype=int)
    fold_cua = {}
    for g, c in kt.items():
        f = int(np.argmin(tai))
        fold_cua[g] = f
        tai[f] += c
    return pd.Series(nhom).map(fold_cua).to_numpy()


def gan_o_nha(o: pd.Series, osmid: pd.Series) -> pd.Series:
    """Ô nhà của từng máy: máy có osmid → ô nhà của osmid đó; máy thiếu osmid → ô của chính nó."""
    d = pd.DataFrame({"o": pd.Series(o).to_numpy(), "osmid": pd.Series(osmid).to_numpy()})
    g = (d.dropna(subset=["osmid"]).groupby(["osmid", "o"]).size().rename("n").reset_index()
         .sort_values(["osmid", "n", "o"], ascending=[True, False, True]))
    nha = g.drop_duplicates("osmid").set_index("osmid").o
    return d.osmid.map(nha).fillna(d.o).rename("o_nha")


def chia(may: pd.DataFrame) -> pd.DataFrame:
    """may: city, location_id, osmid, lon, lat → bảng fold."""
    x, y = doi_toa_do(may.lon.to_numpy(), may.lat.to_numpy())
    out = may[["city", "location_id", "osmid", "osm_type"]].reset_index(drop=True).copy()
    out.insert(0, "ma_may", out.city + "|" + out.location_id.astype(str))
    out["x"], out["y"] = x, y
    out["o"] = gan_o(x, y).to_numpy()
    out["o_nha"] = gan_o_nha(out.o, out.osmid).to_numpy()
    out["nhom"] = gom_nhom(out.o_nha, out.osmid)
    out["fold"] = gan_fold(out.nhom.to_numpy())
    tp = sorted(out.city.unique())
    out["fold_loco"] = out.city.map({c: i for i, c in enumerate(tp)})
    return out
