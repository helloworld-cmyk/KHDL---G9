"""Stage 3 endpoints (plan 7.9) on FAKE artifacts (backend/tests/fake_extensions.py) in pytest tmp_path.

Each endpoint has a success test and error tests (400, 404, 503), as backend conventions ask.
"""
import json

import geopandas as gpd
import pandas as pd
import pytest
import shapely
from fastapi.testclient import TestClient

from backend.config import (ALL_OPTIONAL_ARTIFACTS, EXTENSION_CAPABILITIES, INTEGRATED_EXTENSIONS, MAX_LIMIT,
                            NETWORK_MAX_LIMIT, Settings)
from backend.loaders import file_fingerprint, load_store
from backend.main import create_app
from backend.schemas import BottleneckNodeProperties
from backend.services.placement import allocate
from backend.tests.fake_extensions import A, B, allocation, cuts, network_aadt, nodes_as_f8_m3, station_review, \
    vc_stations, write_extensions

API = "/api/v1"
ORIGINS = ("http://localhost:8501",)


def _version(root):
    return file_fingerprint(root / "harmonized_traffic_data" / "traffic_clean.parquet")


def _store(root):
    return load_store(Settings(root=root, optional=ALL_OPTIONAL_ARTIFACTS, cors_origins=ORIGINS))


@pytest.fixture
def ext_root(fake_root):
    write_extensions(fake_root, _version(fake_root))
    return fake_root


@pytest.fixture
def ext_client(ext_root):
    app = create_app(Settings(root=ext_root, optional=ALL_OPTIONAL_ARTIFACTS, cors_origins=ORIGINS), load_data=False)
    app.state.store = _store(ext_root)
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


def _error(response, status, code):
    assert response.status_code == status, response.text
    error = response.json()["error"]
    assert error["code"] == code
    return error


ENDPOINTS = [("/quality/stations", {"city": A}, "quality"), ("/quality/cities", {}, "quality"),
             ("/layers/network-aadt", {"city": A}, "network_aadt"), ("/context/cities", {"city": A}, "context"),
             ("/bottleneck/stations", {"city": A}, "bottleneck"), ("/bottleneck/cuts", {"city": A}, "bottleneck"),
             ("/bottleneck/nodes", {"city": A}, "bottleneck_nodes"),
             ("/placement/allocation", {"city": A}, "placement"),
             ("/placement/candidates", {"city": A}, "placement_candidates")]


# ---------------------------------------------------------------- integrated or not (config.INTEGRATED_EXTENSIONS)


def test_f5_f1_context_f8_and_f8_m3_are_integrated():
    assert INTEGRATED_EXTENSIONS == ("quality", "network_aadt", "context", "bottleneck", "bottleneck_nodes")


@pytest.mark.parametrize("path,params,capability", ENDPOINTS)
def test_extension_without_artifact_answers_503(client, path, params, capability):
    """Integrated: the absent artifacts are named (not_found) and listed in /health. Not integrated:
    503 not_integrated and nothing listed."""
    error = _error(client.get(f"{API}{path}", params=params), 503, "artifact_unavailable")
    health = client.get(f"{API}/health").json()
    assert health["capabilities"][capability] is False
    listed = {m["name"]: m["reason"] for m in health["missing_artifacts"] if m["capability"] == capability}
    if capability in INTEGRATED_EXTENSIONS:
        names = {a.name for a in ALL_OPTIONAL_ARTIFACTS if a.capability == capability}
        assert {a["name"]: a["reason"] for a in error["details"]["artifacts"]} == dict.fromkeys(names, "not_found")
        assert listed == dict.fromkeys(names, "not_found") and health["status"] == "degraded"
    else:
        assert error["details"] == {"capability": capability, "reason": "not_integrated", "artifacts": []}
        assert listed == {}


