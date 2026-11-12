import pytest

from backend.services.metadata import build_city_summaries, city_warning, parse_year_range
from backend.tests.fake_data import FAKE_CITY, FAKE_CITY_B, fake_metadata, fake_quality


@pytest.mark.parametrize("text,expected", [("2015-2025", (2015, 2025)), ("2023-2023", (2023, 2023))])
def test_parse_year_range(text, expected):
    assert parse_year_range(text) == expected


def test_parse_year_range_rejects_other_formats():
    with pytest.raises(ValueError):
        parse_year_range("2017-2019; 2021")


def test_city_warning_rules():
    assert city_warning(["observed"], ["AADT", "AAWT"]) is None
    assert "modelled" in city_warning(["modelled"], ["AADT_modelled"])
    assert "proxy" in city_warning(["proxy"], ["AADT_weekday_proxy"])
    assert city_warning(["observed", "provider_estimated"], ["AADT"]).startswith("Một phần")
    assert "AAWT_as_AADT" in city_warning(["observed"], ["AAWT_as_AADT", "TR_AAWT_as_AADT"])


def test_city_summaries(traffic_frame):
    cities = {c["city"]: c for c in build_city_summaries(fake_quality(), fake_metadata(), traffic_frame)}
    a, b = cities[FAKE_CITY], cities[FAKE_CITY_B]
    assert (a["year_min"], a["year_max"], a["years"]) == (2023, 2024, [2023, 2024])
    assert a["metric_types"] == ["AADT", "TR_AADT"] and a["data_kinds"] == ["observed", "provider_estimated"]
    assert a["center"] == (10.0, 50.0)  # [lon, lat] from metadata
    assert b["center"] is None  # metadata has no coordinates: null, not derived from geometry
    assert list(cities) == sorted(cities)
