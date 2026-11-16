"""Bước 8: sửa lệch cơ cấu mẫu (máy đếm vs mạng đường).

Luật đã chốt TRƯỚC khi chạy (người dùng đồng ý 2026-11-16, đề xuất a–e):
a. Tỷ lệ mạng đường theo km chiều dài (đường hai chiều có 2 cạnh có hướng → mỗi cạnh tính 0,5).
b. Gộp 24 thành phố train (đề thi cuối là thành phố mới).
c. Loại đường của máy không có trong mạng `drive` và máy thiếu `osm_type` → trọng số 0.
d. Chặn trọng số ở 10.
e. Model có trọng số "thắng" theo MAE có trọng số, luật 1 sd theo cặp fold (PREREG mục 6).

Trọng số chỉ dùng loại đường (không dùng nhãn) → không rò rỉ nhãn; vẫn tính lại từ máy train khi train.
"""
from __future__ import annotations

import ast
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pandas as pd

TRAN = 10.0  # (d)
NS = "{http://graphml.graphdrawing.org/xmlns}"


def loai_dau(v) -> str | None:
    """'residential' → 'residential'; "['residential', 'unclassified']" → 'residential'."""
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return None
    s = str(v).strip()
    if s.startswith("["):
        try:
            ds = ast.literal_eval(s)
            return str(ds[0]) if ds else None
        except (ValueError, SyntaxError):
            return s.strip("[]'\" ").split(",")[0].strip("'\" ")
    return s


def doc_canh_graphml(path: Path) -> pd.DataFrame:
    """Đọc cạnh từ graphml của osmnx (đọc từng phần tử, không nạp cả đồ thị).
    Trả bảng: loai (highway đầu tiên), km (đã chia đôi cho đường hai chiều)."""
    khoa = {}
    loai, km = [], []
    for ev, el in ET.iterparse(path, events=("end",)):
        tag = el.tag.replace(NS, "")
        if tag == "key" and el.get("for") == "edge":
            khoa[el.get("id")] = el.get("attr.name")
        elif tag == "edge":
            d = {khoa.get(x.get("key")): x.text for x in el.findall(f"{NS}data")}
            dai = float(d.get("length") or 0.0) / 1000.0
            mot_chieu = str(d.get("oneway", "False")).strip() == "True"
            loai.append(loai_dau(d.get("highway")))
            km.append(dai if mot_chieu else dai / 2.0)
            el.clear()
        elif tag == "node":
            el.clear()
    return pd.DataFrame({"loai": loai, "km": km})


def ty_le_mang(km_theo_loai: pd.Series) -> pd.Series:
    """km theo loại → tỷ lệ (tổng = 1)."""
    s = km_theo_loai.astype(float)
    return s / s.sum()


def trong_so_theo_loai(loai_may: pd.Series, p_mang: pd.Series, tran: float = TRAN) -> pd.Series:
    """Trọng số mỗi loại = p_mang / p_may (p_may tính trên máy CÓ loại nằm trong mạng), chặn ở `tran`.
    Loại không có trong mạng (hoặc thiếu) → 0. Mạng chỉ tính trên các loại có ít nhất 1 máy
    (loại mạng không có máy nào thì không đại diện được; báo riêng ở co_cau.csv)."""
    lm = loai_may.astype("string")
    co = lm[lm.isin(p_mang.index)]
    p_may = co.value_counts(normalize=True)
    pm = p_mang[p_mang.index.isin(p_may.index)]
    pm = pm / pm.sum()
    w = (pm / p_may.reindex(pm.index)).clip(upper=tran)
    return w


def gan_trong_so(loai_may: pd.Series, w_loai: pd.Series) -> np.ndarray:
    return loai_may.astype("string").map(w_loai).fillna(0.0).astype(float).to_numpy()


def mae_co_trong_so(y, pred, w) -> float:
    y, pred, w = map(lambda a: np.asarray(a, float), (y, pred, w))
    return float(np.sum(w * np.abs(y - pred)) / np.sum(w))


def co_mau_hieu_dung(w) -> float:
    """Kish: (Σw)² / Σw² — số máy 'thật sự' sau khi đặt trọng số."""
    w = np.asarray(w, float)
    return float(w.sum() ** 2 / (w ** 2).sum())