def test_all_stage3_artifacts_load_when_integrated(ext_root):
    store = _store(ext_root)
    assert all(store.capabilities[c] for c in EXTENSION_CAPABILITIES)
    assert not [m for m in store.missing_artifacts if m.capability in EXTENSION_CAPABILITIES]


# ---------------------------------------------------------------- readers: the HG-3.1 pattern


def _reason(root, name):
    store = _store(root)
    return next((m.reason, m.message) for m in store.missing_artifacts if m.name == name)


def test_other_data_version_switches_the_capability_off(fake_root):
    write_extensions(fake_root, "000000000000")
    reason, message = _reason(fake_root, "station_review")
    assert reason == "data_version_mismatch" and "000000000000" in message
    assert _reason(fake_root, "network_aadt")[0] == "data_version_mismatch"


def test_missing_artifact_is_not_found(fake_root):
    write_extensions(fake_root, _version(fake_root), only=("city_review",))
    assert _reason(fake_root, "station_review")[0] == "not_found"
    assert _reason(fake_root, "network_aadt")[0] == "not_found"  # folder without any <city>.parquet


@pytest.mark.parametrize("change,needle", [
    (lambda f: f.drop(columns=["muc_tin_cay"]), "missing columns"),
    (lambda f: f.assign(muc_tin_cay="tot"), "muc_tin_cay"),
    (lambda f: f.assign(can_kiem_tra=None), "can_kiem_tra"),
    (lambda f: f.assign(year=1999), "year"),
    (lambda f: f.assign(lon=200.0), "lon"),
    (lambda f: pd_concat_twice(f), "duplicated"),
])
def test_invalid_station_review_is_invalid_schema(fake_root, change, needle):
    version = _version(fake_root)
    write_extensions(fake_root, version)
    change(station_review(version)).to_parquet(fake_root / "outputs" / "quality" / "station_review.parquet")
    reason, message = _reason(fake_root, "station_review")
    assert reason == "invalid_schema" and needle in message


def pd_concat_twice(frame):
    import pandas as pd

    return pd.concat([frame, frame.iloc[:1]])


def test_signals_may_be_semicolon_text(ext_root):
    version = _version(ext_root)
    frame = station_review(version)
    frame["signals"] = ["thieu_do_phu", "lech_nam_truoc;doi_vi_tri", None, None, ""]
    frame["signals_checked"] = "thieu_do_phu;lech_nam_truoc"
    frame.to_parquet(ext_root / "outputs" / "quality" / "station_review.parquet")
    rows = _store(ext_root).artifacts["station_review"][A]
    assert rows.loc[rows["year"] == 2024, "signals"].iloc[0] == ["lech_nam_truoc", "doi_vi_tri"]


# ---------------------------------------------------------------- F5


def test_quality_stations_filters_and_keeps_null(ext_client):
    body = ext_client.get(f"{API}/quality/stations", params={"city": A, "year": 2024}).json()
    assert (body["total"], body["returned"], body["truncated"]) == (3, 3, False)
    props = [f["properties"] for f in body["data"]["features"]]
    assert [p["location_id"] for p in props] == ["L1", "L2", "L3"]
    l3 = body["data"]["features"][2]
    assert l3["geometry"] is None and l3["properties"]["muc_tin_cay"] == "chua_du_thong_tin"
    assert l3["properties"]["months_covered"] is None and l3["properties"]["yoy_robust_z"] is None
    assert body["data"]["features"][0]["geometry"] == {"type": "Point", "coordinates": [10.0, 50.0]}
    flagged = ext_client.get(f"{API}/quality/stations", params={"city": A, "can_kiem_tra": True}).json()
    assert [(f["properties"]["location_id"], f["properties"]["year"]) for f in flagged["data"]["features"]] == [
        ("L1", 2024)]
    assert flagged["data"]["features"][0]["properties"]["signals"] == ["lech_nam_truoc"]
    limited = ext_client.get(f"{API}/quality/stations", params={"city": A, "limit": 1}).json()
    assert (limited["total"], limited["returned"], limited["truncated"]) == (4, 1, True)


