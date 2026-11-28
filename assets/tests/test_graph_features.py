import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry import LineString

from assets import graph_features
from pipeline.utils.fingerprint import file_fingerprint


def traffic_row(city, location_id, osmid, lon, lat, flow_scope="whole_road", direction=None):
    return {
        "city": city, "location_id": location_id, "osmid": osmid,
        "flow_scope": flow_scope, "direction": direction, "osm_type": "primary",
        "lon": lon, "lat": lat, "year": 2025,
    }


def edge_rows():
    records = []
    for u, v, way in [(1, 2, "100"), (2, 3, "200"), (3, 4, "300")]:
        records.append({
            "u": u, "v": v, "key": 0, "osmids": way, "length": 100.0, "travel_time": 10.0,
            "geometry": LineString([(10.0 + u, 47.0), (10.0 + v, 47.0)]),
            "betweenness_length": 0.1 * u, "betweenness_time": 0.2 * u,
            "betweenness_local_2km": 0.3 * u, "betweenness_local_5km": 0.4 * u,
            "degree_avg": 2.0, "closeness_avg": 0.5, "intersection_density_300m": 1.0,
        })
    return gpd.GeoDataFrame(records, crs=4326)


class GraphFeaturesTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.traffic = self.root / "traffic.parquet"
        self.source = self.root / "source"
        self.output = self.root / "graph"
        self.source.mkdir()

        pd.DataFrame([
            traffic_row("Zurich", "Z1", "100", 10.1, 47.0),
            traffic_row("Zurich", "Z2", "200", 10.2, 47.0),
            traffic_row("Zurich", "Z3", "999", 10.3, 47.0),  # osmid không có trong đồ thị
            traffic_row("Vienna", "V1", "100", 16.3, 48.2),  # thành phố không có đồ thị
        ]).to_parquet(self.traffic, index=False)
        edge_rows().to_parquet(self.source / "edges_zurich.parquet", index=False)

    def cli(self, *args):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return graph_features.main([
                "--input", str(self.traffic), "--output", str(self.output),
                "--graph-source", str(self.source), *args,
            ])

    def test_columns_version_and_graph_less_city_absent(self):
        self.assertEqual(self.cli(), 0)
        result = pd.read_parquet(self.output / "graph_features.parquet")
        self.assertEqual(list(result.columns), graph_features.REQUIRED_COLS + graph_features.EXTRA_COLS)
        self.assertEqual(set(result.city), {"Zurich"})  # Vienna không có đồ thị -> không có dòng
        self.assertEqual(len(result), 3)  # mọi vị trí Zurich, kể cả không nối được
        self.assertEqual(set(result.data_version), {file_fingerprint(self.traffic)})
        status = result.set_index("location_id")["graph_match_status"].to_dict()
        self.assertEqual(status["Z1"], "matched")
        self.assertEqual(status["Z2"], "matched")
        self.assertEqual(status["Z3"], "osmid_not_in_graph")

    def test_no_graph_city_returns_skip(self):
        self.assertEqual(self.cli("--cities", "Vienna"), graph_features.EXIT_SKIPPED)
        self.assertFalse((self.output / "graph_features.parquet").exists())


if __name__ == "__main__":
    unittest.main()
