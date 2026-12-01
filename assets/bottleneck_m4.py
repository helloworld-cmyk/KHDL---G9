"""F8 M4: đánh giá V/C với nhãn tắc thật ở Paris, Madrid (PREREG_F8 mục 7 và Sửa đổi 30/11).

Đọc M1 (``vc_stations.parquet`` của ``assets.bottleneck``), nhãn tắc (``nhan_tac.parquet``,
KH-3.1), F5 (``station_review.parquet``) và N0. Ghi ``danh_gia.csv`` và ``do_nhay.csv``.

    python -m assets.bottleneck_m4 --vc <dir>/vc_stations.parquet \
        --labels outputs/bottleneck/nhan_tac.parquet \
        --review <dir>/station_review.parquet --network data/network \
        --output outputs/bottleneck

Thiếu nhãn hoặc M1 thì thoát mã 10 và ghi lý do (như các bước khác của pipeline).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd
from scipy import stats

SEED = 42
N_BOOT = 10_000
K_FRACTIONS = (0.10, 0.20)
BETWEENNESS_K = 200
G_GREEN = 0.45
MAIN_YEAR = {"Paris": 2023, "Madrid": 2023}
EXTRA_YEARS = {"Madrid": (2022, 2024, 2025)}
TOP_N_STABILITY = 20
RANKINGS = ("vc", "aadt", "aadt_per_lane", "betweenness_per_capacity", "random")


# ---------------------------------------------------------------- sample

def build_sample(vc: pd.DataFrame, labels: pd.DataFrame, review: pd.DataFrame | None,
                 city: str, year: int) -> tuple[pd.DataFrame, dict]:
    """Một dòng mỗi trạm: có nhãn chính, ghép được cạnh, có ``vc_doan``, qua lọc F5."""
    v = vc[(vc["city"] == city) & (vc["year"] == year) & (vc["metric_type"] == "AADT")].copy()
    v["location_id"] = v["location_id"].astype(str)
    lab = labels[(labels["city"] == city) & (labels["year"] == year)].copy()
    lab["location_id"] = lab["location_id"].astype(str)
    lab = lab[lab["nhan_chinh"].notna()]
    info = {"n_m1": len(v), "n_nhan": len(lab)}

    df = v.merge(lab[["location_id", "nhan_chinh", "nhan_phu"]], on="location_id", how="inner")
    info["n_ghep_nhan"] = len(df)
    df = df[df["edge_id"].notna() & np.isfinite(df["vc_doan"].astype(float))]
    info["n_co_vc"] = len(df)
    if review is not None:
        r = review[(review["city"] == city) & (review["year"] == year)
                   & (review["metric_type"] == "AADT")].copy()
        r["location_id"] = r["location_id"].astype(str)
        bad = set(r.loc[r["muc_tin_cay"] == "khong_nen_dung", "location_id"])
        df = df[~df["location_id"].isin(bad)]
    info["n_mau"] = len(df)
    if df["location_id"].duplicated().any():
        raise ValueError(f"{city} {year}: trùng location_id trong mẫu M4")
    df["nhan_chinh"] = df["nhan_chinh"].astype(bool)
    df["aadt"] = df["peak_vph"] / df["k"]
    return df.reset_index(drop=True), info


def vc_score(df: pd.DataFrame, k_shift: float = 0.0, s_scale: float = 1.0,
             green: float = G_GREEN) -> pd.Series:
    """V/C xếp hạng (1): ``vc_co_den`` nếu có đèn, ngược lại ``vc_doan``; tính lại theo K, s, g."""
    peak = (df["k"] + k_shift) * df["aadt"]
    cap = df["capacity_vph"] * s_scale
    doan = peak / cap
    return pd.Series(np.where(df["co_den"], peak / (green * cap), doan), index=df.index)


# ------------------------------------------------------------ betweenness

def edge_betweenness(edges: pd.DataFrame, k: int = BETWEENNESS_K, seed: int = SEED) -> dict:
    """Betweenness cạnh như gd1 Team 4: lấy mẫu k nguồn, seed, trọng số độ dài, gộp cạnh song song."""
    g = nx.DiGraph()
    e = edges.sort_values("length_m")
    for u, v, length in zip(e["u"], e["v"], e["length_m"]):
        if u == v or g.has_edge(u, v):
            continue  # giữ cạnh ngắn nhất (đã sort), bỏ vòng tự thân
        g.add_edge(u, v, length=float(length))
    k = min(k, g.number_of_nodes())
    return nx.edge_betweenness_centrality(g, k=k, seed=seed, weight="length")


def attach_betweenness(df: pd.DataFrame, edges: pd.DataFrame, bc: dict) -> pd.DataFrame:
    uv = edges.set_index("edge_id")[["u", "v"]]
    pairs = uv.reindex(df["edge_id"])
    df = df.copy()
    df["betweenness"] = [bc.get((u, v), 0.0) for u, v in zip(pairs["u"], pairs["v"])]
    return df


def ranking_scores(df: pd.DataFrame, rng: np.random.Generator) -> dict[str, np.ndarray]:
    return {
        "vc": vc_score(df).to_numpy(float),
        "aadt": df["aadt"].to_numpy(float),
        "aadt_per_lane": (df["aadt"] / df["lanes_used"]).to_numpy(float),
        "betweenness_per_capacity": (df["betweenness"] / df["capacity_vph"]).to_numpy(float),
        "random": rng.permutation(len(df)).astype(float),
    }


# ------------------------------------------------------------- precision

def order_desc(score: np.ndarray, tiebreak: np.ndarray) -> np.ndarray:
    """Chỉ số xếp giảm dần theo điểm, hòa thì theo ``tiebreak`` tăng dần. NaN xuống cuối."""
    s = np.where(np.isfinite(score), score, -np.inf)
    return np.lexsort((tiebreak, -s))


def k_of(n: int, frac: float) -> int:
    return max(1, int(round(frac * n)))


def precision_at_k(score: np.ndarray, label: np.ndarray, tiebreak: np.ndarray, frac: float) -> float:
    k = k_of(len(score), frac)
    top = order_desc(score, tiebreak)[:k]
    return float(label[top].mean())


def bootstrap_diff(s_vc: np.ndarray, s_aadt: np.ndarray, label: np.ndarray, tiebreak: np.ndarray,
                   frac: float, n_boot: int = N_BOOT, seed: int = SEED) -> np.ndarray:
    """Hiệu precision@k(V/C) − precision@k(AADT), lấy mẫu lại trạm có hoàn lại."""
    rng = np.random.default_rng(seed)
    n = len(label)
    out = np.empty(n_boot)
    pos = np.arange(n, dtype=float)  # hòa trong mẫu lại: theo vị trí mẫu, ổn định
    for b in range(n_boot):
        idx = rng.integers(0, n, n)
        tb = tiebreak[idx] * n + pos  # giữ thứ tự location_id, phân biệt bản lặp
        out[b] = (precision_at_k(s_vc[idx], label[idx], tb, frac)
                  - precision_at_k(s_aadt[idx], label[idx], tb, frac))
    return out


# ------------------------------------------------------------- stability

def stability(df: pd.DataFrame, tiebreak: np.ndarray) -> list[dict]:
    base = vc_score(df).to_numpy(float)
    top = order_desc(base, tiebreak)[:TOP_N_STABILITY]
    variants = [("K", "-0.02", {"k_shift": -0.02}), ("K", "+0.02", {"k_shift": 0.02}),
                ("s", "x0.85", {"s_scale": 0.85}), ("s", "x1.15", {"s_scale": 1.15}),
                ("g", "0.35", {"green": 0.35}), ("g", "0.55", {"green": 0.55})]
    rows = []
    for tham_so, muc, kw in variants:
        new = vc_score(df, **kw).to_numpy(float)
        rank_new = np.empty(len(new), dtype=int)
        rank_new[order_desc(new, tiebreak)] = np.arange(1, len(new) + 1)
        r_new = rank_new[top]
        rho = stats.spearmanr(np.arange(1, len(top) + 1), r_new).statistic
        rows.append({"tham_so": tham_so, "muc": muc, "spearman_top20": float(rho),
                     "so_giu_trong_top20": int((r_new <= TOP_N_STABILITY).sum())})
    return rows


# ------------------------------------------------------------------ main

def evaluate_city_year(df: pd.DataFrame, city: str, year: int, vai_tro: str,
                       data_version: str, n_boot: int = N_BOOT) -> list[dict]:
    rng = np.random.default_rng(SEED)
    scores = ranking_scores(df, rng)
    label = df["nhan_chinh"].to_numpy(bool)
    tiebreak = df["location_id"].rank(method="first").to_numpy(float)
    n, base_rate = len(df), float(label.mean())
    rows = []
    for frac in K_FRACTIONS:
        k = k_of(n, frac)
        for name in RANKINGS:
            rows.append({"thanh_pho": city, "nam": year, "vai_tro": vai_tro, "nhan": "chinh",
                         "xep_hang": name, "k_frac": frac, "k": k, "n_tram": n,
                         "n_hay_tac": int(label.sum()), "ty_le_nen": base_rate,
                         "thuoc_do": "precision_at_k",
                         "gia_tri": precision_at_k(scores[name], label, tiebreak, frac),
                         "ci95_thap": np.nan, "ci95_cao": np.nan, "data_version": data_version})
        diff = (precision_at_k(scores["vc"], label, tiebreak, frac)
                - precision_at_k(scores["aadt"], label, tiebreak, frac))
        boot = bootstrap_diff(scores["vc"], scores["aadt"], label, tiebreak, frac, n_boot=n_boot)
        lo, hi = np.percentile(boot, [2.5, 97.5])
        rows.append({"thanh_pho": city, "nam": year, "vai_tro": vai_tro, "nhan": "chinh",
                     "xep_hang": "vc_tru_aadt", "k_frac": frac, "k": k, "n_tram": n,
                     "n_hay_tac": int(label.sum()), "ty_le_nen": base_rate,
                     "thuoc_do": "hieu_precision_at_k", "gia_tri": diff,
                     "ci95_thap": float(lo), "ci95_cao": float(hi), "data_version": data_version})
        sub = df["nhan_phu"].notna().to_numpy()
        if city == "Madrid" and sub.sum() > 0:
            lab2 = df.loc[sub, "nhan_phu"].astype(bool).to_numpy()
            for name in RANKINGS:
                rows.append({"thanh_pho": city, "nam": year, "vai_tro": vai_tro, "nhan": "phu_carga60",
                             "xep_hang": name, "k_frac": frac, "k": k_of(int(sub.sum()), frac),
                             "n_tram": int(sub.sum()), "n_hay_tac": int(lab2.sum()),
                             "ty_le_nen": float(lab2.mean()), "thuoc_do": "precision_at_k",
                             "gia_tri": precision_at_k(scores[name][sub], lab2, tiebreak[sub], frac),
                             "ci95_thap": np.nan, "ci95_cao": np.nan, "data_version": data_version})
    return rows


def decide(rows: pd.DataFrame) -> str:
    """Luật "có ích" (mục 7): cả hai thành phố, cả hai k, hiệu > 0 và CI 95% không chứa 0."""
    d = rows[(rows["vai_tro"] == "chinh") & (rows["thuoc_do"] == "hieu_precision_at_k")]
    need = {(c, f) for c in MAIN_YEAR for f in K_FRACTIONS}
    have = set(zip(d["thanh_pho"], d["k_frac"]))
    if need - have:
        return "khong_du_du_lieu"
    ok = (d["gia_tri"] > 0) & (d["ci95_thap"] > 0)
    return "co_ich" if bool(ok.all()) else "khong_dat"


def run(vc_path: Path, labels_path: Path, review_path: Path | None, network_dir: Path,
        output: Path, n_boot: int = N_BOOT) -> int:
    for p in (vc_path, labels_path):
        if not p.exists():
            print(f"skipped: thiếu {p}")
            return 10
    vc = pd.read_parquet(vc_path)
    labels = pd.read_parquet(labels_path)
    review = pd.read_parquet(review_path) if review_path is not None else None
    data_version = str(vc["data_version"].iloc[0])
    lab_dv = set(labels["data_version"].astype(str))
    if lab_dv != {data_version}:
        raise ValueError(f"data_version lệch: M1 {data_version}, nhãn {lab_dv}")

    rows, stab, mau = [], [], []
    for city, main_year in MAIN_YEAR.items():
        edges = pd.read_parquet(network_dir / f"{city.lower()}_edges.parquet",
                                columns=["edge_id", "u", "v", "length_m"])
        bc = edge_betweenness(edges)
        for year in (main_year, *EXTRA_YEARS.get(city, ())):
            vai_tro = "chinh" if year == main_year else "do_nhay_nam"
            df, info = build_sample(vc, labels, review, city, year)
            df = attach_betweenness(df, edges, bc)
            mau.append({"thanh_pho": city, "nam": year, "vai_tro": vai_tro, **info})
            rows += evaluate_city_year(df, city, year, vai_tro, data_version, n_boot=n_boot)
            if vai_tro == "chinh":
                tb = df["location_id"].rank(method="first").to_numpy(float)
                for r in stability(df, tb):
                    stab.append({"chuc_nang": "F8", "thanh_pho": city, "nam": year, "buoc": "M4", **r,
                                 "data_version": data_version})

    out = pd.DataFrame(rows)
    ket_luan = decide(out)
    out.insert(0, "buoc", "M4")
    out.insert(0, "chuc_nang", "F8")
    out["ket_luan"] = np.where((out["vai_tro"] == "chinh") & (out["nhan"] == "chinh")
                               & (out["thuoc_do"] == "hieu_precision_at_k"), ket_luan, "")
    output.mkdir(parents=True, exist_ok=True)
    out.to_csv(output / "danh_gia.csv", index=False, float_format="%.6f")
    pd.DataFrame(stab).to_csv(output / "do_nhay.csv", index=False, float_format="%.6f")
    pd.DataFrame(mau).to_csv(output / "m4_mau.csv", index=False)
    print(f"F8 M4: ket_luan={ket_luan}; data_version={data_version}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--vc", type=Path, required=True, help="vc_stations.parquet (M1) có Paris, Madrid")
    p.add_argument("--labels", type=Path, required=True, help="nhan_tac.parquet (KH-3.1)")
    p.add_argument("--review", type=Path, default=None, help="station_review.parquet (F5)")
    p.add_argument("--network", type=Path, required=True, help="thư mục N0")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--n-boot", type=int, default=N_BOOT)
    a = p.parse_args(argv)
    return run(a.vc, a.labels, a.review, a.network, a.output, n_boot=a.n_boot)


if __name__ == "__main__":
    sys.exit(main())