@pytest.mark.parametrize("params,status,code", [
    ({"city": A, "muc_tin_cay": "tot"}, 400, "invalid_filter"),
    ({"city": A, "year": 1999}, 400, "invalid_filter"),
    ({"city": A, "limit": 5001}, 413, "limit_too_large"),
    ({}, 400, "invalid_filter"),
    ({"city": "Atlantis"}, 404, "city_not_found"),
])
def test_quality_stations_errors(ext_client, params, status, code):
    _error(ext_client.get(f"{API}/quality/stations", params=params), status, code)


def test_quality_stations_city_without_review_is_404_with_available(ext_root):
    version = _version(ext_root)
    station_review(version).query("city == @A").to_parquet(ext_root / "outputs" / "quality" / "station_review.parquet")
    app = create_app(Settings(root=ext_root, cors_origins=ORIGINS), load_data=False)
    app.state.store = _store(ext_root)
    with TestClient(app) as client:
        error = _error(client.get(f"{API}/quality/stations", params={"city": B}), 404, "not_found")
    assert error["details"]["available"] == [A]


def test_quality_cities_serves_the_file_columns(ext_client):
    body = ext_client.get(f"{API}/quality/cities", params={"year": 2024}).json()
    assert [(r["city"], r["year"]) for r in body["data"]] == [(A, 2024), (B, 2024)]
    assert body["data"][0]["n_can_kiem_tra"] == 1 and body["data"][1]["dau_hieu_kiem_tra_duoc"] is None
    assert "data_version" not in body["data"][0]
    assert len(ext_client.get(f"{API}/quality/cities").json()["data"]) == 3
    _error(ext_client.get(f"{API}/quality/cities", params={"year": "x"}), 400, "invalid_filter")


# ---------------------------------------------------------------- F1


def test_network_aadt_serves_edges_with_geometry_and_scope(ext_client):
    body = ext_client.get(f"{API}/layers/network-aadt", params={"city": A}).json()
    assert body["layer_type"] == "network-aadt" and body["total"] == 3
    features = body["data"]["features"]
    assert [f["properties"]["edge_id"] for f in features] == ["1", "2", "3"]
    outside = features[2]["properties"]
    assert outside["trong_pham_vi"] is False and outside["predicted_aadt"] is None and outside["q10"] is None
    # primary_link: interval flagged as less reliable (PREREG_F1, 28/11); never outside the scope
    assert [f["properties"]["khoang_kem_tin_cay"] for f in features] == [False, True, False]
    # a file written before PREREG_F1 5/12 has no do_tin_cay_thap column: served as false
    assert [f["properties"]["do_tin_cay_thap"] for f in features] == [False, False, False]
    assert features[0]["geometry"] == {"type": "LineString", "coordinates": [[10.0, 50.0], [10.01, 50.01]]}
    boxed = ext_client.get(f"{API}/layers/network-aadt", params={"city": A, "bbox": "9.9,49.9,10.015,50.015"}).json()
    assert [f["properties"]["edge_id"] for f in boxed["data"]["features"]] == ["1"]


