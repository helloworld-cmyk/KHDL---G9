"""Đọc dữ liệu thật (chỉ đọc) cho Team 6."""
from __future__ import annotations

from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "harmonized_traffic_data"
CLEAN = DATA_DIR / "traffic_clean.parquet"

# Định nghĩa nhãn AADT theo README dữ liệu (mục "Nhãn AADT cho mô hình")
LABEL_SQL = ("ml_label_ok AND metric_type = 'AADT' "
             "AND (months_covered IS NULL OR months_covered >= 9)")


def ket_noi() -> duckdb.DuckDBPyConnection:
    """Kết nối DuckDB trong RAM, có view `clean` trỏ vào parquet (không nạp hết)."""
    con = duckdb.connect()
    con.execute(f"CREATE VIEW clean AS SELECT * FROM read_parquet('{CLEAN.as_posix()}')")
    return con
