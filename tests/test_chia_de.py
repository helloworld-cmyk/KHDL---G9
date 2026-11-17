"""Test Bước 4: hàm chia fold (dữ liệu giả) + kiểm tra folds.csv thật (bỏ qua nếu chưa chạy)."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from team6 import chia_de
from team6.de_thi import ten_thanh_pho_de_thi

ROOT = Path(__file__).resolve().parents[1]
FOLDS = ROOT / "outputs" / "buoc_04" / "folds.csv"


@pytest.fixture(scope="module")
def folds():
    if not FOLDS.exists():
        pytest.skip("Chưa chạy src/buoc_04_chia_de.py")
    return pd.read_csv(FOLDS, dtype={"location_id": str, "osmid": str, "o": str, "o_nha": str})


def test_osmid_khong_o_nhieu_fold(folds):
    assert (folds.dropna(subset=["osmid"]).groupby("osmid").fold.nunique() > 1).sum() == 0


def test_moi_fold_it_nhat_10_phan_tram(folds):
    assert folds.fold.nunique() == chia_de.N_FOLD
    assert (folds.fold.value_counts() / len(folds)).min() >= 0.10


def test_khong_co_thanh_pho_de_thi(folds):
    assert not (folds.city.str.strip().str.casefold() == ten_thanh_pho_de_thi().casefold()).any()


def test_moi_may_mot_fold_va_moi_o_mot_fold(folds):
    assert not folds.ma_may.duplicated().any()
    assert (folds.groupby("o_nha").fold.nunique() > 1).sum() == 0


def test_loco_moi_thanh_pho_mot_fold(folds):
    assert (folds.groupby("city").fold_loco.nunique() == 1).all()
    assert folds.fold_loco.nunique() == folds.city.nunique()


# ---------- dữ liệu giả ----------
def test_gom_nhom_osmid_vat_hai_o():
    o = pd.Series(["A", "A", "B", "C", "D"])
    osmid = pd.Series(["1", None, "1", "2", None])  # máy 0 (ô A) và 2 (ô B) cùng osmid → A,B chung nhóm
    g = chia_de.gom_nhom(o, osmid)
    assert g[0] == g[1] == g[2] and len({g[0], g[3], g[4]}) == 3


def test_gan_fold_can_bang_va_tat_dinh():
    nhom = np.repeat(np.arange(100), np.random.default_rng(0).integers(1, 30, 100))
    f1, f2 = chia_de.gan_fold(nhom), chia_de.gan_fold(nhom)
    assert (f1 == f2).all()
    n = pd.Series(f1).value_counts()
    assert n.max() - n.min() <= 30
    assert (pd.DataFrame({"g": nhom, "f": f1}).groupby("g").f.nunique() == 1).all()


def test_o_5km_tinh_bang_met():
    # hai điểm cách nhau ~1 km ở Oslo phải cùng ô hoặc ô kề; ô tính theo mét EPSG:3035
    x, y = chia_de.doi_toa_do(np.array([10.75, 10.7680]), np.array([59.91, 59.91]))
    assert 900 < np.hypot(x[1] - x[0], y[1] - y[0]) < 1100


def test_o_nha_moi_osmid_mot_o():
    o = pd.Series(["A", "B", "B", "C", "D"])
    osmid = pd.Series(["1", "1", "1", "2", None])  # osmid 1: 1 máy ở A, 2 máy ở B → nhà = B
    nha = chia_de.gan_o_nha(o, osmid)
    assert list(nha) == ["B", "B", "B", "C", "D"]
    hoa = chia_de.gan_o_nha(pd.Series(["Z", "A"]), pd.Series(["9", "9"]))  # hòa → tên nhỏ hơn
    assert list(hoa) == ["A", "A"]