def test_network_aadt_limit_keeps_the_highest_predictions(ext_root):
    version = _version(ext_root)
    frame = pd.DataFrame({"edge_id": [1, 2, 3, 4], "osm_type": ["primary", "residential", "motorway", "service"],
                          "trong_pham_vi": [True, True, True, False],
                          "do_tin_cay_thap": [False, True, False, False],
                          "predicted_aadt": [9000.0, 800.0, 40000.0, float("nan")], "q10": 1.0, "q90": 2.0,
                          "model_version": "hgb-FAKE", "data_version": version})
    frame.to_parquet(ext_root / "outputs" / "network_aadt" / f"{A}.parquet", index=False)
    app = create_app(Settings(root=ext_root, cors_origins=ORIGINS), load_data=False)
    app.state.store = _store(ext_root)
    with TestClient(app) as client:
        body = client.get(f"{API}/layers/network-aadt", params={"city": A, "limit": 2}).json()
        assert [f["properties"]["edge_id"] for f in body["data"]["features"]] == ["3", "1"]
        assert body["total"] == 4 and body["truncated"] is True
        every = client.get(f"{API}/layers/network-aadt", params={"city": A, "limit": NETWORK_MAX_LIMIT}).json()
        assert [f["properties"]["edge_id"] for f in every["data"]["features"]] == ["3", "1", "2", "4"]
        assert [f["properties"]["do_tin_cay_thap"] for f in every["data"]["features"]] == [False, False, True, False]
        _error(client.get(f"{API}/layers/network-aadt", params={"city": A, "limit": NETWORK_MAX_LIMIT + 1}),
               413, "limit_too_large")
        # the cap of the other endpoints is unchanged
        _error(client.get(f"{API}/traffic", params={"city": A, "limit": MAX_LIMIT + 1}), 413, "limit_too_large")


def test_network_aadt_file_name_is_matched_without_case(ext_root):
    folder = ext_root / "outputs" / "network_aadt"
    (folder / f"{A}.parquet").rename(folder / f"{A.lower()}.parquet")
    app = create_app(Settings(root=ext_root, cors_origins=ORIGINS), load_data=False)
    app.state.store = _store(ext_root)
    with TestClient(app) as client:
        assert client.get(f"{API}/layers/network-aadt", params={"city": A}).json()["total"] == 3
        error = _error(client.get(f"{API}/layers/network-aadt", params={"city": B}), 404, "not_found")
    assert error["details"]["available"] == [A]


def test_weak_interval_flag_follows_the_road_type(ext_root):
    version = _version(ext_root)
    frame = network_aadt(version).iloc[:0]
    rows = [(10, "service", True), (11, "trunk_link", True), (12, "primary_link", True), (13, "service", False),
            (14, "trunk", True), (15, None, False)]
    frame = pd.DataFrame({"edge_id": [r[0] for r in rows], "osm_type": [r[1] for r in rows],
                          "trong_pham_vi": [r[2] for r in rows], "predicted_aadt": 1000.0, "q10": 500.0, "q90": 2000.0,
                          "model_version": "hgb-FAKE", "data_version": version})
    frame.to_parquet(ext_root / "outputs" / "network_aadt" / f"{A}.parquet", index=False)
    edges = _store(ext_root).artifacts["network_aadt"][A.casefold()]
    assert dict(zip(edges["edge_id"], edges["khoang_kem_tin_cay"])) == {
        "10": True, "11": True, "12": True, "13": False, "14": False, "15": False}


def test_network_aadt_skips_parquet_not_named_after_a_city(ext_root):
    """assets.f1_cqr writes cqr_fixed_test_predictions.parquet (other columns) next to <city>.parquet."""
    folder = ext_root / "outputs" / "network_aadt"
    pd.DataFrame({"city": [A], "location_id": ["L1"], "actual_aadt": [1.0],
                  "data_version": [_version(ext_root)]}).to_parquet(folder / "cqr_fixed_test_predictions.parquet")
    store = _store(ext_root)
    assert store.capabilities["network_aadt"] and set(store.artifacts["network_aadt"]) == {A.casefold()}
    (folder / f"{A}.parquet").unlink()
    reason, message = _reason(ext_root, "network_aadt")
    assert reason == "not_found" and "cqr_fixed_test_predictions.parquet" in message


@pytest.mark.parametrize("params,status,code", [
    ({"city": A, "bbox": "1,2,3"}, 400, "invalid_filter"),
    ({"city": A, "limit": 0}, 400, "invalid_filter"),
    ({"city": "Atlantis"}, 404, "city_not_found"),
])
def test_network_aadt_errors(ext_client, params, status, code):
    _error(ext_client.get(f"{API}/layers/network-aadt", params=params), status, code)


