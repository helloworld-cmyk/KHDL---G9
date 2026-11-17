import numpy as np
import pytest

from team6 import khoang as kh


def test_duan_vi_du_ke_hoach():
    # phần dư −0,3; 0; +0,3 → (0,501 + 1 + 1,995) / 3 ≈ 1,165
    assert kh.duan([-0.3, 0.0, 0.3]) == pytest.approx(1.165, abs=0.001)
    assert kh.duan([0.0, 0.0]) == 1.0


def test_q_hat_bac_huu_han():
    # n = 9, α = 0,2 → k = ceil(10 × 0,8) = 8 → phần tử thứ 8
    e = np.arange(1, 10, dtype=float)
    assert kh.q_hat(e, 0.2) == 8.0
    # n nhỏ: k > n → lấy phần tử lớn nhất
    assert kh.q_hat([1.0, 2.0], 0.2) == 2.0


def test_diem_lech_va_cqr_phu_dung():
    y = np.array([0.0, 1.0, 2.0])
    lo, hi = np.array([0.5, 0.5, 0.5]), np.array([1.5, 1.5, 1.5])
    e = kh.diem_lech(y, lo, hi)
    assert list(e) == [0.5, -0.5, 0.5]
    q = e.max()
    assert kh.do_phu(y, lo - q, hi + q)["phu_pct"] == 100.0


def test_cqr_dat_do_phu_tren_du_lieu_gia():
    rng = np.random.default_rng(42)
    n = 4000
    y = rng.normal(0, 1, n)
    lo, hi = np.full(n, -0.5), np.full(n, 0.5)     # khoảng thô quá hẹp (~38%)
    hc, te = slice(0, 2000), slice(2000, n)
    q = kh.q_hat(kh.diem_lech(y[hc], lo[hc], hi[hc]))
    phu = kh.do_phu(y[te], lo[te] - q, hi[te] + q)["phu_pct"]
    assert 77 <= phu <= 83
