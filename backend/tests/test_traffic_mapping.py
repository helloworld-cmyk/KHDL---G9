import json

from backend.filters import add_logical_order
from backend.schemas import TrafficFullResponse, TrafficRecord, TrafficRecordFull
from backend.services import envelope_fields
from backend.services.traffic import frame_to_records, geometry_to_geojson
from backend.tests.fake_data import FAKE_CITY


def _records(frame, mode="point"):
    ordered = add_logical_order(frame[frame.city == FAKE_CITY])
    return {(r["location_id"], r["year"], r["metric_type"]): r for r in frame_to_records(ordered, mode)}


def test_missing_values_become_null_never_zero(traffic_frame):
    record = _records(traffic_frame)[("L3", 2024, "AADT")]
    for field in ("value", "osm_lanes", "osm_maxspeed", "osm_oneway_implied", "osm_type", "months_covered"):
        assert record[field] is None, field
    assert record["coverage_known"] is False


def test_real_zero_stays_zero(traffic_frame):
    record = _records(traffic_frame)[("L1", 2024, "TR_AADT")]
    assert record["value"] == 0.0 and record["value"] is not None


def test_values_are_plain_python_types(traffic_frame):
    record = _records(traffic_frame)[("L1", 2024, "AADT")]
    assert type(record["year"]) is int and type(record["months_covered"]) is int
    assert type(record["value"]) is float and type(record["ml_label_ok"]) is bool
    assert type(record["osm_oneway_implied"]) is bool and record["unit"] == "vehicles_per_day"


def test_point_mode_has_lon_lat_and_no_geometry(traffic_frame):
    record = _records(traffic_frame)[("L1", 2024, "AADT")]
    assert "geometry" not in record and (record["lon"], record["lat"]) == (10.0, 50.0)
    TrafficRecord.model_validate(record)


def test_full_mode_serializes_point_and_line_geometry(traffic_frame):
    records = _records(traffic_frame, "full")
    point = records[("L1", 2024, "AADT")]["geometry"]
    line = records[("LINE", 2024, "AADT")]["geometry"]
    assert point == {"type": "Point", "coordinates": [10.0, 50.0]}
    assert line == {"type": "LineString", "coordinates": [[10.0, 50.0], [10.1, 50.1]]}
    assert records[("LINE", 2024, "AADT")]["s85"] is None  # +Inf becomes null
    for record in records.values():
        TrafficRecordFull.model_validate(record)


def test_geometry_to_geojson_handles_missing():
    assert geometry_to_geojson(None) is None


def test_response_json_has_null_not_nan(traffic_frame):
    records = list(_records(traffic_frame, "full").values())
    response = TrafficFullResponse(**envelope_fields(), data=records, total=len(records),
                               returned=len(records), truncated=False)
    text = response.model_dump_json()
    assert "NaN" not in text and "Infinity" not in text
    l3 = next(r for r in json.loads(text)["data"] if r["location_id"] == "L3")
    assert l3["value"] is None and l3["osm_lanes"] is None


def test_column_values_per_dtype():
    import math

    import pandas as pd

    from backend.services.traffic import column_values

    assert column_values(pd.Series([1.5, math.nan, math.inf, -math.inf, 0.0])) == [1.5, None, None, None, 0.0]
    ints = column_values(pd.Series([3, None], dtype="Int64"))
    assert ints == [3, None] and type(ints[0]) is int
    bools = column_values(pd.Series([True, None], dtype="boolean"))
    assert bools == [True, None] and type(bools[0]) is bool
    assert column_values(pd.Series(["a", None], dtype=object)) == ["a", None]
    assert type(column_values(pd.Series([2024]))[0]) is int


def test_geometry_to_geojson_handles_empty():
    from shapely.geometry import LineString

    assert geometry_to_geojson(LineString()) is None
