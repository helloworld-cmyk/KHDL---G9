"""Test Bước 6: đặc trưng hàng xóm không rò rỉ nhãn test."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from team6.dac_trung import tinh_do_tre_khong_gian as tre
from team6.de_thi import ten_thanh_pho_de_thi

ROOT = Path(__file__).resolve().parents[1]
DT = ROOT / "outputs" / "buoc_06" / "dac_trung.parquet"


def _may(ids, xs, nhan=None, city="X"):
    d = pd.DataFrame({"city": city, "location_id": ids, "x": xs, "y": 0.0})
    if nhan is not None:
        d["v"] = nhan
    return d


def test_vi_du_3_may_khong_lot_dap_an():
    # A test (thật 9.000), B = 4.000 và C = 6.000 là train, cách A 300 m
    train = _may(["B", "C"], [300.0, -300.0], [4000.0, 6000.0])
    test = _may(["A"], [0.0], [9000.0])
    r = tre(train, test, r_km=1, cot_nhan="v")
    assert r.do_tre_tb.iloc[0] == pytest.approx(5000)   # không phải 6.333
    assert r.do_tre_n.iloc[0] == 2


def test_doi_nhan_may_test_khong_doi_dac_trung():
    rng = np.random.default_rng(42)
    train = _may([f"t{i}" for i in range(50)], rng.uniform(0, 5000, 50), rng.normal(3.5, .5, 50))
    test = _may([f"s{i}" for i in range(20)], rng.uniform(0, 5000, 20), rng.normal(3.5, .5, 20))
    a = tre(train, test, 1, cot_nhan="v")
    test2 = test.copy(); test2["v"] = test2.v * 100 + 7      # đổi nhãn của MỌI máy test
    b = tre(train, test2, 1, cot_nhan="v")
    pd.testing.assert_frame_equal(a, b)
    test3 = test.drop(columns="v")                           # không có nhãn test vẫn chạy
    pd.testing.assert_frame_equal(a, tre(train, test3, 1, cot_nhan="v"))


def test_may_train_khong_tu_dem_minh_va_bo_cung_nhom():
    train = _may(["a", "b", "c"], [0.0, 100.0, 5000.0], [1.0, 3.0, 9.0])
    train["nhom"] = [0, 1, 1]
    r = tre(train, train, 1, cot_nhan="v")
    assert r.do_tre_tb.tolist()[:2] == [3.0, 1.0] and np.isnan(r.do_tre_tb.iloc[2])
    r2 = tre(train, train, 1, cot_nhan="v", cot_nhom="nhom")
    assert r2.do_tre_tb.iloc[0] == 3.0 and r2.do_tre_n.iloc[1] == 1


def test_khoa_khac_thanh_pho_cung_location_id():
    # location_id trùng giữa TP (Bước 0) → không được coi là "chính nó"
    train = _may(["1"], [0.0], [2.0], city="X")
    test = _may(["1"], [10.0], city="Y")
    assert tre(train, test, 1, cot_nhan="v").do_tre_tb.iloc[0] == 2.0


def test_dac_trung_parquet_khong_co_nhan_va_de_thi():
    if not DT.exists():
        pytest.skip("Chưa chạy src/buoc_06_dac_trung.py")
    d = pd.read_parquet(DT)
    assert not {"aadt", "log10_aadt", "value", "value_quy_doi", "do_tre_tb"} & set(d.columns)
    assert not d.duplicated(["city", "location_id"]).any()
    assert not (d.city.str.casefold() == ten_thanh_pho_de_thi().casefold()).any()


def test_khoa_co_dau_ngan():
    # ("X", "11") và ("X1", "1") không được ghép thành cùng một khóa "X11"
    train = _may(["11"], [0.0], [2.0], city="X")
    test = _may(["1"], [10.0], city="X1")
    assert tre(train, test, 1, cot_nhan="v").do_tre_tb.iloc[0] == 2.0
