import numpy as np
import pandas as pd

from assets import bottleneck_m4 as m4


def _vc_frame():
    return pd.DataFrame({
        "city": "Paris", "year": 2023, "metric_type": "AADT",
        "location_id": ["1", "2", "3", "4"], "edge_id": ["a", "b", None, "d"],
        "vc_doan": [0.5, 0.2, np.nan, 0.9], "peak_vph": [500.0, 200.0, np.nan, 900.0],
        "k": 0.1, "capacity_vph": 1000.0, "lanes_used": 2.0,
        "co_den": [True, False, False, False], "data_version": "x",
    })


def test_precision_at_k_takes_top_round_fraction():
    score = np.arange(10, dtype=float)            # trạm 9 cao nhất
    label = np.array([0] * 8 + [1, 0], dtype=bool)
    tb = np.arange(10, dtype=float)
    assert m4.precision_at_k(score, label, tb, 0.10) == 0.0   # k = 1 -> trạm 9
    assert m4.precision_at_k(score, label, tb, 0.20) == 0.5   # k = 2 -> trạm 9, 8


def test_ties_broken_by_location_order():
    score = np.ones(4)
    label = np.array([1, 0, 0, 0], dtype=bool)
    assert m4.precision_at_k(score, label, np.array([0, 1, 2, 3.0]), 0.25) == 1.0
    assert m4.precision_at_k(score, label, np.array([3, 0, 1, 2.0]), 0.25) == 0.0


def test_vc_score_matches_m1_formula():
    df = _vc_frame().dropna(subset=["peak_vph"]).copy()
    df["aadt"] = df["peak_vph"] / df["k"]
    s = m4.vc_score(df)
    assert np.isclose(s.iloc[0], 0.5 / 0.45)       # có đèn: chia g
    assert np.isclose(s.iloc[1], 0.2)              # không đèn: vc_doan
    assert np.allclose(m4.vc_score(df, s_scale=1.15) * 1.15, s)


def test_build_sample_filters_f5_and_missing_edge():
    labels = pd.DataFrame({"city": "Paris", "year": 2023, "location_id": ["1", "2", "3", "4"],
                           "nhan_chinh": pd.array([True, False, True, pd.NA], dtype="boolean"),
                           "nhan_phu": pd.array([pd.NA] * 4, dtype="boolean")})
    review = pd.DataFrame({"city": "Paris", "year": 2023, "metric_type": "AADT",
                           "location_id": ["2"], "muc_tin_cay": ["khong_nen_dung"]})
    df, info = m4.build_sample(_vc_frame(), labels, review, "Paris", 2023)
    # 3: không có cạnh; 4: không có nhãn; 2: F5 khong_nen_dung
    assert df["location_id"].tolist() == ["1"]
    assert info["n_ghep_nhan"] == 3 and info["n_co_vc"] == 2 and info["n_mau"] == 1


def test_decide_requires_both_cities_both_k():
    rows = []
    for c in ("Paris", "Madrid"):
        for f in (0.1, 0.2):
            rows.append({"vai_tro": "chinh", "thuoc_do": "hieu_precision_at_k", "thanh_pho": c,
                         "k_frac": f, "gia_tri": 0.05, "ci95_thap": 0.01})
    df = pd.DataFrame(rows)
    assert m4.decide(df) == "co_ich"
    df.loc[3, "ci95_thap"] = -0.01
    assert m4.decide(df) == "khong_dat"
    assert m4.decide(df[df["thanh_pho"] == "Paris"]) == "khong_du_du_lieu"


def test_bootstrap_is_seeded():
    rng = np.random.default_rng(0)
    s1, s2 = rng.random(50), rng.random(50)
    lab = rng.random(50) < 0.2
    tb = np.arange(50, dtype=float)
    a = m4.bootstrap_diff(s1, s2, lab, tb, 0.1, n_boot=200)
    b = m4.bootstrap_diff(s1, s2, lab, tb, 0.1, n_boot=200)
    assert np.array_equal(a, b)
