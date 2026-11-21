"""Test Bước 3: hàm nhãn (dữ liệu giả) + kiểm tra đầu ra thật nhan.parquet (bỏ qua nếu chưa chạy)."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from team6 import nhan
from team6.de_thi import ten_thanh_pho_de_thi

ROOT = Path(__file__).resolve().parents[1]
NHAN = ROOT / "outputs" / "buoc_03" / "nhan.parquet"


# ---------- đầu ra thật ----------
@pytest.fixture(scope="module")
def may():
    if not NHAN.exists():
        pytest.skip("Chưa chạy src/buoc_03_nhan.py")
    return pd.read_parquet(NHAN, columns=["city", "location_id", "aadt", "log10_aadt"])


def test_khong_con_thanh_pho_de_thi(may):
    ten = ten_thanh_pho_de_thi().casefold()
    assert not (may.city.str.strip().str.casefold() == ten).any()


def test_moi_may_dung_mot_dong(may):
    assert not may.duplicated(["city", "location_id"]).any()


def test_nhan_duong(may):
    assert (may.aadt > 0).all() and np.isfinite(may.log10_aadt).all()


# ---------- hàm (dữ liệu giả) ----------
def test_vi_du_ke_hoach_quy_ve_nam_goc():
    """Ví dụ trong kế hoạch: 2017=5.000 (chỉ số 95), 2019=5.300 (101) → median ≈ 5.255."""
    b = pd.DataFrame({"city": "A", "location_id": "1", "year": [2017, 2019], "value": [5000., 5300.],
                      "cong_hai_chieu": False})
    cs = pd.Series({2017: 95., 2019: 101., 2023: 100.})
    qd = nhan.quy_ve_nam_goc(b, cs)
    assert qd.value_quy_doi.median() == pytest.approx((5000 * 100 / 95 + 5300 * 100 / 101) / 2)


def test_chi_so_nam_khoi_phuc_va_chi_dung_may_train():
    rng = np.random.default_rng(42)
    that = {2019: 0.0, 2020: -0.08, 2023: 0.0, 2024: 0.01}  # log10
    rows = []
    for i in range(200):
        a = rng.normal(3.5, 0.5)
        for yv, bt in that.items():
            rows.append({"city": "A", "location_id": str(i), "year": yv, "value": 10 ** (a + bt)})
    b = pd.DataFrame(rows)
    train = b[["city", "location_id"]].drop_duplicates().iloc[:100]
    cs = nhan.chi_so_nam(b, train)
    assert cs[2023] == pytest.approx(100)
    assert cs[2020] == pytest.approx(100 * 10 ** -0.08, rel=1e-6)
    # đổi giá trị máy KHÔNG train → chỉ số không đổi
    b2 = b.copy()
    b2.loc[~b2.location_id.isin(train.location_id) & (b2.year == 2020), "value"] *= 50
    pd.testing.assert_series_equal(cs, nhan.chi_so_nam(b2, train))


def test_thieu_nam_goc_bao_loi():
    b = pd.DataFrame({"city": "A", "location_id": "1", "year": [2019, 2020], "value": [1., 2.]})
    with pytest.raises(ValueError):
        nhan.chi_so_nam(b)


def test_cong_hai_chieu():
    b = pd.DataFrame({"city": "A", "location_id": ["1", "1", "2"], "year": 2020,
                      "direction": ["N", "S", "both"], "value": [3000., 2500., 100.]})
    out = nhan.cong_hai_chieu(b).set_index("location_id")
    assert out.loc["1", "value"] == 5500 and bool(out.loc["1", "cong_hai_chieu"])
    assert out.loc["2", "value"] == 100 and not bool(out.loc["2", "cong_hai_chieu"])
    assert len(out) == 2


def test_cong_hai_chieu_lan_both_bao_loi():
    b = pd.DataFrame({"city": "A", "location_id": ["1", "1"], "year": 2020,
                      "direction": ["N", "both"], "value": [3000., 6000.]})
    with pytest.raises(ValueError):
        nhan.cong_hai_chieu(b)


def test_gop_theo_may_mot_dong():
    b = pd.DataFrame({"city": "A", "location_id": ["1", "1", "2"], "year": [2022, 2023, 2023],
                      "value_quy_doi": [100., 300., 50.], "cong_hai_chieu": False, "direction": "both",
                      **{c: None for c in nhan.COT_THUOC_TINH}})
    g = nhan.gop_theo_may(b)
    assert len(g) == 2 and g.set_index("location_id").loc["1", "aadt"] == 200


def test_chon_nam_theo_pham_vi():
    b = pd.DataFrame({"city": "A", "location_id": ["1", "1", "1", "2", "3", "3"],
                      "year": [2015, 2022, 2023, 2020, 2021, 2022],
                      "direction": ["N", "both", "cong_N+S", "S", "cong_N+S", "N"],
                      "value": [1., 2., 3., 4., 5., 6.],
                      "cong_hai_chieu": [False, False, True, False, True, False]})
    a = nhan.chon_nam_theo_pham_vi(b, "a")
    assert len(a) == 6
    bb = nhan.chon_nam_theo_pham_vi(b, "b")
    assert sorted(bb.value) == [2., 3., 4., 5.]   # máy 1 bỏ năm một chiều; máy 2 (chỉ một chiều) giữ
    c = nhan.chon_nam_theo_pham_vi(b, "c")
    assert sorted(c.value) == [2., 4., 6.]        # bỏ máy–năm đã cộng; máy 3 quay về năm một chiều
    with pytest.raises(ValueError):
        nhan.chon_nam_theo_pham_vi(b, "x")