# ---------------------------------------------------------------- city context


def test_city_context_keeps_empty_cells_null(ext_client):
    body = ext_client.get(f"{API}/context/cities", params={"city": A}).json()
    (context,) = body["data"]
    assert (context["city"], context["country"], context["nuts2"], context["nuts3"], context["uk_lad"]) == (
        A, "Fakeland", "FK01", "FK011", None)
    assert [y["year"] for y in context["years"]] == [2023, 2024]
    first = context["years"][0]
    assert first["gdp_meur"] is None and first["gdp_scope"] is None and first["fuel_petrol_eur_l"] == 1.6
    assert first["temp_mean_c"] == -0.5 and first["stringency_mean"] is None  # backup column absent
    assert context["traffic_index"] is None  # the fake release has no temporal artifacts
    every = ext_client.get(f"{API}/context/cities").json()["data"]
    assert [c["city"] for c in every] == [A, B] and every[1]["years"][0]["no2_mean_ugm3"] is None


def test_city_context_traffic_index_comes_from_temporal(ext_client):
    store = ext_client.app.state.store
    store.capabilities["temporal"] = True
    store.artifacts["temporal_summary"] = {"base_year": 2019, "tests": {}, "by_city": {A: [
        {"city": A, "metric_type": "AADT", "flow_scope": "whole_road", "year": 2024, "n_locations": 3,
         "median": 900.0, "base_year_index": 95.0},
        {"city": A, "metric_type": "AADT", "flow_scope": "whole_road", "year": 2019, "n_locations": 3,
         "median": 950.0, "base_year_index": 100.0}]}}
    body = ext_client.get(f"{API}/context/cities", params={"city": A}).json()
    (series,) = body["data"][0]["traffic_index"]
    assert [p["year"] for p in series["points"]] == [2019, 2024] and series["points"][1]["base_year_index"] == 95.0
    other = ext_client.get(f"{API}/context/cities", params={"city": B}).json()
    assert other["data"][0]["traffic_index"] == []


def test_city_context_errors(ext_client):
    _error(ext_client.get(f"{API}/context/cities", params={"city": "Atlantis"}), 404, "city_not_found")


def test_city_context_bad_scope_is_invalid_schema(fake_root):
    from backend.tests.fake_extensions import city_year_context

    version = _version(fake_root)
    write_extensions(fake_root, version)
    city_year_context(version).assign(pop_scope="planet").to_csv(
        fake_root / "outputs" / "context" / "city_year_context.csv", index=False)
    reason, message = _reason(fake_root, "city_year_context")
    assert reason == "invalid_schema" and "pop_scope" in message


def test_contract_sample_of_city_year_context_is_readable():
    """contracts/city_year_context.csv (Long's sample of 3B.9) passes the reader; skipped until it exists."""
    import pandas as pd

    from backend.config import REPO_ROOT
    from backend.extension_readers import read_city_year_context
    from backend.loaders import ReaderContext

    path = REPO_ROOT / "contracts" / "city_year_context.csv"
    if not path.is_file():
        pytest.skip("contracts/city_year_context.csv not delivered yet")
    sample = pd.read_csv(path, dtype=str)
    cities = read_city_year_context(path, ReaderContext(sample["data_version"].iloc[0]))
    assert set(cities) == set(sample["city"])
    for city, rows in sample.groupby("city"):
        years = cities[city]["years"]
        assert list(years["year"]) == sorted(int(y) for y in rows["year"])
        # an empty cell stays empty, never 0
        assert years["cars_stock"].isna().sum() == rows["cars_stock"].isna().sum()


# ---------------------------------------------------------------- F8


def _stations(client, **params):
    body = client.get(f"{API}/bottleneck/stations", params={"city": A, "year": 2024, **params}).json()
    return body, {f["properties"]["location_id"]: f["properties"] for f in body["data"]["features"]}


