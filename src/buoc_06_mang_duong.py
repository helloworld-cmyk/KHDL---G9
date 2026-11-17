"""Bước 6: tải mạng đường + betweenness + mật độ đường cho từng thành phố train.

Dùng: python src/buoc_06_mang_duong.py Rennes [Paris ...]   (hoặc "tat_ca")
Đầu ra: outputs/buoc_06/mang_duong/<tp>.parquet + <tp>.json. Đồ thị cache ở outputs/buoc_06/cache/ (không commit).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from team6 import mang_duong  # noqa: E402
from team6.de_thi import loai_thanh_pho_de_thi  # noqa: E402
from team6.du_lieu import ROOT  # noqa: E402

OUT = ROOT / "outputs" / "buoc_06" / "mang_duong"


def main(ds: list[str]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    may = loai_thanh_pho_de_thi(pd.read_parquet(ROOT / "outputs" / "buoc_03" / "nhan.parquet",
                                                columns=["city", "country", "location_id", "osmid", "lon", "lat"]))
    if ds == ["tat_ca"]:
        ds = may.city.value_counts(ascending=True).index.tolist()  # nhỏ trước
    for c in ds:
        if (OUT / f"{c.lower()}.parquet").exists():
            print(f"[{c}] đã có, bỏ qua"); continue
        m = may[may.city == c]
        out, meta = mang_duong.chay_thanh_pho(c, m, m.country.iloc[0])
        out.to_parquet(OUT / f"{c.lower()}.parquet", index=False)
        (OUT / f"{c.lower()}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        print(json.dumps(meta, ensure_ascii=False, default=str), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
