"""Bước 3: làm sạch nhãn — mỗi máy (city, location_id) một đáp án.

Thứ tự lọc theo `docs/KE_HOACH_10_BUOC.md` Bước 3. Chỉ số năm tính từ `value` nên
`chi_so_nam` nhận `may_train` để CV (Bước 4+) gọi LẠI trong từng fold (luật 5, PREREG mục 5).
"""
from __future__ import annotations

from typing import Callable

import numpy as np
import pandas as pd

from team6.de_thi import loai_thanh_pho_de_thi, sql_loai_thanh_pho_de_thi
from team6.du_lieu import ket_noi

KHOA_MAY = ["city", "location_id"]
NAM_GOC = 2023  # PREREG mục 5
COT_DOC = ["city", "country", "location_id", "year", "direction", "metric_type", "value", "data_kind",
           "months_covered", "quality_flags", "ml_label_ok", "lon", "lat", "osm_type", "osm_lanes",
           "osm_maxspeed", "osm_oneway_implied", "osmid", "flow_scope"]
COT_THUOC_TINH = ["country", "lon", "lat", "osm_type", "osm_lanes", "osm_maxspeed",
                  "osm_oneway_implied", "osmid", "flow_scope"]


# ---------- đọc ----------
def doc_du_lieu() -> pd.DataFrame:
    """Đọc parquet (chỉ cột cần) và loại thành phố đề thi NGAY khi đọc (SQL) và lần nữa bằng pandas."""
    con = ket_noi()
    df = con.execute(f"SELECT {', '.join(COT_DOC)} FROM clean WHERE {sql_loai_thanh_pho_de_thi()}").df()
    return loai_thanh_pho_de_thi(df)


# ---------- phễu ----------
def dem_may(df: pd.DataFrame) -> pd.Series:
    return df.drop_duplicates(KHOA_MAY).groupby("city").size()


def dong_pheu(ten: str, truoc: pd.DataFrame, sau: pd.DataFrame) -> pd.DataFrame:
    a, b = dem_may(truoc), dem_may(sau).reindex(dem_may(truoc).index, fill_value=0)
    da, db = truoc.groupby("city").size(), sau.groupby("city").size().reindex(a.index, fill_value=0)
    out = pd.DataFrame({"buoc_loc": ten, "thanh_pho": a.index, "so_may_truoc": a.values,
                        "so_may_sau": b.values, "so_dong_truoc": da.values, "so_dong_sau": db.values})
    out["pct_mat"] = np.where(out.so_may_truoc > 0, 100 * (1 - out.so_may_sau / out.so_may_truoc), np.nan)
    return out


# ---------- các bộ lọc (mỗi hàm: df -> df) ----------
def _co(df: pd.DataFrame, co: str) -> pd.Series:
    return df.quality_flags.fillna("").str.contains(co, regex=False)


def loc_chep_trung(df):
    """Bỏ dòng trùng khóa; với same_value_copies chỉ giữ dòng đầu (dòng có ml_label_ok)."""
    trung = _co(df, "duplicate_key") | _co(df, "same_value_copies")
    return df[~trung | df.ml_label_ok.fillna(False)]


def loc_modelled(df):
    mt = df.metric_type.fillna("")
    return df[~mt.str.contains("modelled") & ~df.data_kind.isin(["modelled", "provider_estimated"])]


def loc_chi_aadt(df):
    """PREREG: bỏ AAWT. Chỉ giữ dòng tổng 'AADT' (bỏ TR_/2W_, AAWT_as_AADT, weekday_proxy)."""
    return df[df.metric_type == "AADT"]


def loc_ml_label_ok(df):
    """Các điều kiện còn lại của README (năm, khoảng giá trị, hình học...)."""
    return df[df.ml_label_ok.fillna(False) & df.lon.notna() & df.lat.notna() & (df.value > 0)]


def loc_thang(df):
    return df[df.months_covered.isna() | (df.months_covered >= 9)]


def cong_hai_chieu(df):
    """Cùng máy–năm có >= 2 dòng một chiều khác nhau → cộng lại. Trường hợp khác → báo lỗi."""
    df = df.copy()
    n = df.groupby(KHOA_MAY + ["year"]).value.transform("size")
    mot, nhieu = df[n == 1].copy(), df[n > 1]
    mot["cong_hai_chieu"] = False
    if nhieu.empty:
        return mot
    kt = nhieu.groupby(KHOA_MAY + ["year"]).agg(nd=("direction", "nunique"), n=("direction", "size"),
                                                 co_tong=("direction", lambda s: s.isin(["both", "unknown"]).any()))
    if ((kt.nd != kt.n) | kt.co_tong).any():
        raise ValueError(f"Có máy–năm trùng chiều hoặc lẫn 'both/unknown': {int(((kt.nd != kt.n) | kt.co_tong).sum())}")
    g = nhieu.sort_values("direction").groupby(KHOA_MAY + ["year"], as_index=False)
    cong = g.first()
    cong["value"] = g.value.sum().value.to_numpy()
    cong["direction"] = "cong_" + g.direction.agg(lambda s: "+".join(s)).direction.to_numpy()
    cong["cong_hai_chieu"] = True
    return pd.concat([mot, cong[mot.columns]], ignore_index=True)


