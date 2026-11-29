"""F8 M3: Paris with measured hourly flows (PREREG_F8.md section 6) and the four wave-1
cities with F1 forecasts (PREREG_F8 amendment 30/11). One nodes.parquet for both.

    python -m assets.f8_m3 \
      --flows <D>/bottleneck/paris_node_flows.parquet \
      --f1-dir <W>/outputs/network_aadt --k-factor <W>/outputs/bottleneck/k_factor.csv \
      --network <D>/network --capacity outputs/bottleneck/capacity_table.csv \
      --input <P> --output <W>/outputs/bottleneck

Without --flows only the F1 cities run; without --f1-dir only Paris. With --input, data_version
is the fingerprint of that file (the run's traffic_clean); without it, it comes from the inputs.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd

from assets.bottleneck import (
    EXIT_SKIPPED,
    G_GREEN,
    city_lane_medians,
    directional_capacity,
    file_fingerprint,
    k_lookups,
    load_capacity_table,
    load_edges,
    osm_type_group,
)

CITY = "Paris"
PEAK_END_HOURS = (8, 9, 18, 19)   # gio is the end of the hour interval
OPPOSITE_DEG = 135.0
K_CONGESTED = 30.0
N_BOOT = 10_000
SEED = 42
G_GRID = (0.35, 0.40, 0.45, 0.50, 0.55)

NODE_COLUMNS = [
    "city", "node_id", "co_den", "n_huong_vao", "n_pha", "n_gio_y", "Y", "nguong_Y", "qua_tai",
    "vc_doan_max", "co_chai_an", "n_gio_k", "ty_le_gio_tac", "data_version",
]
# nodes.parquet of the release (plan 7.3, backend/extension_readers.py), then Paris detail columns
RELEASE_COLUMNS = [
    "city", "node_id", "lon", "lat", "node_type", "n_pha", "y_critical", "y_critical_q10",
    "max_vc_doan_vao", "nguon_luu_luong", "nut_co_chai_an",
]
PARIS_DETAIL = ["co_den", "n_huong_vao", "n_gio_y", "Y", "nguong_Y", "qua_tai", "vc_doan_max",
                "co_chai_an", "n_gio_k", "ty_le_gio_tac"]
OUTPUT_COLUMNS = RELEASE_COLUMNS + PARIS_DETAIL + ["data_version"]
F1_CITIES = ("Vienna", "Zurich", "Hamburg", "Oslo")
K_SHIFT = 0.02
EVAL_COLUMNS = [
    "chuc_nang", "thanh_pho", "buoc", "phuong_phap", "g", "nguong_Y", "thuoc_do", "gia_tri",
    "ci95_thap", "ci95_cao", "n_nut_qua_tai", "n_nut_con_lai", "n_co_chai_an", "ket_luan",
    "ghi_chu", "data_version",
]


def angle_diff(a: float, b: float) -> float:
    d = abs(a - b) % 360.0
    return min(d, 360.0 - d)


def phase_groups(bearings: Sequence[float]) -> list[int]:
    """Phase index per approach: an approach joins a phase when it is opposite (>= 135 deg) to every member."""
    phases: list[list[int]] = []
    labels = [0] * len(bearings)
    for i, b in enumerate(bearings):
        for p, members in enumerate(phases):
            if all(angle_diff(b, bearings[j]) >= OPPOSITE_DEG for j in members):
                members.append(i)
                labels[i] = p
                break
        else:
            phases.append([i])
            labels[i] = len(phases) - 1
    return labels


def peak_rows(flows: pd.DataFrame) -> pd.DataFrame:
    gio = pd.to_datetime(flows["gio"])
    start = gio - pd.Timedelta(hours=1)
    mask = gio.dt.hour.isin(PEAK_END_HOURS) & (start.dt.dayofweek < 5)
    return flows.loc[mask].copy()


def approach_capacity(flows: pd.DataFrame, network_dir: Path, capacity_path: Path) -> pd.Series:
    """Saturation flow (veh/h) of each approach edge in the direction into the node."""
    edges = load_edges(network_dir, CITY)
    if edges is None:
        raise FileNotFoundError(f"no {CITY} edges in {network_dir}")
    s_map, lanes_map = load_capacity_table(capacity_path)
    dcap = directional_capacity(edges, s_map, lanes_map, city_lane_medians(edges))
    pairs = flows[["node_id", "edge_id"]].drop_duplicates().merge(dcap, on="edge_id", how="left")
    cap = np.where(pairs["v"] == pairs["node_id"], pairs["cap_f"],
                   np.where(pairs["u"] == pairs["node_id"], pairs["cap_b"], np.nan))
    return pd.Series(cap, index=pd.MultiIndex.from_frame(pairs[["node_id", "edge_id"]]), name="cap")


def node_table(flows: pd.DataFrame, cap: pd.Series, green: float, data_version: str) -> pd.DataFrame:
    threshold = 2 * green          # 1 - L/C with two phases
    peak = peak_rows(flows)
    peak = peak.join(cap, on=["node_id", "edge_id"])
    peak["y"] = peak["q"] / peak["cap"]
    rows = []
    for node, grp in peak.groupby("node_id", sort=True):
        appr = grp.drop_duplicates("edge_id").sort_values("edge_id")
        edges = appr["edge_id"].tolist()
        labels = dict(zip(edges, phase_groups(appr["bearing"].tolist())))
        wide_y = grp.pivot_table(index="gio", columns="edge_id", values="y", aggfunc="first").reindex(columns=edges)
        full = wide_y.dropna()
        if len(full):
            by_phase = full.T.groupby([labels[e] for e in full.columns]).max()
            y_hour = by_phase.sum(axis=0)
            big_y = float(y_hour.median())
        else:
            big_y = np.nan
        vc = (grp.groupby("edge_id")["q"].median() / grp.groupby("edge_id")["cap"].first()).reindex(edges)
        wide_k = grp.pivot_table(index="gio", columns="edge_id", values="k", aggfunc="first")
        has_k = wide_k.notna().any(axis=1)
        congested = (wide_k > K_CONGESTED).any(axis=1)
        over = bool(big_y > threshold) if pd.notna(big_y) else False
        rows.append({
            "city": CITY, "node_id": node, "co_den": bool(appr["co_den"].any()),
            "n_huong_vao": len(edges), "n_pha": len(set(labels.values())), "n_gio_y": len(full),
            "Y": big_y, "nguong_Y": threshold, "qua_tai": over,
            "vc_doan_max": float(vc.max()) if vc.notna().any() else np.nan,
            # M3 covers signalised nodes only (7.3; PREREG_F8 amendment 30/11)
            "co_chai_an": over and bool(appr["co_den"].any()) and bool(vc.notna().all())
                          and bool((vc < 1).all()),
            "n_gio_k": int(has_k.sum()),
            "ty_le_gio_tac": float(congested[has_k].mean()) if has_k.any() else np.nan,
            "data_version": data_version,
        })
    return pd.DataFrame(rows, columns=NODE_COLUMNS)


def bootstrap_diff(a: np.ndarray, b: np.ndarray, n_boot: int, seed: int) -> tuple[float, float, float]:
    """Mean(a) - mean(b), resampling nodes within each group."""
    rng = np.random.default_rng(seed)
    diff = a.mean() - b.mean()
    ia = rng.integers(0, len(a), size=(n_boot, len(a)))
    ib = rng.integers(0, len(b), size=(n_boot, len(b)))
    boot = a[ia].mean(axis=1) - b[ib].mean(axis=1)
    lo, hi = np.quantile(boot, [0.025, 0.975])
    return float(diff), float(lo), float(hi)


def evaluate(nodes: pd.DataFrame, green: float, method: str, n_boot: int, seed: int) -> dict:
    sig = nodes.loc[nodes["co_den"] & nodes["ty_le_gio_tac"].notna() & nodes["Y"].notna()]
    over = sig.loc[sig["qua_tai"], "ty_le_gio_tac"].to_numpy(float)
    rest = sig.loc[~sig["qua_tai"], "ty_le_gio_tac"].to_numpy(float)
    row = dict.fromkeys(EVAL_COLUMNS)
    row.update(
        chuc_nang="F8", thanh_pho=CITY, buoc="M3", phuong_phap=method, g=green, nguong_Y=2 * green,
        thuoc_do="chenh_ty_le_gio_tac_qua_tai_tru_con_lai", n_nut_qua_tai=len(over),
        n_nut_con_lai=len(rest), n_co_chai_an=int(nodes["co_chai_an"].sum()),
        data_version=nodes["data_version"].iloc[0] if len(nodes) else None,
    )
    if len(over) == 0 or len(rest) == 0:
        row.update(ket_luan="chua_kiem_chung_duoc",
                   ghi_chu="một nhóm nút có đèn không có nút nào; danh sách nút cổ chai ẩn vẫn giữ")
        return row
    diff, lo, hi = bootstrap_diff(over, rest, n_boot, seed)
    passed = diff > 0 and lo > 0
    row.update(gia_tri=diff, ci95_thap=lo, ci95_cao=hi,
               ket_luan="kiem_chung_duoc" if passed else "chua_kiem_chung_duoc",
               ghi_chu="" if passed else "không đạt luật mục 6; danh sách nút cổ chai ẩn vẫn giữ")
    return row


def node_points(network_dir: Path, city: str) -> pd.DataFrame:
    path = network_dir / f"{city.lower()}_nodes.parquet"
    if not path.is_file():
        raise FileNotFoundError(f"no {city} nodes in {network_dir}")
    return pd.read_parquet(path, columns=["node_id", "lon", "lat", "highway"])


def paris_release(nodes: pd.DataFrame, points: pd.DataFrame) -> pd.DataFrame:
    """Paris M3 rows in the release layout (7.3) plus the measured-flow detail columns."""
    out = nodes.merge(points, on="node_id", how="left").dropna(subset=["lon", "lat"])
    out["node_type"] = out["highway"].astype("string")
    out["y_critical"] = out["Y"]
    out["y_critical_q10"] = np.nan
    out["max_vc_doan_vao"] = out["vc_doan_max"]
    out["nguon_luu_luong"] = "do_that"
    out["nut_co_chai_an"] = np.where(out["co_chai_an"], "chac", None)
    return out.reindex(columns=RELEASE_COLUMNS + PARIS_DETAIL)


def f1_approaches(city: str, network_dir: Path, f1_path: Path, s_map: dict, lanes_map: dict,
                  city_k: dict, pooled_k: dict) -> pd.DataFrame | None:
    """Approaches of signalised nodes with their F1 flow inputs (PREREG_F8 amendment 30/11)."""
    edges = load_edges(network_dir, city)
    nodes_path = network_dir / f"{city.lower()}_nodes.parquet"
    if edges is None or not nodes_path.is_file() or not f1_path.is_file():
        return None
    points = node_points(network_dir, city)
    signals = set(points.loc[points["highway"].astype("string").str.lower().eq("traffic_signals"),
                             "node_id"])
    dcap = directional_capacity(edges, s_map, lanes_map, city_lane_medians(edges))
    app = pd.DataFrame({
        "node_id": edges["v"].to_numpy(),
        "edge_id": edges["edge_id"].to_numpy(),
        "bearing": pd.to_numeric(edges["bearing"], errors="coerce").to_numpy(),
        "oneway": edges["oneway"].astype("boolean").fillna(False).astype(bool).to_numpy(),
        "osm_type": edges["osm_type"].to_numpy(),
        "cap": dcap["cap_f"].to_numpy(dtype=float),
    })
    app = app[app["node_id"].isin(signals) & (app["cap"] > 0)]
    f1 = pd.read_parquet(f1_path, columns=["edge_id", "predicted_aadt", "q10", "data_version"])
    app = app.merge(f1, on="edge_id", how="left")
    groups = [osm_type_group(t) for t in app["osm_type"]]
    app["k"] = [city_k.get((city, g, "AADT"), pooled_k.get((g, "AADT"), np.nan)) for g in groups]
    app["d"] = np.where(app["oneway"], 1.0, 0.5)
    app["city"] = city
    return app.merge(points[["node_id", "lon", "lat"]], on="node_id", how="left")


def f1_node_table(app: pd.DataFrame, green: float, k_shift: float = 0.0) -> pd.DataFrame:
    """Y from the central forecast and from q10 for each signalised node of one F1 city."""
    threshold = 2 * green
    k = (app["k"] + k_shift).clip(lower=0)
    frame = app.assign(y=app["predicted_aadt"] * k * app["d"] / app["cap"],
                       y10=app["q10"] * k * app["d"] / app["cap"])
    rows = []
    for node, grp in frame.groupby("node_id", sort=True):
        labels = phase_groups(grp["bearing"].fillna(0.0).tolist())
        complete = bool(grp["y"].notna().all() and grp["y10"].notna().all())
        if complete:
            big_y = float(grp["y"].groupby(labels).max().sum())
            big_y10 = float(grp["y10"].groupby(labels).max().sum())
            vc_max = float(grp["y"].max())
            free = bool((grp["y"] < 1).all())
        else:
            big_y = big_y10 = vc_max = np.nan
            free = False
        sure = complete and free and big_y10 > threshold
        maybe = complete and free and not sure and big_y > threshold
        first = grp.iloc[0]
        rows.append({
            "city": first["city"], "node_id": node, "lon": first["lon"], "lat": first["lat"],
            "node_type": "traffic_signals", "n_pha": len(set(labels)), "y_critical": big_y,
            "y_critical_q10": big_y10, "max_vc_doan_vao": vc_max, "nguon_luu_luong": "f1",
            "nut_co_chai_an": "chac" if sure else ("co_the" if maybe else None),
        })
    return pd.DataFrame(rows, columns=RELEASE_COLUMNS)


def f1_rows(app: pd.DataFrame, city: str, data_version: str) -> list[dict]:
    """Main list and sensitivity (g, K +- 2 points) for one F1 city; no G2 rule without labels."""
    settings = [(G_GREEN, 0.0, "f1_chinh")]
    settings += [(g, 0.0, "do_nhay_g") for g in G_GRID]
    settings += [(G_GREEN, s, "do_nhay_k") for s in (-K_SHIFT, K_SHIFT)]
    rows = []
    for green, shift, method in settings:
        table = f1_node_table(app, green, shift)
        with_y = table["y_critical"].notna()
        over = with_y & (table["y_critical"] > 2 * green)
        n_sure = int((table["nut_co_chai_an"] == "chac").sum())
        n_maybe = int((table["nut_co_chai_an"] == "co_the").sum())
        row = dict.fromkeys(EVAL_COLUMNS)
        row.update(
            chuc_nang="F8", thanh_pho=city, buoc="M3", phuong_phap=method, g=green,
            nguong_Y=2 * green, thuoc_do="so_nut_co_chai_an_chac", gia_tri=float(n_sure),
            n_nut_qua_tai=int(over.sum()), n_nut_con_lai=int((with_y & ~over).sum()),
            n_co_chai_an=n_sure, ket_luan="chi_bao_danh_sach",
            ghi_chu=(f"co_the={n_maybe}; k_lech={shift:+.2f}; "
                     f"nut_khong_du_du_bao={int((~with_y).sum())}"),
            data_version=data_version,
        )
        rows.append(row)
    return rows


def run(args: argparse.Namespace) -> tuple[int, str]:
    if args.input is not None and not args.input.is_file():
        return EXIT_SKIPPED, f"skipped: no {args.input}"
    fixed_version = file_fingerprint(args.input) if args.input is not None else None
    parts: list[pd.DataFrame] = []
    rows: list[dict] = []
    versions: set[str] = set()
    notes: list[str] = []

    if args.flows is not None and args.flows.is_file():
        flows = pd.read_parquet(args.flows)
        version = fixed_version or str(flows["data_version"].iloc[0])
        versions.add(version)
        cap = approach_capacity(flows, args.network, args.capacity)
        nodes = node_table(flows, cap, G_GREEN, version)
        rows.append(evaluate(nodes, G_GREEN, "chinh", args.n_boot, args.seed))
        for g in G_GRID:
            rows.append(evaluate(node_table(flows, cap, g, version), g, "do_nhay_g",
                                 args.n_boot, args.seed))
        parts.append(paris_release(nodes, node_points(args.network, CITY)))
        notes.append(f"Paris {len(nodes)} nodes, {rows[0]['n_co_chai_an']} hidden "
                     f"({rows[0]['ket_luan']})")
    elif args.flows is not None:
        notes.append(f"Paris skipped (no {args.flows})")

    if args.f1_dir is not None:
        if args.k_factor is None or not args.k_factor.is_file():
            notes.append(f"F1 cities skipped (no k_factor {args.k_factor})")
        else:
            s_map, lanes_map = load_capacity_table(args.capacity)
            city_k, pooled_k = k_lookups(pd.read_csv(args.k_factor))
            for city in args.cities:
                app = f1_approaches(city, args.network, args.f1_dir / f"{city.casefold()}.parquet",
                                    s_map, lanes_map, city_k, pooled_k)
                if app is None or app.empty:
                    notes.append(f"{city} skipped (no F1 or N0)")
                    continue
                version = fixed_version or str(app["data_version"].dropna().iloc[0])
                versions.add(version)
                table = f1_node_table(app, G_GREEN)
                parts.append(table)
                rows.extend(f1_rows(app, city, version))
                tags = table["nut_co_chai_an"]
                notes.append(f"{city} {len(table)} signalised, {int((tags == 'chac').sum())} chac, "
                             f"{int((tags == 'co_the').sum())} co_the")

    if not parts:
        return EXIT_SKIPPED, "skipped: " + ("; ".join(notes) or "no Paris flows and no F1 city")
    if len(versions) > 1:
        raise ValueError(f"inputs have different data_version {sorted(versions)}; pass --input")
    out = pd.concat(parts, ignore_index=True)
    out["data_version"] = versions.pop()
    out = out.reindex(columns=OUTPUT_COLUMNS)
    args.output.mkdir(parents=True, exist_ok=True)
    out.round(6).to_parquet(args.output / "nodes.parquet", index=False)
    result = pd.DataFrame(rows, columns=EVAL_COLUMNS)
    num = ["g", "nguong_Y", "gia_tri", "ci95_thap", "ci95_cao"]
    result[num] = result[num].astype(float).round(6)
    result.to_csv(args.output / "danh_gia_m3.csv", index=False, encoding="utf-8")
    return 0, "f8_m3 ok: " + "; ".join(notes)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m assets.f8_m3",
                                description="F8 M3: Paris (measured) and F1 cities")
    p.add_argument("--flows", type=Path, default=None, help="paris_node_flows.parquet")
    p.add_argument("--network", type=Path, required=True, help="N0 directory (data/network)")
    p.add_argument("--capacity", type=Path, required=True, help="capacity_table.csv")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--f1-dir", type=Path, default=None, help="F1 output, one <city>.parquet per city")
    p.add_argument("--k-factor", type=Path, default=None, help="k_factor.csv of the bottleneck step")
    p.add_argument("--cities", nargs="+", default=list(F1_CITIES))
    p.add_argument("--input", type=Path, default=None,
                   help="traffic_clean.parquet of the run; data_version is its fingerprint")
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--n-boot", type=int, default=N_BOOT)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        code, message = run(args)
    except Exception as exc:
        print(f"f8_m3 error: {exc}", file=sys.stderr)
        return 1
    print(message)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
