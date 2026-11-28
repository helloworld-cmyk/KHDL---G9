import numpy as np
import pandas as pd
import pytest

from assets import f8_m3


def test_phase_groups_opposite_and_crossing():
    assert f8_m3.phase_groups([0, 180]) == [0, 0]
    assert f8_m3.phase_groups([0, 90]) == [0, 1]
    assert f8_m3.phase_groups([0, 90, 180, 270]) == [0, 1, 0, 1]
    assert f8_m3.angle_diff(350, 10) == pytest.approx(20)


def _flows(q_a, q_b, bearing_b, k_a=10.0, co_den=True):
    # Monday 2023-01-02, peak hours end at 8, 9, 18, 19; plus an off-peak hour that must be ignored
    hours = ["2023-01-02 08:00", "2023-01-02 09:00", "2023-01-02 18:00", "2023-01-02 19:00", "2023-01-02 12:00"]
    rows = []
    for h in hours:
        rows.append({"node_id": 1, "edge_id": "a", "bearing": 0.0, "co_den": co_den,
                     "gio": pd.Timestamp(h), "q": q_a, "k": k_a, "data_version": "v"})
        rows.append({"node_id": 1, "edge_id": "b", "bearing": bearing_b, "co_den": co_den,
                     "gio": pd.Timestamp(h), "q": q_b, "k": 5.0, "data_version": "v"})
    return pd.DataFrame(rows)


def _cap(value=1000.0):
    return pd.Series([value, value], index=pd.MultiIndex.from_tuples([(1, "a"), (1, "b")],
                                                                     names=["node_id", "edge_id"]), name="cap")


def test_one_phase_takes_max_and_two_phases_sum():
    one = f8_m3.node_table(_flows(500, 600, 180), _cap(), 0.45, "v").iloc[0]
    assert one["Y"] == pytest.approx(0.6) and one["n_pha"] == 1 and not one["qua_tai"]
    two = f8_m3.node_table(_flows(500, 600, 90), _cap(), 0.45, "v").iloc[0]
    assert two["Y"] == pytest.approx(1.1) and two["n_pha"] == 2 and two["qua_tai"]
    # overloaded while every approach has vc < 1: hidden bottleneck
    assert two["co_chai_an"] and two["vc_doan_max"] == pytest.approx(0.6)
    assert two["n_gio_y"] == 4


def test_congested_hour_when_any_approach_over_threshold():
    node = f8_m3.node_table(_flows(500, 600, 90, k_a=40.0), _cap(), 0.45, "v").iloc[0]
    assert node["ty_le_gio_tac"] == pytest.approx(1.0)


def test_weekend_hours_are_not_peak():
    f = _flows(500, 600, 90)
    f["gio"] = f["gio"] + pd.Timedelta(days=5)   # Saturday
    assert f8_m3.peak_rows(f).empty


def test_bootstrap_is_seeded_and_rule():
    a, b = np.array([0.5, 0.6, 0.7]), np.array([0.1, 0.2, 0.15, 0.1])
    assert f8_m3.bootstrap_diff(a, b, 500, 42) == f8_m3.bootstrap_diff(a, b, 500, 42)
    nodes = pd.DataFrame({
        "co_den": True, "Y": [1.0, 1.0, 1.0, 0.5, 0.5, 0.5, 0.5],
        "qua_tai": [True] * 3 + [False] * 4, "ty_le_gio_tac": list(a) + list(b),
        "co_chai_an": False, "data_version": "v",
    })
    assert f8_m3.evaluate(nodes, 0.45, "chinh", 500, 42)["ket_luan"] == "kiem_chung_duoc"
    nodes["qua_tai"] = False
    assert f8_m3.evaluate(nodes, 0.45, "chinh", 500, 42)["ket_luan"] == "chua_kiem_chung_duoc"
