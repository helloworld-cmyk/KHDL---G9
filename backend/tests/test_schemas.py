import json
import math
import typing

import pytest
from pydantic import ValidationError

from backend import config
from backend.schemas import (DataKind, EdaStat, FlowScope, GeometryMode, LayerType, OsmMatchStatus,
                             PredictRequest, TrafficRecord)
from backend.services import envelope_fields


def test_literals_match_config_vocabulary():
    assert typing.get_args(FlowScope) == config.FLOW_SCOPES
    assert typing.get_args(DataKind) == config.DATA_KINDS
    assert typing.get_args(OsmMatchStatus) == config.OSM_MATCH_STATUSES
    assert typing.get_args(GeometryMode) == config.GEOMETRY_MODES
    assert typing.get_args(LayerType) == config.LAYER_TYPES


def test_envelope_fields_and_utc_timestamp():
    fields = envelope_fields()
    assert (fields["api_version"], fields["data_version"], fields["unit"]) == ("v1", "v2", "vehicles_per_day")
    stat = EdaStat(city="X", metric_type="AADT", flow_scope="whole_road", osm_type=None, year_window="2024",
                   n_locations=1, n_observations=1, mean=1.0, median=1.0, iqr=0.0, p10=1.0, p90=1.0,
                   missing_lanes_rate=0.0, missing_maxspeed_rate=0.0)
    from backend.schemas import EdaResponse
    text = EdaResponse(**fields, data=[stat]).model_dump_json()
    assert json.loads(text)["generated_at"].endswith("Z")


def test_nan_and_inf_serialize_to_null():
    stat = EdaStat(city="X", metric_type="AADT", flow_scope="whole_road", osm_type=None, year_window="2024",
                   n_locations=1, n_observations=1, mean=math.nan, median=math.inf, iqr=-math.inf,
                   p10=None, p90=1.0, missing_lanes_rate=None, missing_maxspeed_rate=0.0)
    data = json.loads(stat.model_dump_json())
    assert data["mean"] is None and data["median"] is None and data["iqr"] is None
    assert stat.mean is None  # converted when the model is built
    assert stat.model_dump(mode="json")["mean"] is None


@pytest.mark.parametrize("lat", [math.nan, math.inf])
def test_required_floats_reject_nan_and_inf(lat):
    with pytest.raises(ValidationError):
        PredictRequest.model_validate({"city": "London", "year": 2024, "osm_type": "primary",
                                       "flow_scope": "whole_road", "lon": -0.12, "lat": lat})


def test_unknown_fields_are_rejected():
    with pytest.raises(ValidationError):
        TrafficRecord.model_validate({"city": "X", "unexpected": 1})


@pytest.mark.parametrize("extra", [{"cluster_id": 1}, {"lisa_quadrant": "HH"}])
def test_predict_request_never_accepts_cluster_or_lisa(extra):
    body = {"city": "London", "year": 2024, "osm_type": "primary", "flow_scope": "whole_road",
            "lon": -0.12, "lat": 51.5}
    PredictRequest.model_validate(body)
    with pytest.raises(ValidationError):
        PredictRequest.model_validate({**body, **extra})
