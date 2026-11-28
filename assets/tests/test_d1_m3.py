import pandas as pd

from assets.d1_m3 import BLOCKS, summarize


def test_registered_station_blocks_match_preregistration():
    assert BLOCKS["population_station"] == ["pop_500m", "pop_1km", "pop_density_1km"]
    assert BLOCKS["poi_station"] == ["poi_500m"]
    assert BLOCKS["station_package"] == [
        "pop_500m", "pop_1km", "pop_density_1km", "poi_500m"
    ]


def test_summary_uses_paired_fold_delta_and_sample_sd():
    frame = pd.DataFrame({
        "block": ["station_package"] * 3,
        "evaluation": ["spatial"] * 3,
        "d_mae_log10": [-0.1, 0.0, 0.1],
        "eligible_rows_block": [90] * 3,
        "eligible_locations_block": [30] * 3,
    })
    result = summarize(frame).iloc[0]
    assert result.mean_d_mae_log10 == 0
    assert result.sd_d_mae_log10 == 0.1
    assert result.eligible_rows_block == 90
