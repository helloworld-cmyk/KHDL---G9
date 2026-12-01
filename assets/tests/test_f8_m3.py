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
    # same flows at a node without signals: overloaded Y but not a hidden bottleneck
    plain = f8_m3.node_table(_flows(500, 600, 90, co_den=False), _cap(), 0.45, "v").iloc[0]
    assert plain["qua_tai"] and not plain["co_chai_an"]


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


def _run_with(tmp_path, monkeypatch, extra):
    flows = tmp_path / "flows.parquet"
    _flows(500, 600, 90).to_parquet(flows, index=False)
    monkeypatch.setattr(f8_m3, "approach_capacity", lambda *a: _cap())
    monkeypatch.setattr(f8_m3, "node_points", lambda *a: pd.DataFrame(
        {"node_id": [1], "lon": [2.35], "lat": [48.85], "highway": ["traffic_signals"]}))
    out = tmp_path / "out"
    args = f8_m3.build_parser().parse_args(
        ["--flows", str(flows), "--network", str(tmp_path), "--capacity", str(tmp_path / "c.csv"),
         "--output", str(out), "--n-boot", "50", *extra])
    return f8_m3.run(args), out


def test_data_version_from_input_fingerprint(tmp_path, monkeypatch):
    clean = tmp_path / "traffic_clean.parquet"
    clean.write_bytes(b"release traffic_clean")
    (code, _), out = _run_with(tmp_path, monkeypatch, ["--input", str(clean)])
    assert code == 0
    expected = f8_m3.file_fingerprint(clean)
    assert set(pd.read_parquet(out / "nodes.parquet")["data_version"]) == {expected}
    assert set(pd.read_csv(out / "danh_gia_m3.csv")["data_version"]) == {expected}


def test_data_version_from_flows_without_input(tmp_path, monkeypatch):
    (code, _), out = _run_with(tmp_path, monkeypatch, [])
    assert code == 0
    assert set(pd.read_parquet(out / "nodes.parquet")["data_version"]) == {"v"}


def test_missing_input_is_skipped(tmp_path, monkeypatch):
    (code, message), _ = _run_with(tmp_path, monkeypatch, ["--input", str(tmp_path / "none.parquet")])
    assert code == f8_m3.EXIT_SKIPPED and "skipped" in message


def _app(aadt_a, aadt_b, bearing_b, q10_ratio=0.8, oneway=False, cap=1000.0, k=0.1):
    # node 1 with two approaches a, b; y = aadt * k * d / cap
    return pd.DataFrame({
        "node_id": [1, 1], "edge_id": ["a", "b"], "bearing": [0.0, bearing_b],
        "oneway": [oneway, oneway], "osm_type": ["primary", "primary"], "cap": [cap, cap],
        "predicted_aadt": [aadt_a, aadt_b], "q10": [aadt_a * q10_ratio, aadt_b * q10_ratio],
        "data_version": ["v", "v"], "k": [k, k], "d": [1.0 if oneway else 0.5] * 2,
        "city": ["Vienna", "Vienna"], "lon": [16.37, 16.37], "lat": [48.2, 48.2],
    })


def test_f1_two_way_split_halves_the_flow():
    # 12000 * 0.1 * 0.5 / 1000 = 0.6 per approach; two conflicting phases -> Y = 1.2
    row = f8_m3.f1_node_table(_app(12000, 12000, 90), 0.45).iloc[0]
    assert row["y_critical"] == pytest.approx(1.2) and row["n_pha"] == 2
    assert row["max_vc_doan_vao"] == pytest.approx(0.6)
    one = f8_m3.f1_node_table(_app(6000, 6000, 90, oneway=True), 0.45).iloc[0]
    assert one["y_critical"] == pytest.approx(1.2)


def test_f1_hidden_bottleneck_sure_and_maybe():
    # q10 Y = 0.96 > 0.9 -> chac; links 0.6 < 1
    sure = f8_m3.f1_node_table(_app(12000, 12000, 90, q10_ratio=0.8), 0.45).iloc[0]
    assert sure["nut_co_chai_an"] == "chac" and sure["y_critical_q10"] == pytest.approx(0.96)
    # q10 Y = 0.6 <= 0.9 but central Y = 1.2 -> co_the
    maybe = f8_m3.f1_node_table(_app(12000, 12000, 90, q10_ratio=0.5), 0.45).iloc[0]
    assert maybe["nut_co_chai_an"] == "co_the"
    # opposite approaches share one phase: Y = 0.6 -> not overloaded
    calm = f8_m3.f1_node_table(_app(12000, 12000, 180), 0.45).iloc[0]
    assert calm["nut_co_chai_an"] is None and calm["n_pha"] == 1
    # an overloaded link (vc >= 1) is not a hidden bottleneck
    link = f8_m3.f1_node_table(_app(24000, 2000, 90), 0.45).iloc[0]
    assert link["max_vc_doan_vao"] == pytest.approx(1.2) and link["nut_co_chai_an"] is None


def test_f1_missing_forecast_leaves_y_empty():
    app = _app(12000, 12000, 90)
    app.loc[1, ["predicted_aadt", "q10"]] = np.nan
    row = f8_m3.f1_node_table(app, 0.45).iloc[0]
    assert np.isnan(row["y_critical"]) and row["nut_co_chai_an"] is None


def test_f1_rows_cover_g_and_k_sensitivity():
    rows = f8_m3.f1_rows(_app(12000, 12000, 90), "Vienna", "v")
    methods = [r["phuong_phap"] for r in rows]
    assert methods.count("f1_chinh") == 1 and methods.count("do_nhay_g") == len(f8_m3.G_GRID)
    assert methods.count("do_nhay_k") == 2
    assert {r["ket_luan"] for r in rows} == {"chi_bao_danh_sach"}
    main = rows[0]
    assert main["n_co_chai_an"] == 1 and main["n_nut_qua_tai"] == 1


def test_release_columns_match_backend_reader():
    from backend.extension_readers import NODE_COLUMNS
    assert tuple(f8_m3.RELEASE_COLUMNS) + ("data_version",) == NODE_COLUMNS
