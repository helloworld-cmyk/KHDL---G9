"""Bước 2: correlogram phần dư (sau median theo osm_type) cho mọi thành phố train có >= 100 máy.

Luật chọn cỡ ô đã khóa TRƯỚC khi chạy (PREREG.md mục 2):
  trung vị r qua thành phố theo từng khoảng; cỡ ô = mép dưới của khoảng đầu tiên có trung vị <= 0,02;
  cỡ ô cuối = max(5 km, giá trị đó).
Cách tính giống TN 5.2 (Bước 1): mỗi máy–chiều một phiếu = median value qua các năm.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from team6.de_thi import loai_thanh_pho_de_thi, sql_loai_thanh_pho_de_thi  # noqa: E402
from team6.du_lieu import LABEL_SQL, ROOT, ket_noi  # noqa: E402

SEED = 42
KHOANG = [(0, 0.3), (0.3, 1), (1, 2), (2, 5), (5, 10), (10, 20)]
NGUONG_R = 0.02
O_TOI_THIEU = 5.0
MIN_MAY_TP = 100
OUT = ROOT / "outputs" / "buoc_02"


def doc_phieu() -> pd.DataFrame:
    con = ket_noi()
    q = f"""SELECT city, location_id, direction, osm_type, lon, lat, value
            FROM clean WHERE {LABEL_SQL} AND {sql_loai_thanh_pho_de_thi()}"""
    lab = loai_thanh_pho_de_thi(con.execute(q).df())  # lọc lần 2 bằng hàm dùng chung
    phieu = (lab.groupby(["city", "location_id", "direction"], dropna=False)
             .agg(osm_type=("osm_type", "first"), lon=("lon", "first"), lat=("lat", "first"),
                  value=("value", "median")).reset_index())
    phieu = phieu[phieu.osm_type.notna() & (phieu.value > 0) & phieu.lon.notna() & phieu.lat.notna()]
    phieu["log10v"] = np.log10(phieu.value)
    return phieu


def correlogram_1_tp(S: pd.DataFrame) -> list[dict]:
    lat0 = np.radians(S.lat.mean())
    x = ((S.lon - S.lon.mean()) * 111.32 * np.cos(lat0)).to_numpy()
    y = ((S.lat - S.lat.mean()) * 111.32).to_numpy()
    resid = (S.log10v - S.groupby("osm_type").log10v.transform("median")).to_numpy()
    z = resid - resid.mean()
    var = z.var()
    tong = np.zeros(len(KHOANG)); dem = np.zeros(len(KHOANG), dtype=np.int64)
    may = [set() for _ in KHOANG]
    for i in range(len(z) - 1):  # từng hàng của tam giác trên, đỡ tốn RAM
        d = np.hypot(x[i + 1:] - x[i], y[i + 1:] - y[i])
        p = z[i] * z[i + 1:] / var
        for k, (lo, hi) in enumerate(KHOANG):
            m = (d > lo) & (d <= hi)
            c = int(m.sum())
            if c:
                tong[k] += p[m].sum(); dem[k] += c
                if len(may[k]) < 10:
                    may[k].add(i); may[k].update((np.nonzero(m)[0][:10] + i + 1).tolist())
    rows = []
    for k, (lo, hi) in enumerate(KHOANG):
        rows.append({"khoang_km": f"{lo}-{hi}", "lo": lo, "hi": hi,
                     "r": tong[k] / dem[k] if dem[k] else np.nan, "n_cap": int(dem[k]),
                     "it_may_khong_dang_tin": len(may[k]) < 10})
    return rows


def main() -> None:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True); (OUT / "fig").mkdir(exist_ok=True)
    phieu = doc_phieu()
    n_may = phieu.groupby("city").size()
    tps = sorted(n_may[n_may >= MIN_MAY_TP].index)
    rows = []
    for tp in tps:
        for r in correlogram_1_tp(phieu[phieu.city == tp]):
            rows.append({"city": tp, "n_phieu": int(n_may[tp]), **r})
        print(f"{tp}: {n_may[tp]} phiếu, {time.time() - t0:.0f}s", flush=True)
    bang = pd.DataFrame(rows)
    bang.to_csv(OUT / "correlogram_theo_tp.csv", index=False)

    tv = (bang.groupby(["lo", "hi", "khoang_km"], sort=True)
          .agg(trung_vi_r=("r", "median"), q25=("r", lambda s: s.quantile(.25)),
               q75=("r", lambda s: s.quantile(.75)), n_tp=("r", "count")).reset_index())
    tv.to_csv(OUT / "correlogram_trung_vi.csv", index=False)

    dat = tv[tv.trung_vi_r <= NGUONG_R]
    o_luat = float(dat.lo.iloc[0]) if len(dat) else float("nan")
    o_cuoi = max(O_TOI_THIEU, o_luat) if not np.isnan(o_luat) else float("nan")
    kq = {"n_thanh_pho": len(tps), "thanh_pho": tps, "nguong_r": NGUONG_R,
          "o_theo_luat_km": o_luat, "o_cuoi_km": o_cuoi,
          "ghi_chu": "nan = không khoảng nào đạt ngưỡng → DỪNG, hỏi người dùng",
          "thoi_gian_s": round(time.time() - t0, 1)}
    (OUT / "ket_qua_o.json").write_text(json.dumps(kq, ensure_ascii=False, indent=2), encoding="utf-8")

    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8, 5))
    xs = np.arange(len(KHOANG))
    for tp, g in bang.groupby("city"):
        ax.plot(xs, g.r.to_numpy(), color="0.75", lw=1)
    ax.plot(xs, tv.trung_vi_r, color="C0", lw=3, marker="o", label="trung vị qua thành phố")
    ax.axhline(NGUONG_R, color="C3", ls="--", label=f"ngưỡng {NGUONG_R}")
    ax.axhline(0, color="k", lw=.5)
    ax.set_xticks(xs, [f"{lo}–{hi}" for lo, hi in KHOANG]); ax.set_xlabel("khoảng cách (km)")
    ax.set_ylabel("tương quan phần dư"); ax.set_title(f"Correlogram {len(tps)} thành phố train (xám) — Bước 2")
    ax.legend(); fig.tight_layout(); fig.savefig(OUT / "fig" / "correlogram.png", dpi=120)
    print(tv.to_string()); print(kq)


if __name__ == "__main__":
    main()