BO_LOC: list[tuple[str, Callable]] = [
    ("2_chep_trung", loc_chep_trung),
    ("3_bo_modelled", loc_modelled),
    ("4_bo_aawt_chi_aadt", loc_chi_aadt),
    ("4b_ml_label_ok_con_lai", loc_ml_label_ok),
    ("5_months_covered_ge9", loc_thang),
    ("6_cong_hai_chieu", cong_hai_chieu),
]


def chay_pheu(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Việc 2–6. Trả (bảng máy–năm, phễu). Việc 1 (loại đề thi) đã làm trong `doc_du_lieu`."""
    pheu = []
    for ten, f in BO_LOC:
        sau = f(df)
        pheu.append(dong_pheu(ten, df, sau))
        df = sau
    return df.reset_index(drop=True), pd.concat(pheu, ignore_index=True)


# ---------- việc 6b: một máy, nhiều kiểu đếm qua các năm ----------
CHE_DO_PHAM_VI = {
    "a": "giữ mọi năm (trộn một chiều với cả đường)",
    "b": "máy có năm cả đường (both/đã cộng) → chỉ dùng các năm đó",
    "c": "như b nhưng KHÔNG cộng hai hướng (bỏ máy–năm đã cộng)",
}


def loai_dem(bang_nam: pd.DataFrame) -> pd.Series:
    """Kiểu đếm của từng máy–năm: cong / both / unknown / mot_chieu."""
    return pd.Series(np.select([bang_nam.cong_hai_chieu.astype(bool), bang_nam.direction == "both",
                                bang_nam.direction == "unknown"], ["cong", "both", "unknown"], "mot_chieu"),
                     index=bang_nam.index)


def chon_nam_theo_pham_vi(bang_nam: pd.DataFrame, che_do: str) -> pd.DataFrame:
    if che_do not in CHE_DO_PHAM_VI:
        raise ValueError(f"che_do phải là một trong {list(CHE_DO_PHAM_VI)}")
    if che_do == "a":
        return bang_nam
    d = bang_nam
    if che_do == "c":
        d = d[~d.cong_hai_chieu.astype(bool)]
    ca_duong = loai_dem(d).isin(["both", "cong"])
    may_co = ca_duong.groupby([d.city, d.location_id]).transform("any")
    return d[~may_co | ca_duong].reset_index(drop=True)


# ---------- việc 7: chỉ số năm (tính TRONG FOLD) ----------
def chi_so_nam(bang_nam: pd.DataFrame, may_train: pd.DataFrame | None = None,
               nam_goc: int = NAM_GOC, n_vong: int = 500, tol: float = 1e-10) -> pd.Series:
    """Hiệu ứng cố định: log10(value) = a_máy + b_năm. Chỉ dùng máy trong `may_train` (cột city, location_id).

    Trả Series năm → chỉ số (năm gốc = 100). Máy chỉ có 1 năm không ảnh hưởng b (bị a_máy hấp thụ).
    """
    d = bang_nam
    if may_train is not None:
        d = d.merge(may_train[KHOA_MAY].drop_duplicates(), on=KHOA_MAY, how="inner")
    y = np.log10(d.value.to_numpy())
    m = d.groupby(KHOA_MAY, sort=False).ngroup().to_numpy()
    nam = np.sort(d.year.unique())
    t = np.searchsorted(nam, d.year.to_numpy())
    if nam_goc not in nam:
        raise ValueError(f"Không có máy train nào ở năm gốc {nam_goc}.")
    b = np.zeros(len(nam)); dem_t = np.bincount(t, minlength=len(nam)); dem_m = np.bincount(m)
    for _ in range(n_vong):
        a = np.bincount(m, y - b[t]) / dem_m
        b_moi = np.bincount(t, y - a[m], minlength=len(nam)) / dem_t
        b_moi -= b_moi[np.searchsorted(nam, nam_goc)]
        if np.max(np.abs(b_moi - b)) < tol:
            b = b_moi
            break
        b = b_moi
    return pd.Series(100 * 10 ** b, index=pd.Index(nam, name="year"), name="chi_so")


def quy_ve_nam_goc(bang_nam: pd.DataFrame, chi_so: pd.Series) -> pd.DataFrame:
    """value_quy_doi = value × 100 / chỉ số[năm]. Năm không có trong chỉ số → lỗi (không đoán)."""
    out = bang_nam.copy()
    cs = out.year.map(chi_so)
    if cs.isna().any():
        raise ValueError(f"Thiếu chỉ số cho năm: {sorted(out.year[cs.isna()].unique())}")
    out["value_quy_doi"] = out.value * 100 / cs
    return out


# ---------- việc 8–9 ----------
def gop_theo_may(bang_qd: pd.DataFrame) -> pd.DataFrame:
    """Median các năm đã quy đổi → 1 dòng/máy; thuộc tính lấy theo năm mới nhất; thêm log10."""
    moi = bang_qd.sort_values("year").groupby(KHOA_MAY, as_index=False).last()
    g = bang_qd.groupby(KHOA_MAY, as_index=False).agg(
        aadt=("value_quy_doi", "median"), n_nam=("year", "nunique"), nam_min=("year", "min"),
        nam_max=("year", "max"), co_cong_hai_chieu=("cong_hai_chieu", "any"))
    out = g.merge(moi[KHOA_MAY + COT_THUOC_TINH + ["direction"]], on=KHOA_MAY, how="left")
    out["log10_aadt"] = np.log10(out.aadt)
    return out