def test_bottleneck_stations_as_delivered(ext_client):
    body, rows = _stations(ext_client)
    assert body["k"] is None and [f["properties"]["location_id"] for f in body["data"]["features"]] == ["L2", "L1", "L3"]
    assert rows["L3"]["vc_doan"] is None and rows["L3"]["vc_rank_city"] is None


def test_bottleneck_stations_recomputed_for_one_k(ext_client):
    body, rows = _stations(ext_client, k=0.12)
    assert body["k"] == 0.12
    assert rows["L1"]["k"] == 0.12 and rows["L1"]["vc_doan"] == pytest.approx(0.12)
    assert rows["L1"]["peak_vph"] == pytest.approx(120.0)
    assert rows["L2"]["vc_doan"] == pytest.approx(0.3) and rows["L2"]["vc_co_den"] == pytest.approx(0.6666)
    assert (rows["L2"]["vc_rank_city"], rows["L1"]["vc_rank_city"]) == (1, 2)
    assert rows["L3"]["vc_doan"] is None and rows["L3"]["k"] is None  # no K in the artifact: cannot rescale


@pytest.mark.parametrize("params,status,code", [
    ({"city": A, "k": 0}, 400, "invalid_filter"),
    ({"city": A, "k": 1.5}, 400, "invalid_filter"),
    ({"city": "Atlantis"}, 404, "city_not_found"),
])
def test_bottleneck_stations_errors(ext_client, params, status, code):
    _error(ext_client.get(f"{API}/bottleneck/stations", params=params), status, code)


def test_bottleneck_cuts_and_variant_filter(ext_client):
    body = ext_client.get(f"{API}/bottleneck/cuts", params={"city": A}).json()
    features = body["data"]["features"]
    assert [f["properties"]["bien_the"] for f in features] == ["chi_doan", "co_nut"]
    assert features[0]["properties"]["bridge"] is True and features[0]["properties"]["tunnel"] is None
    assert features[1]["geometry"]["type"] == "Point" and features[1]["properties"]["observed_peak_vph"] is None
    only = ext_client.get(f"{API}/bottleneck/cuts", params={"city": A, "bien_the": "co_nut"}).json()
    assert only["total"] == 1
    viaduct = ext_client.get(f"{API}/bottleneck/cuts", params={"city": B}).json()["data"]["features"][0]
    assert viaduct["properties"]["bridge"] is True  # OSM bridge=viaduct is a bridge
    _error(ext_client.get(f"{API}/bottleneck/cuts", params={"city": A, "bien_the": "x"}), 400, "invalid_filter")


def test_vc_stations_rows_may_share_a_key(ext_root):
    """Layer 2 keeps duplicate_key rows (Madrid) and assets.bottleneck writes one row per traffic row."""
    frame = vc_stations(_version(ext_root))
    pd.concat([frame, frame.iloc[:1]]).to_parquet(ext_root / "outputs" / "bottleneck" / "vc_stations.parquet")
    store = _store(ext_root)
    assert store.capabilities["bottleneck"]
    rows = store.artifacts["bottleneck_stations"][A]
    assert ((rows["location_id"] == "L1") & (rows["year"] == 2024)).sum() == 2


def test_cut_node_ids_written_as_float_are_served_as_integers(ext_root):
    """As assets.bottleneck writes cuts.parquet: rows built from dicts, an int node_id next to None
    becomes float64, and the geometry is GeoParquet."""
    frame = cuts(_version(ext_root))
    frame["node_id"] = [None, 1234567890123, None]
    frame["geometry"] = shapely.from_wkb(frame["geometry"])
    written = gpd.GeoDataFrame(frame.to_dict("records"), geometry="geometry", crs=4326)
    assert written["node_id"].dtype == "float64"
    written.to_parquet(ext_root / "outputs" / "bottleneck" / "cuts.parquet", index=False)
    store = _store(ext_root)
    assert store.capabilities["bottleneck"]
    assert list(store.artifacts["bottleneck_cuts"][A]["node_id"]) == [None, "1234567890123"]
    frame = cuts(_version(ext_root)).assign(node_id=[None, 12.5, None])
    frame.to_parquet(ext_root / "outputs" / "bottleneck" / "cuts.parquet", index=False)
    reason, message = _reason(ext_root, "bottleneck_cuts")
    assert reason == "invalid_schema" and "node_id" in message


