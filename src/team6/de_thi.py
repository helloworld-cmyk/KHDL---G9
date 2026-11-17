"""Chống nhìn trộm thành phố đề thi cuối (luật cứng 3 trong CLAUDE.md).

Tên thành phố CHỈ được đọc từ `PREREG.md` (dòng "- Tên: `<TEN>`" trong mục 1),
không ghi cứng ở bất kỳ chỗ nào khác trong code. Mọi script từ Bước 2 trở đi
gọi `loai_thanh_pho_de_thi(df)` NGAY SAU KHI ĐỌC dữ liệu.
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PREREG = ROOT / "PREREG.md"

_MAU_TEN = re.compile(r"^\s*-\s*Tên:\s*`([^`]+)`\s*$", re.MULTILINE)


def ten_thanh_pho_de_thi(prereg: Path | str = PREREG) -> str:
    """Đọc tên thành phố đề thi từ PREREG.md. Lỗi nếu thiếu file, thiếu dòng, hay còn chỗ trống mẫu."""
    p = Path(prereg)
    if not p.exists():
        raise FileNotFoundError(f"Không thấy {p}. Phải khóa PREREG (Bước 2) trước khi đọc dữ liệu.")
    tim = _MAU_TEN.findall(p.read_text(encoding="utf-8"))
    if len(tim) != 1:
        raise ValueError(f"{p} phải có đúng 1 dòng '- Tên: `<thành phố>`', thấy {len(tim)}.")
    ten = tim[0].strip()
    if not ten or ten.startswith("<"):
        raise ValueError(f"Tên thành phố đề thi trong {p} còn là chỗ trống mẫu: {ten!r}.")
    return ten


def loai_thanh_pho_de_thi(df: pd.DataFrame, cot: str = "city",
                          prereg: Path | str = PREREG) -> pd.DataFrame:
    """Trả về bản sao `df` đã bỏ MỌI dòng của thành phố đề thi (so khớp không phân biệt hoa/thường, bỏ khoảng trắng)."""
    if cot not in df.columns:
        raise KeyError(f"Không có cột {cot!r} để lọc thành phố đề thi.")
    ten = ten_thanh_pho_de_thi(prereg).casefold()
    giu = df[cot].astype("string").str.strip().str.casefold() != ten
    giu = giu.fillna(True)  # city rỗng không phải thành phố đề thi
    return df.loc[giu.to_numpy()].copy()


def sql_loai_thanh_pho_de_thi(cot: str = "city", prereg: Path | str = PREREG) -> str:
    """Điều kiện SQL (DuckDB) tương đương, dùng trong WHERE ngay khi đọc parquet."""
    ten = ten_thanh_pho_de_thi(prereg).replace("'", "''")
    return f"(lower(trim({cot})) <> lower('{ten}') OR {cot} IS NULL)"
