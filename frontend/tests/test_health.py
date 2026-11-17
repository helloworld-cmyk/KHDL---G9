import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from components import health  # noqa: E402


def _row(lid, value, flags=None, direction="both"):
    return {"location_id": lid, "direction": direction, "metric_type": "AADT",
            "value": value, "quality_flags": flags or [], "osm_name": None,
            "osm_type": "primary"}


def test_only_the_large_move_is_flagged():
    cur = [_row(f"s{i}", 1000) for i in range(8)] + [_row("s8", 1800)]
    prev = [_row(f"s{i}", 1000) for i in range(8)] + [_row("s8", 1000)]

    df = health.compute(cur, prev, threshold=3.5)

    assert len(df) == 9
    flagged = df[df["flagged"]]
    assert list(flagged["location_id"]) == ["s8"]
    assert flagged.iloc[0]["pct_change"] > 70
    assert abs(flagged.iloc[0]["z"]) >= 3.5


def test_zero_and_missing_values_are_dropped():
    cur = [_row("a", 0), _row("b", 500), _row("c", None)]
    prev = [_row("a", 400), _row("b", 400), _row("c", 400)]

    df = health.compute(cur, prev, threshold=3.5)

    assert set(df["location_id"]) == {"b"}


def test_no_previous_year_returns_empty_frame():
    df = health.compute([_row("a", 500)], [], threshold=3.5)
    assert df.empty


def test_flags_are_attached_to_the_station():
    cur = [_row("a", 900, flags=["station_moved"])]
    prev = [_row("a", 800)]
    df = health.compute(cur, prev, threshold=3.5)
    assert df.iloc[0]["flags"] == ["station_moved"]
