"""Test Bước 7: vòng trong không trộn nhóm, mã hóa chỉ học từ train, Moran hợp lý."""
import numpy as np
import pandas as pd

from team6 import leo_thang as lt


def test_chia_trong_loco_moi_tp_mot_nhom():
    may = pd.DataFrame({"city": list("AAABBCCCCDE"), "fold": 0})
    f = lt.chia_trong(may, "fold_loco")
    assert f.groupby(may.city).nunique().max() == 1      # 1 TP chỉ ở 1 fold trong
    assert set(f) <= {0, 1, 2, 3}


def test_chia_trong_spatial_giu_fold_goc():
    may = pd.DataFrame({"city": "X", "fold": [0, 1, 1, 3, 4]})
    assert lt.chia_trong(may, "fold").tolist() == [0, 1, 1, 3, 4]


def test_ma_hoa_chi_hoc_tu_train():
    tr = pd.DataFrame({"a": [1.0, np.nan, 3.0] * 5, "t": ["x"] * 12 + ["y"] * 3})
    va = pd.DataFrame({"a": [np.nan, 100.0], "t": ["z", "y"]})
    mh = lt.MaHoa(["a"], ["t"], mot_nong=True).fit(tr)
    X1 = mh.transform(va)
    va2 = va.copy(); va2.loc[0, "a"] = 1e9                  # đổi val không đổi tham số đã học
    assert mh.trung_vi["a"] == 2.0
    assert "t=z" not in X1.columns and "t=y" not in X1.columns   # 'y' < 10 máy train → khac
    assert X1["t=khac"].tolist() == [1.0, 1.0]
    assert mh.transform(va2).iloc[1].equals(X1.iloc[1])


def test_moran_ngau_nhien_gan_0_va_cum_duong():
    rng = np.random.default_rng(42)
    n = 2000
    x, y = rng.uniform(0, 20000, n), rng.uniform(0, 20000, n)
    d = pd.DataFrame({"city": "X", "x_m": x, "y_m": y, "pred": 0.0})
    d["y"] = rng.normal(size=n)
    assert abs(lt.moran_phan_du(d)) < 0.05
    d["y"] = np.sin(x / 3000) + np.cos(y / 3000)            # phần dư có cụm
    assert lt.moran_phan_du(d) > 0.5
