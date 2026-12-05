import tempfile
import unittest
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import LineString

from assets import bottleneck


class BottleneckTests(unittest.TestCase):
    def test_grouping_and_peak_hour_k(self):
        self.assertEqual(bottleneck.osm_type_group("motorway_link"), "motorway_trunk")
        self.assertEqual(bottleneck.osm_type_group("primary_link"), "primary")
        self.assertEqual(bottleneck.osm_type_group("residential"), "residential")
        self.assertEqual(bottleneck.osm_type_group("service"), "unclassified_living_street")
        self.assertEqual(bottleneck.osm_type_group(None), None)

        hourly_rows = []
        weekdays = pd.date_range("2024-01-01", periods=5, freq="D")
        weekends = pd.date_range("2024-01-06", periods=1, freq="D")
        for date in weekdays:
            day = date.strftime("%Y-%m-%d")
            hourly_rows.extend([("s1", day, 9.0)] * 23 + [("s1", day, 10.0)])
        for date in weekends:
            day = date.strftime("%Y-%m-%d")
            hourly_rows.extend([("s1", day, 7.0)] * 23 + [("s1", day, 70.0)])
        hourly_rows.extend([("s1", "2024-01-10", 5.0)] * 20)
        hourly = pd.DataFrame(hourly_rows, columns=["station", "date", "vol"])
        days = bottleneck.station_day_volume(hourly)
        self.assertEqual(len(days), 6)
        k = bottleneck.per_station_k(days).iloc[0]
        self.assertAlmostEqual(k.k_aadt, 10 / (23 * 9 + 10))
        self.assertAlmostEqual(k.k_aawt, 10 / (23 * 9 + 10))
        self.assertEqual(k.n_aawt, 5)

    def test_capacity_respects_scope_and_imputation(self):
        attrs = pd.DataFrame({
            "edge_id": ["a", "b", "c", "d", "e", np.nan],
            "osm_type": ["primary", "primary", "primary", "residential", "primary", "residential"],
            "lanes": [4.0, 4.0, 4.0, np.nan, 4.0, 4.0],
            "lanes_forward": [3.0, 3.0, 3.0, np.nan, 3.0, np.nan],
            "lanes_backward": [1.0, 1.0, np.nan, np.nan, 1.0, np.nan],
            "oneway": [False, False, False, False, False, False],
            "flow_scope": ["whole_road", "one_direction", "one_direction",
                           "whole_road", "unknown", "whole_road"],
        })
        result = bottleneck.capacity_frame(
            attrs,
            {"primary": 1900.0, "residential": 1200.0},
            {"primary": 2.0, "residential": 2.0},
            {"primary": 3.0, "residential": 2.5},
        )
        self.assertEqual(result.loc[0, "lanes_used"], 4.0)
        self.assertEqual(result.loc[0, "capacity_vph"], 7600.0)
        self.assertEqual(result.loc[1, "lanes_used"], 2.0)
        self.assertEqual(result.loc[1, "capacity_vph"], 3800.0)
        self.assertEqual(result.loc[2, "lanes_used"], 2.0)
        self.assertEqual(result.loc[2, "capacity_vph"], 3800.0)
        self.assertEqual(result.loc[3, "lanes_used"], 2.5)
        self.assertEqual(result.loc[3, "capacity_vph"], 3000.0)
        self.assertTrue(result.loc[3, "lanes_imputed"])
        self.assertTrue(pd.isna(result.loc[4, "capacity_vph"]))
        self.assertTrue(pd.isna(result.loc[5, "capacity_vph"]))
        self.assertTrue(pd.isna(result.loc[5, "lanes_imputed"]))

    def test_cli_outputs_schema_rank_and_fingerprint(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            network = root / "network"
            output = root / "output"
            network.mkdir()
            output.mkdir()
            traffic_path = root / "traffic.parquet"
            capacity_path = output / "capacity_table.csv"
            k_path = root / "k_factor.csv"

            edges = gpd.GeoDataFrame({
                "edge_id": ["1_2_0"], "u": [1], "v": [2], "osm_type": ["primary"],
                "lanes": [2.0], "lanes_forward": [np.nan], "lanes_backward": [np.nan],
                "oneway": [False],
            }, geometry=[LineString([(10.0, 59.0), (10.01, 59.0)])], crs=4326)
            edges.to_parquet(network / "vienna_edges.parquet", index=False)
            pd.DataFrame({"node_id": [1, 2], "highway": ["traffic_signals", None]}).to_parquet(
                network / "vienna_nodes.parquet", index=False
            )
            pd.DataFrame({
                "osm_type": ["primary"], "s_vph_per_lane": [1900],
                "default_lanes": [2], "nguon": ["test"],
            }).to_csv(capacity_path, index=False)
            pd.DataFrame([{
                "city": "ALL", "osm_type_group": "primary", "metric_type": "AADT",
                "k": 0.1, "n_stations": 1, "nguon": "gop",
            }]).to_csv(k_path, index=False)
            pd.DataFrame([
                ("Vienna", "a", 2025, "both", "AADT", 10000.0,
                 "whole_road", "primary", 10.005, 59.0001),
                ("Vienna", "b", 2025, "both", "AADT", 10000.0,
                 "unknown", "primary", 10.005, 59.0001),
            ], columns=bottleneck.TRAFFIC_COLUMNS).to_parquet(traffic_path, index=False)

            result = bottleneck.main([
                "--input", str(traffic_path), "--network", str(network),
                "--output", str(output), "--cities", "Vienna", "--k-factor", str(k_path),
            ])
            self.assertEqual(result, 0)
            vc = pd.read_parquet(output / "vc_stations.parquet")
            self.assertEqual(list(vc.columns), bottleneck.VC_COLUMNS)
            self.assertEqual(len(vc), 2)
            self.assertEqual(set(vc.data_version), {bottleneck.file_fingerprint(traffic_path)})
            measured = vc.loc[vc.flow_scope == "whole_road"].iloc[0]
            self.assertAlmostEqual(measured.capacity_vph, 3800.0)
            self.assertAlmostEqual(measured.peak_vph, 1000.0)
            self.assertAlmostEqual(measured.vc_doan, 1000 / 3800)
            self.assertTrue(measured.co_den)
            self.assertAlmostEqual(measured.vc_co_den, 1000 / (0.45 * 3800))
            self.assertEqual(measured.vc_rank_city, 1.0)
            unknown = vc.loc[vc.flow_scope == "unknown"].iloc[0]
            self.assertTrue(pd.isna(unknown.vc_doan))
            self.assertTrue(pd.isna(unknown.capacity_vph))


class CutTests(unittest.TestCase):
    def _arc(self, cap, edge_id, u, v):
        return {"cap": float(cap), "members": [(edge_id, float(cap), "primary", None, None)]}

    def test_merged_arcs_sums_parallel_edges(self):
        dcap = pd.DataFrame({
            "edge_id": ["e1", "e2"], "u": [1, 1], "v": [2, 2],
            "osm_type": ["primary", "primary"], "bridge": [None, None],
            "tunnel": [None, None], "cap_f": [100.0, 50.0], "cap_b": [0.0, 0.0],
        })
        arcs = bottleneck.merged_arcs(dcap)
        self.assertEqual(set(arcs), {(1, 2)})
        self.assertEqual(arcs[(1, 2)]["cap"], 150.0)
        self.assertEqual(len(arcs[(1, 2)]["members"]), 2)

    def _twoway_edges(self, **tags):
        """One two-way OSM way stored by osmnx as two rows (u, v) and (v, u)."""
        base = {"osm_type": "primary", "lanes": 2.0, "lanes_forward": np.nan,
                "lanes_backward": np.nan, "oneway": False, "bridge": None, "tunnel": None}
        base.update(tags)
        return gpd.GeoDataFrame({
            "edge_id": ["1_2_0", "2_1_0"], "u": [1, 2], "v": [2, 1],
            **{key: [value, value] for key, value in base.items()},
        }, geometry=[LineString([(0, 0), (1, 0)]), LineString([(1, 0), (0, 0)])], crs=3035)

    def test_twoway_way_stored_twice_is_not_counted_twice(self):
        s_map = {"primary": 1800.0}
        dcap = bottleneck.directional_capacity(self._twoway_edges(), s_map, {"primary": 2.0}, {})
        arcs = bottleneck.merged_arcs(dcap)
        # 2 lanes in total: one lane each way, each direction listed once
        self.assertEqual(arcs[(1, 2)]["cap"], 1800.0)
        self.assertEqual(arcs[(2, 1)]["cap"], 1800.0)
        self.assertEqual([m[0] for m in arcs[(1, 2)]["members"]], ["1_2_0"])

    def test_twoway_pair_with_lane_tags_splits_the_total(self):
        edges = self._twoway_edges(lanes=3.0, lanes_forward=2.0, lanes_backward=1.0)
        dcap = bottleneck.directional_capacity(edges, {"primary": 1000.0}, {"primary": 2.0}, {})
        arcs = bottleneck.merged_arcs(dcap)
        # which row runs against the OSM way is unknown, so each direction gets half of 3 lanes
        self.assertEqual(arcs[(1, 2)]["cap"], 1500.0)
        self.assertEqual(arcs[(2, 1)]["cap"], 1500.0)

    def test_single_row_twoway_edge_still_gets_both_directions(self):
        edges = self._twoway_edges().iloc[[0]]
        arcs = bottleneck.merged_arcs(bottleneck.directional_capacity(edges, {"primary": 1800.0}, {}, {}))
        self.assertEqual(set(arcs), {(1, 2), (2, 1)})

    def test_bus_only_edges_are_dropped(self):
        with tempfile.TemporaryDirectory() as tmp:
            edges = self._twoway_edges()
            edges.loc[1, "osm_type"] = "busway"
            edges.to_parquet(Path(tmp) / "vienna_edges.parquet")
            loaded = bottleneck.load_edges(Path(tmp), "Vienna")
        self.assertEqual(loaded["edge_id"].tolist(), ["1_2_0"])

    def test_min_cut_chi_doan_picks_bottleneck(self):
        arcs = {
            (1, 2): self._arc(100, "e12", 1, 2),
            (2, 3): self._arc(30, "e23", 2, 3),
        }
        graph = bottleneck.build_cut_graph(arcs, "chi_doan", signals=set(),
                                           green=0.45, incoming={})
        source, sink = bottleneck.add_terminals(graph, "chi_doan", {1}, {3})
        value, members = bottleneck.extract_cut_members(graph, source, sink, arcs, "chi_doan")
        self.assertAlmostEqual(value, 30.0)
        self.assertEqual([m["edge_id"] for m in members], ["e23"])

    def test_min_cut_co_nut_limits_at_signal_node(self):
        arcs = {
            (1, 2): self._arc(1000, "e12", 1, 2),
            (2, 3): self._arc(1000, "e23", 2, 3),
        }
        incoming = bottleneck.incoming_capacity(arcs)
        graph = bottleneck.build_cut_graph(arcs, "co_nut", signals={2},
                                           green=0.45, incoming=incoming)
        source, sink = bottleneck.add_terminals(graph, "co_nut", {1}, {3})
        value, members = bottleneck.extract_cut_members(graph, source, sink, arcs, "co_nut")
        self.assertAlmostEqual(value, 450.0)
        node_members = [m["node_id"] for m in members if m["node_id"] is not None]
        self.assertEqual(node_members, [2])

    def test_ring_zone_nodes(self):
        nodes = pd.DataFrame({
            "node_id": [1, 2, 3],
            "lon": [16.37, 16.37, 16.37],
            "lat": [48.20, 48.16, 48.115],
        })
        inner, outer = bottleneck.ring_zone_nodes(nodes, 48.20, 16.37)
        self.assertIn(1, inner)
        self.assertNotIn(1, outer)
        self.assertIn(3, outer)
        self.assertNotIn(2, inner)
        self.assertNotIn(2, outer)

    def test_river_zone_nodes_split_two_banks(self):
        nodes = pd.DataFrame({
            "node_id": [1, 2, 3],
            "lon": [16.36, 16.38, 16.35],
            "lat": [48.20, 48.20, 48.21],
        })
        river = LineString([(16.37, 48.10), (16.37, 48.30)])
        bank_a, bank_b = bottleneck.river_zone_nodes(nodes, river)
        self.assertTrue(bank_a and bank_b)
        self.assertTrue(bank_a.isdisjoint(bank_b))
        self.assertEqual(bank_a | bank_b, {1, 2, 3})
        self.assertNotEqual((1 in bank_a), (2 in bank_a))

    def test_cut_cities_and_rivers_extended(self):
        self.assertEqual(
            bottleneck.CUT_CITIES,
            ["Vienna", "Zurich", "Hamburg", "Oslo", "Paris", "Madrid", "London", "Rennes"],
        )
        self.assertEqual(bottleneck.RIVER_ALIASES["Paris"], ["La Seine"])
        self.assertEqual(bottleneck.RIVER_ALIASES["Madrid"], ["Río Manzanares"])
        self.assertEqual(bottleneck.RIVER_ALIASES["London"], ["River Thames"])
        self.assertEqual(bottleneck.RIVER_ALIASES["Rennes"], ["La Vilaine"])
        for city in ("Paris", "Madrid", "London", "Rennes"):
            self.assertIn(city, bottleneck.RIVER_BBOX_DEG)

    def test_build_cuts_new_city_river_consistent(self):
        with tempfile.TemporaryDirectory() as temp:
            network = Path(temp) / "network"
            network.mkdir()
            edges = gpd.GeoDataFrame({
                "edge_id": ["e13", "e24", "e12", "e34"],
                "u": [1, 2, 1, 3], "v": [3, 4, 2, 4],
                "osm_type": ["primary"] * 4,
                "lanes": [2.0] * 4,
                "lanes_forward": [np.nan] * 4,
                "lanes_backward": [np.nan] * 4,
                "oneway": [False] * 4,
                "bridge": [None] * 4,
                "tunnel": [None] * 4,
            }, geometry=[
                LineString([(-1.70, 48.11), (-1.66, 48.11)]),
                LineString([(-1.70, 48.12), (-1.66, 48.12)]),
                LineString([(-1.70, 48.11), (-1.70, 48.12)]),
                LineString([(-1.66, 48.11), (-1.66, 48.12)]),
            ], crs=4326)
            edges.to_parquet(network / "rennes_edges.parquet", index=False)
            pd.DataFrame({
                "node_id": [1, 2, 3, 4],
                "lon": [-1.70, -1.70, -1.66, -1.66],
                "lat": [48.11, 48.12, 48.11, 48.12],
                "highway": [None, None, None, None],
            }).to_parquet(network / "rennes_nodes.parquet", index=False)
            river = LineString([(-1.68, 48.00), (-1.68, 48.30)])

            cuts, summary = bottleneck.build_cuts(
                network, {}, {"Rennes": river}, ["Rennes"],
                {"primary": 1900.0}, {"primary": 2.0}, {}, "testver", 0.45,
            )
            self.assertEqual(len(cuts), 4)
            self.assertEqual(set(summary["bien_the"]), {"chi_doan", "co_nut"})
            self.assertTrue(all(cid.startswith("Rennes:river:") for cid in summary["cut_id"]))
            totals = cuts.groupby("cut_id")["capacity_vph"].sum()
            for row in summary.itertuples(index=False):
                self.assertAlmostEqual(totals[row.cut_id], row.max_flow_vph)

            self.assertFalse(cuts["has_counter"].any())
            self.assertFalse(cuts["has_counter"].isna().any())

            blank_cuts, blank = bottleneck.build_cuts(
                network, {}, {"Rennes": river}, ["Rennes"],
                {"primary": 1900.0}, {"primary": 2.0}, {}, "testver", 0.45,
                vc_cities={"Vienna"},
            )
            self.assertTrue(blank_cuts["has_counter"].isna().all())
            self.assertTrue(blank["n_co_may"].isna().all())
            self.assertTrue(blank["observed_peak_vph"].isna().all())
            self.assertTrue(blank["ty_le_da_dem"].isna().all())


if __name__ == "__main__":
    unittest.main()
