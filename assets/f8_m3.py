"""F8 M3 in Paris with measured hourly flows (PREREG_F8.md section 6 and amendments).

    python -m assets.f8_m3 \
      --flows outputs/bottleneck/paris_node_flows.parquet \
      --network data/network \
      --capacity outputs/bottleneck/capacity_table.csv \
      --output outputs/bottleneck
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
    load_capacity_table,
    load_edges,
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
            "co_chai_an": over and bool(vc.notna().all()) and bool((vc < 1).all()),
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


def run(args: argparse.Namespace) -> tuple[int, str]:
    if not args.flows.is_file():
        return EXIT_SKIPPED, f"skipped: no {args.flows}"
    flows = pd.read_parquet(args.flows)
    data_version = str(flows["data_version"].iloc[0])
    cap = approach_capacity(flows, args.network, args.capacity)
    args.output.mkdir(parents=True, exist_ok=True)

    nodes = node_table(flows, cap, G_GREEN, data_version)
    rows = [evaluate(nodes, G_GREEN, "chinh", args.n_boot, args.seed)]
    for g in G_GRID:
        rows.append(evaluate(node_table(flows, cap, g, data_version), g, "do_nhay_g", args.n_boot, args.seed))

    nodes.round(6).to_parquet(args.output / "nodes.parquet", index=False)
    result = pd.DataFrame(rows, columns=EVAL_COLUMNS)
    num = ["g", "nguong_Y", "gia_tri", "ci95_thap", "ci95_cao"]
    result[num] = result[num].astype(float).round(6)
    result.to_csv(args.output / "danh_gia_m3.csv", index=False, encoding="utf-8")
    main = rows[0]
    return 0, (f"f8_m3 ok: {len(nodes)} nodes, {int(nodes['co_den'].sum())} signalised, "
               f"{main['n_nut_qua_tai']} overloaded, {main['n_co_chai_an']} hidden; {main['ket_luan']}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m assets.f8_m3", description="F8 M3 in Paris")
    p.add_argument("--flows", type=Path, required=True, help="paris_node_flows.parquet")
    p.add_argument("--network", type=Path, required=True, help="N0 directory (data/network)")
    p.add_argument("--capacity", type=Path, required=True, help="capacity_table.csv")
    p.add_argument("--output", type=Path, required=True)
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
