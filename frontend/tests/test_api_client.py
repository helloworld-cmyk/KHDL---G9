import os, sys
os.environ["USE_MOCK"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import pytest
import api_client
from api_client import ApiError
from formatters import fmt
from components.prediction import _validate

F = dict(city="London", year=2025, metric_type="AADT", flow_scope=None, ml_only=False)


def test_envelope_and_filter_consistency():
    rows, meta = api_client.traffic(F)
    assert meta["unit"] == "vehicles_per_day" and meta["api_version"] == "v1"
    assert rows and all(r["year"] == 2025 and r["city"] == "London" and r["metric_type"] == "AADT" for r in rows)


def test_flow_filter_applied():
    rows, _ = api_client.traffic({**F, "flow_scope": "whole_road"})
    assert {r["flow_scope"] for r in rows} == {"whole_road"}


def test_quality_flags_normalized_to_list():
    rows, _ = api_client.traffic({**F, "city": "Madrid"})
    assert all(isinstance(r["quality_flags"], list) for r in rows)


def test_missing_not_zero():
    rows, _ = api_client.traffic(F)
    assert any(r["osm_lanes"] is None for r in rows)
    assert fmt(None) == "Chưa rõ (Missing)" and fmt(float("nan")) == "Chưa rõ (Missing)"


@pytest.mark.parametrize("params,code", [({**F, "city": "Atlantis"}, "city_not_found"), ({**F, "year": 1999}, "invalid_filter")])
def test_structured_errors(params, code):
    with pytest.raises(ApiError) as e:
        api_client.traffic(params)
    assert e.value.code == code


def test_limit_cap_never_exceeds_hard_limit():
    rows, _ = api_client.traffic(F, limit=999999)
    assert len(rows) <= 5000


def test_layer_geojson_normalized_and_year_kept():
    recs = api_client.layer("lisa", F)
    assert recs and all(r["year"] == 2025 and "lon" in r and "lisa_quadrant" in r for r in recs)


def test_prediction_client_validation_blocks_bad_input():
    s = api_client.model_schema()["fields"]
    bad = dict(city="London", osm_type="primary", flow_scope="whole_road", osm_lanes=99, lon=0, lat=51)
    assert "osm_lanes" in _validate(s, bad)


def test_prediction_server_error_mapped():
    with pytest.raises(ApiError) as e:
        api_client.predict({"city": "London", "osm_type": "bogus", "flow_scope": "whole_road", "lon": 0, "lat": 51})
    assert e.value.code == "invalid_prediction_input"
