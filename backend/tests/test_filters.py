import pytest

from backend.config import MAX_LIMIT
from backend.errors import ApiError, ErrorCode
from backend.filters import (ORDER_COLUMN, TrafficFilters, add_logical_order, apply_traffic_filters,
                             build_traffic_filters, check_limit, check_year, parse_bbox, truncate)
from backend.tests.fake_data import FAKE_CITY


def _city(frame):
    return add_logical_order(frame[frame.city == FAKE_CITY])


def _keys(frame):
    return list(zip(frame.location_id, frame.year, frame.metric_type))


@pytest.mark.parametrize("raw", ["1,2,3", "a,b,c,d", "1,2,3,nan", "10,50,9,51", "10,51,11,50",
                                 "-181,0,0,1", "0,-91,1,0", "1,2,3,4,5"])
def test_parse_bbox_rejects_malformed(raw):
    with pytest.raises(ApiError) as err:
        parse_bbox(raw)
    assert err.value.code is ErrorCode.INVALID_FILTER and err.value.status_code == 400


def test_parse_bbox_accepts_valid_and_empty():
    box = parse_bbox("9.5,49.5,10.5,50.5")
    assert (box.min_lon, box.min_lat, box.max_lon, box.max_lat) == (9.5, 49.5, 10.5, 50.5)
    assert parse_bbox(None) is None and parse_bbox("") is None


def test_limit_validation():
    check_limit(1)
    check_limit(MAX_LIMIT)
    with pytest.raises(ApiError) as too_large:
        check_limit(MAX_LIMIT + 1)
    assert too_large.value.code is ErrorCode.LIMIT_TOO_LARGE and too_large.value.status_code == 413
    with pytest.raises(ApiError) as too_small:
        check_limit(0)
    assert too_small.value.code is ErrorCode.INVALID_FILTER


@pytest.mark.parametrize("year,ok", [(2014, False), (2015, True), (2025, True), (2026, False)])
def test_year_range(year, ok):
    if ok:
        check_year(year)
    else:
        with pytest.raises(ApiError) as err:
            check_year(year)
        assert err.value.message == "year must be between 2015 and 2025"


def test_unknown_metric_and_flow_are_rejected():
    common = dict(city=FAKE_CITY, year=None, ml_only=False, coverage_ok=False, bbox=None,
                  geometry_mode="point", limit=10, known_metric_types={"AADT", "TR_AADT"})
    with pytest.raises(ApiError):
        build_traffic_filters(metric_type="AADTX", flow_scope=None, **common)
    with pytest.raises(ApiError):
        build_traffic_filters(metric_type=None, flow_scope="both", **common)


def test_logical_order_is_sorted_and_keeps_source_order_of_duplicates(traffic_frame):
    ordered = _city(traffic_frame)
    keys = list(zip(ordered.location_id, ordered.year, ordered.direction, ordered.metric_type))
    assert keys == sorted(keys)
    assert list(ordered[ORDER_COLUMN]) == list(range(len(ordered)))
    duplicates = ordered[ordered.location_id == "D1"]
    assert list(duplicates.osmid) == ["1", "2"]  # same order as in the source rows


def test_attribute_filters(traffic_frame):
    frame = _city(traffic_frame)
    by_year = apply_traffic_filters(frame, TrafficFilters(city=FAKE_CITY, year=2023))
    assert set(by_year.year) == {2023}
    by_metric = apply_traffic_filters(frame, TrafficFilters(city=FAKE_CITY, metric_type="TR_AADT"))
    assert set(by_metric.metric_type) == {"TR_AADT"}
    by_flow = apply_traffic_filters(frame, TrafficFilters(city=FAKE_CITY, flow_scope="one_direction"))
    assert set(by_flow.location_id) == {"L4"}
    ml = apply_traffic_filters(frame, TrafficFilters(city=FAKE_CITY, ml_only=True))
    assert ml.ml_label_ok.all() and "L4" not in set(ml.location_id)


def test_coverage_ok_keeps_null_and_nine_or_more(traffic_frame):
    frame = _city(traffic_frame)
    kept = apply_traffic_filters(frame, TrafficFilters(city=FAKE_CITY, coverage_ok=True))
    months = kept.months_covered
    assert (months.isna() | (months >= 9)).all()
    assert "L3" in set(kept.location_id)  # null months_covered = provider annual figure, kept
    assert not ((kept.location_id == "L1") & (kept.year == 2023)).any()  # 6 months, dropped


def test_bbox_filter_uses_representative_point(traffic_frame):
    frame = _city(traffic_frame)
    inside = apply_traffic_filters(frame, TrafficFilters(city=FAKE_CITY, bbox=parse_bbox("9,49,11,51")))
    assert "L4" not in set(inside.location_id)  # (20, 55) is outside
    assert "LINE" in set(inside.location_id)


def test_duplicate_keys_are_all_returned_and_ml_only_has_none(traffic_frame):
    frame = _city(traffic_frame)
    key = ["city", "location_id", "year", "direction", "metric_type"]
    everything = apply_traffic_filters(frame, TrafficFilters(city=FAKE_CITY))
    assert everything.duplicated(key, keep=False).sum() == 2
    ml = apply_traffic_filters(frame, TrafficFilters(city=FAKE_CITY, ml_only=True))
    assert not ml.duplicated(key).any()


def test_truncation_is_stable(traffic_frame):
    frame = _city(traffic_frame)
    subset = apply_traffic_filters(frame, TrafficFilters(city=FAKE_CITY))
    head, total, truncated = truncate(subset, 3)
    assert total == len(subset) and truncated and len(head) == 3
    assert _keys(head) == _keys(subset)[:3]
    shuffled = add_logical_order(frame.sample(frac=1, random_state=7).drop(columns=ORDER_COLUMN))
    again, _, _ = truncate(apply_traffic_filters(shuffled, TrafficFilters(city=FAKE_CITY)), 3)
    assert _keys(again) == _keys(head)
    _, _, not_truncated = truncate(subset, len(subset))
    assert not not_truncated
