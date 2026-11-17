"""Bước 1 — Chạy notebook dữ liệu thật, ghi thời gian + lỗi từng TN.

    python src/buoc_01_chay.py --mau 0.1     # chạy thử 10% số máy
    python src/buoc_01_chay.py --mau 1.0     # chạy toàn bộ
"""
from __future__ import annotations

import argparse
import os
import re
import time
from datetime import datetime
from pathlib import Path

import nbformat
import pandas as pd
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]
NB = ROOT / "notebooks" / "thi_nghiem_DU_LIEU_THAT.ipynb"


def tn_cua_o(nb):
    """Gắn mỗi ô code với TN gần nhất phía trên (theo tiêu đề markdown)."""
    tn, out = "setup", []
    for c in nb.cells:
        if c.cell_type == "markdown":
            m = re.search(r"^#+\s*(?:TN\s*([0-9.]+)|PHẦN\s*(\d+))", c.source, re.M)
            if m:
                tn = f"TN {m.group(1)}" if m.group(1) else f"Phần {m.group(2)}"
        elif c.cell_type == "code":
            out.append(tn)
    return out


def main(mau: float):
    os.environ["TEAM6_MAU"] = str(mau)
    ten = "mau_10" if mau < 1 else "toan_bo"
    out = ROOT / "outputs" / "buoc_01" / ten
    out.mkdir(parents=True, exist_ok=True)
    nb = nbformat.read(NB, as_version=4)
    t0 = time.time()
    NotebookClient(nb, timeout=None, allow_errors=True, kernel_name="python3",
                   resources={"metadata": {"path": str(NB.parent)}}).execute()
    tong = time.time() - t0
    nbformat.write(nb, out / f"thi_nghiem_{ten}.ipynb")

    rows = []
    for k, (c, tn) in enumerate(zip([c for c in nb.cells if c.cell_type == "code"], tn_cua_o(nb))):
        ex = c.metadata.get("execution", {})
        a, b = ex.get("iopub.execute_input"), ex.get("shell.execute_reply")
        giay = (datetime.fromisoformat(b.replace("Z", "+00:00")) - datetime.fromisoformat(a.replace("Z", "+00:00"))
                ).total_seconds() if a and b else None
        err = next((o for o in c.outputs if o.output_type == "error"), None)
        loi_in = [ln for o in c.outputs if o.output_type == "stream" for ln in o.text.splitlines() if ln.startswith("LỖI")]
        rows.append(dict(o=k, tn=tn, giay=giay,
                         loi=f"{err.ename}: {err.evalue}" if err else ("; ".join(loi_in) or "")))
    t = pd.DataFrame(rows)
    t.to_csv(out / "thoi_gian_tung_o.csv", index=False, encoding="utf-8")
    nhom = t.assign(team=t.tn.str.extract(r"(\d)")[0].fillna("0")).groupby("team").agg(
        giay=("giay", "sum"), n_o=("o", "size"), n_o_loi=("loi", lambda s: (s != "").sum()))
    nhom.to_csv(out / "thoi_gian_theo_team.csv", encoding="utf-8")
    print(f"Tổng {tong:.0f}s")
    print(nhom.round(1).to_string())
    print(t[t.loi != ""].to_string())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mau", type=float, default=0.1)
    main(ap.parse_args().mau)
