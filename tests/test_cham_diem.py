"""Test hàm chấm điểm + baseline (dữ liệu giả)."""
import numpy as np
import pandas as pd
import pytest

from team6 import cham_diem as cd


def test_mae_vi_du_ke_hoach():
    # residential 800, 1000, 1200 → đoán 1000; đường thật 1500 → |log10 1500 − 3| = 0,176
    r = cd.thuoc_do([np.log10(1500)], [3.0])
    assert r["MAE_log10"] == pytest.approx(0.1761, abs=1e-4)
    assert r["MAPE_pct"] == pytest.approx(100 * 500 / 1500)


def test_do_phu():
    r = cd.thuoc_do([1, 2, 3, 4], [2, 2, 2, 2], lo=[1.5] * 4, hi=[3.5] * 4)
    assert r["phu_80_pct"] == 50 and r["rong_80_log10"] == 2


def _du_lieu(n_moi=12):
    rows = []
    for tp in ["X", "Y"]:
        for t, base in [("primary", 4.0), ("residential", 3.0)]:
            for i in range(n_moi):
                rows.append({"city": tp, "osm_type": t, "y": base + (0.3 if tp == "Y" else 0) + 0.01 * i})
    rows.append({"city": "X", "osm_type": "hiem", "y": 9.0})  # loại < 10 máy → fallback
    return pd.DataFrame(rows)


def test_baseline_a_b_va_fallback():
    d = _du_lieu()
    a = cd.BaselineMedian(False).fit(d, d.y).predict(d)
    b = cd.BaselineMedian(True).fit(d, d.y).predict(d)
    hiem = d.osm_type == "hiem"
    assert (a.nguon[hiem] == "chung").all() and (a.pred[hiem] == d.y.median()).all()
    assert (b.nguon[~hiem] == "B_osm_type_x_tp").all()
    assert b.pred[(d.city == "Y") & (d.osm_type == "primary")].iloc[0] == pytest.approx(4.3 + 0.055)
    # thành phố lạ (như LOCO) → B lùi về A
    moi = pd.DataFrame({"city": ["Z"], "osm_type": ["primary"]})
    m_b = cd.BaselineMedian(True).fit(d, d.y).predict(moi)
    m_a = cd.BaselineMedian(False).fit(d, d.y).predict(moi)
    assert m_b.pred.iloc[0] == m_a.pred.iloc[0] and m_b.nguon.iloc[0] == "A_osm_type"


def test_chay_cv_chi_hoc_tu_train():
    """Đổi giá trị máy TEST → dự đoán cho máy test không đổi (median + chỉ số năm chỉ từ train)."""
    rng = np.random.default_rng(42)
    rows = []
    for i in range(60):
        for yv in (2022, 2023):
            rows.append({"city": "X", "location_id": str(i), "year": yv, "value": float(rng.integers(100, 5000)),
                         "direction": "both", "cong_hai_chieu": False, "osm_type": "primary" if i % 2 else "residential",
                         **{c: None for c in cd.nhan.COT_THUOC_TINH if c != "osm_type"}})
    bn = pd.DataFrame(rows)
    folds = pd.DataFrame({"city": "X", "location_id": [str(i) for i in range(60)], "fold": [i % 3 for i in range(60)]})
    o1 = cd.chay_cv(bn, folds, "fold", lambda: cd.BaselineMedian(False))
    bn2 = bn.copy()
    bn2.loc[bn2.location_id.astype(int) % 3 == 0, "value"] *= 100  # chỉ đổi máy fold 0
    o2 = cd.chay_cv(bn2, folds, "fold", lambda: cd.BaselineMedian(False))
    k = o1.fold == 0
    np.testing.assert_allclose(o1.pred[k].to_numpy(), o2.pred[k].to_numpy())
    assert not np.allclose(o1.y[k].to_numpy(), o2.y[k].to_numpy())


def test_giu_nac_theo_cap():
    cu = {0: 0.30, 1: 0.26, 2: 0.33, 3: 0.27, 4: 0.29}
    # giảm đều 0,01 mỗi fold → sd hiệu = 0 → giữ, dù sd MAE fold lớn
    r = cd.giu_nac({k: v - 0.01 for k, v in cu.items()}, cu)
    assert r["giu"] and r["sd_hieu"] == pytest.approx(0)
    # giảm trung bình 0,002 nhưng dao động mạnh → không giữ
    lech = {0: -0.03, 1: 0.02, 2: -0.02, 3: 0.03, 4: -0.01}
    r2 = cd.giu_nac({k: cu[k] + lech[k] for k in cu}, cu)
    assert not r2["giu"]
    # không giảm → không giữ
    assert not cd.giu_nac(cu, cu)["giu"]
