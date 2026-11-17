"""Bước 10: bản đồ phần dư (y − pred, log10) trên thành phố đề thi. Chỉ đọc du_doan_may.csv.

Dùng: python src/buoc_10_ban_do.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from team6.du_lieu import ROOT  # noqa: E402

OUT = ROOT / "outputs" / "buoc_10"
XANH, XAM, DO = "#2a78d6", "#f0efec", "#e34948"   # phân kỳ: xanh ↔ xám trung tính ↔ đỏ
NEN, CHU, CHU_PHU = "#fcfcfb", "#2b2b29", "#6b6b66"


def main() -> None:
    d = pd.read_csv(OUT / "du_doan_may.csv")
    e = d.phan_du.to_numpy()
    m = float(np.ceil(np.nanquantile(np.abs(e), 0.98) * 10) / 10)   # thang đối xứng quanh 0
    cmap = LinearSegmentedColormap.from_list("phan_ky", [XANH, XAM, DO])
    fig, ax = plt.subplots(figsize=(8, 8), facecolor=NEN)
    ax.set_facecolor(NEN)
    thu_tu = np.argsort(np.abs(e))          # điểm lệch nhiều vẽ sau cùng (nằm trên)
    sc = ax.scatter(d.lon.to_numpy()[thu_tu], d.lat.to_numpy()[thu_tu], c=e[thu_tu], cmap=cmap,
                    norm=TwoSlopeNorm(0, -m, m), s=28, linewidths=0.6, edgecolors=NEN)
    ax.set_aspect(1 / np.cos(np.deg2rad(d.lat.mean())))
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(colors=CHU_PHU, labelsize=8, length=0)
    ax.set_xlabel("kinh độ", color=CHU_PHU, fontsize=9)
    ax.set_ylabel("vĩ độ", color=CHU_PHU, fontsize=9)
    cb = fig.colorbar(sc, ax=ax, shrink=0.6, pad=0.02, extend="both")
    cb.outline.set_visible(False)
    cb.ax.tick_params(colors=CHU_PHU, labelsize=8, length=0)
    cb.set_label("phần dư log10 (thật − dự đoán)", color=CHU_PHU, fontsize=9)
    ax.set_title(f"Phần dư từng máy đếm – đề thi ({len(d)} máy)\n"
                 "đỏ = xe thật NHIỀU hơn dự đoán (đoán thiếu) · xanh = xe thật ÍT hơn (đoán thừa)\n"
                 f"+0,3 ≈ thật gấp 2 lần dự đoán; thang cắt ở ±{m:.1f}",
                 color=CHU, fontsize=10, loc="left")
    (OUT / "fig").mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / "fig" / "phan_du_ban_do.png", dpi=150, bbox_inches="tight", facecolor=NEN)
    print(f"đã lưu fig/phan_du_ban_do.png; {len(d)} máy; thang ±{m}")


if __name__ == "__main__":
    main()