def test_bottleneck_nodes_highest_y_first(ext_client):
    body = ext_client.get(f"{API}/bottleneck/nodes", params={"city": A}).json()
    props = [f["properties"] for f in body["data"]["features"]]
    assert [p["node_id"] for p in props] == ["n1", "n2", "n3"]
    assert props[0]["nut_co_chai_an"] == "chac" and props[2]["y_critical"] is None and props[2]["n_pha"] is None
    error = _error(ext_client.get(f"{API}/bottleneck/nodes", params={"city": B}), 404, "not_found")
    assert error["details"]["available"] == [A]


def test_bottleneck_nodes_as_f8_m3_writes_them_are_served(ext_root):
    """HG-4.1: with the integrated artifacts only, the file of assets/f8_m3.py loads and is served."""
    nodes_as_f8_m3(_version(ext_root)).to_parquet(ext_root / "outputs" / "bottleneck" / "nodes.parquet",
                                                  index=False)
    settings = Settings(root=ext_root, cors_origins=ORIGINS)
    app = create_app(settings, load_data=False)
    app.state.store = load_store(settings)
    with TestClient(app, raise_server_exceptions=False) as client:
        health = client.get(f"{API}/health").json()
        measured = client.get(f"{API}/bottleneck/nodes", params={"city": A}).json()["data"]["features"]
        from_f1 = client.get(f"{API}/bottleneck/nodes", params={"city": B}).json()["data"]["features"]
    assert health["capabilities"]["bottleneck_nodes"] is True
    assert "bottleneck_nodes" not in {m["name"] for m in health["missing_artifacts"]}
    props = measured[0]["properties"]
    assert set(props) == set(BottleneckNodeProperties.model_fields)  # Paris detail columns are not served
    assert (props["node_id"], props["nguon_luu_luong"], props["nut_co_chai_an"]) == ("48", "do_that", "chac")
    assert props["y_critical_q10"] is None and measured[0]["geometry"]["coordinates"] == [10.0, 50.0]
    assert [f["properties"]["node_id"] for f in from_f1] == ["7", "8"]
    assert from_f1[0]["properties"]["nut_co_chai_an"] == "co_the" and from_f1[1]["properties"]["y_critical"] is None


# ---------------------------------------------------------------- F2


def test_allocation_as_delivered_and_for_a_budget(ext_client):
    stored = ext_client.get(f"{API}/placement/allocation", params={"city": A}).json()["data"]
    assert stored["n"] == 4 and [r["tang"] for r in stored["rows"]][:2] == ["primary", "residential"]
    budget = ext_client.get(f"{API}/placement/allocation", params={"city": A, "n": 3}).json()["data"]
    added = {r["tang"]: r["n_nen_them"] for r in budget["rows"]}
    # tiers under 2 counters first (secondary has 0, residential 1); zero-length motorway gets none
    assert budget["n"] == 3 and added == {"primary": 0, "residential": 1, "secondary": 2, "motorway": 0}
    drop = {r["tang"]: r["phuong_sai_giam"] for r in budget["rows"]}
    assert drop["secondary"] is None and drop["primary"] == 0.0 and drop["residential"] > 0


@pytest.mark.parametrize("n", [0, 1, 7, 50, 1000])
def test_allocation_always_sums_to_the_budget(n):
    assert allocate(allocation("x"), n).sum() == n


