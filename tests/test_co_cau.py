import numpy as np
import pandas as pd
import pytest

from team6 import co_cau as cc


def test_vi_du_50_50_sang_10_90():
    loai = pd.Series(["lon"] * 50 + ["nho"] * 50)
    w = cc.trong_so_theo_loai(loai, pd.Series({"lon": 0.1, "nho": 0.9}))
    assert w["nho"] == pytest.approx(1.8) and w["lon"] == pytest.approx(0.2)
    # sai 10% ở đường lớn, 30% ở đường nhỏ → thường 20%, có trọng số 28%
    y = np.zeros(100)
    pred = np.r_[np.full(50, 0.10), np.full(50, 0.30)]
    assert np.mean(np.abs(y - pred)) == pytest.approx(0.20)
    assert cc.mae_co_trong_so(y, pred, cc.gan_trong_so(loai, w)) == pytest.approx(0.28)


def test_loai_khong_co_trong_mang_va_thieu_bi_0():
    loai = pd.Series(["a", "a", "pedestrian", None])
    w = cc.trong_so_theo_loai(loai, pd.Series({"a": 1.0}))
    assert list(cc.gan_trong_so(loai, w)) == [1.0, 1.0, 0.0, 0.0]


def test_chan_o_10_va_mang_chua_co_may_bi_bo():
    loai = pd.Series(["lon"] * 99 + ["nho"])
    # "khong_may" có km nhưng 0 máy → bỏ, chuẩn hóa lại trên lon/nho (50/50)
    w = cc.trong_so_theo_loai(loai, pd.Series({"lon": 0.25, "nho": 0.25, "khong_may": 0.5}))
    assert w["nho"] == cc.TRAN                      # 0,5/0,01 = 50 → chặn 10
    assert w["lon"] == pytest.approx(0.5 / 0.99)
    assert "khong_may" not in w.index


def test_loai_dau_va_doc_graphml(tmp_path):
    assert cc.loai_dau("['residential', 'unclassified']") == "residential"
    assert cc.loai_dau("primary") == "primary" and cc.loai_dau(None) is None
    g = tmp_path / "g.graphml"
    g.write_text(
        '<?xml version="1.0"?><graphml xmlns="http://graphml.graphdrawing.org/xmlns">'
        '<key id="d1" for="edge" attr.name="highway" attr.type="string"/>'
        '<key id="d2" for="edge" attr.name="length" attr.type="string"/>'
        '<key id="d3" for="edge" attr.name="oneway" attr.type="string"/>'
        '<graph edgedefault="directed"><node id="1"/><node id="2"/>'
        '<edge source="1" target="2"><data key="d1">residential</data><data key="d2">1000</data><data key="d3">False</data></edge>'
        '<edge source="2" target="1"><data key="d1">residential</data><data key="d2">1000</data><data key="d3">False</data></edge>'
        '<edge source="1" target="2"><data key="d1">primary</data><data key="d2">500</data><data key="d3">True</data></edge>'
        '</graph></graphml>', encoding="utf-8")
    e = cc.doc_canh_graphml(g)
    km = e.groupby("loai").km.sum()
    assert km["residential"] == pytest.approx(1.0)   # hai chiều: 2 cạnh × 0,5 km
    assert km["primary"] == pytest.approx(0.5)


def test_trong_so_khong_dung_nhan():
    loai = pd.Series(["a", "b", "b"])
    w1 = cc.gan_trong_so(loai, cc.trong_so_theo_loai(loai, pd.Series({"a": 0.5, "b": 0.5})))
    # đổi "nhãn" không liên quan: hàm chỉ nhận loại đường → kết quả không đổi
    w2 = cc.gan_trong_so(loai.copy(), cc.trong_so_theo_loai(loai.copy(), pd.Series({"a": 0.5, "b": 0.5})))
    assert np.allclose(w1, w2)