def test_allocation_errors(ext_client):
    _error(ext_client.get(f"{API}/placement/allocation", params={"city": A, "n": -1}), 400, "invalid_filter")
    _error(ext_client.get(f"{API}/placement/allocation", params={"city": A, "n": 1001}), 400, "invalid_filter")
    _error(ext_client.get(f"{API}/placement/allocation", params={"city": B}), 404, "not_found")


def _picked(client, **params):
    body = client.get(f"{API}/placement/candidates", params={"city": A, **params}).json()
    return body, [f["properties"]["edge_id"] for f in body["data"]["features"]]


def test_candidates_keep_two_km_and_follow_weights(ext_client):
    body, picked = _picked(ext_client, k=3)
    assert picked == ["e1", "e4", "e3"]  # e2 is 0.13 km from e1
    assert [f["properties"]["hang"] for f in body["data"]["features"]] == [1, 2, 3]
    assert body["min_distance_km"] == 2.0 and (body["total"], body["returned"]) == (4, 3)
    assert body["data"]["features"][0]["geometry"] == {"type": "Point", "coordinates": [10.0, 50.0]}
    _, reweighted = _picked(ext_client, k=3, w_dia_ly=0)
    assert reweighted == ["e1", "e3", "e4"]
    body, one = _picked(ext_client, k=1)
    assert one == ["e1"] and body["truncated"] is True


def test_candidate_score_uses_the_components_it_has(ext_client):
    body, _ = _picked(ext_client, k=4, w_dac_trung=0, w_dia_ly=0)
    scores = {f["properties"]["edge_id"]: f["properties"]["diem"] for f in body["data"]["features"]}
    assert scores["e1"] == pytest.approx(0.9) and scores["e3"] == pytest.approx(0.2)


@pytest.mark.parametrize("params", [{"k": 0}, {"k": 501}, {"w_dia_ly": -1},
                                    {"w_dac_trung": 0, "w_dia_ly": 0, "w_bat_dinh": 0}])
def test_candidates_errors(ext_client, params):
    _error(ext_client.get(f"{API}/placement/candidates", params={"city": A, **params}), 400, "invalid_filter")


# ---------------------------------------------------------------- MinIO: per-city folder


def test_per_city_folder_is_downloaded_from_the_bucket(ext_root, tmp_path, monkeypatch):
    boto3 = pytest.importorskip("boto3")
    moto = pytest.importorskip("moto")
    from backend import storage
    from backend.config import S3Settings
    from backend.loaders import file_sha256

    with moto.mock_aws():
        client = boto3.client("s3", region_name="us-east-1", aws_access_key_id="t", aws_secret_access_key="t")
        client.create_bucket(Bucket="serve")
        monkeypatch.setattr(storage, "make_client", lambda s3: client)
        for path in (p for p in ext_root.rglob("*") if p.is_file()):
            client.put_object(Bucket="serve", Key=f"releases/R1/{path.relative_to(ext_root).as_posix()}",
                              Body=path.read_bytes())
        sha = file_sha256(ext_root / "harmonized_traffic_data" / "traffic_clean.parquet")
        client.put_object(Bucket="serve", Key="current.json", Body=json.dumps({
            "release_id": "R1", "release_path": "releases/R1", "run_id": "R1", "data_version": sha[:12],
            "dataset_version": sha}).encode())
        store = load_store(Settings(optional=ALL_OPTIONAL_ARTIFACTS, s3=S3Settings(
            endpoint="http://minio.test:9000", access_key="t", secret_key="t", cache_dir=tmp_path / "cache")))
    assert store.capabilities["network_aadt"] and set(store.artifacts["network_aadt"]) == {A.casefold()}
    cached = tmp_path / "cache" / "R1" / "outputs" / "network_aadt"
    assert sorted(p.name for p in cached.iterdir()) == [f"{A}.parquet"]  # README.md is not downloaded
