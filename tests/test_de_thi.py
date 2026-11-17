"""Test hàm loại thành phố đề thi (luật cứng 3). Dùng PREREG giả trong tmp_path, không đọc dữ liệu thật."""
import duckdb
import pandas as pd
import pytest

from team6.de_thi import (loai_thanh_pho_de_thi, sql_loai_thanh_pho_de_thi,
                          ten_thanh_pho_de_thi)


def _prereg(tmp_path, dong_ten="- Tên: `Thanhpho X`"):
    p = tmp_path / "PREREG.md"
    p.write_text(f"# PREREG\n\n## 1. Thành phố đề thi cuối\n{dong_ten}\n- Lý do: test\n", encoding="utf-8")
    return p


def test_doc_ten(tmp_path):
    assert ten_thanh_pho_de_thi(_prereg(tmp_path)) == "Thanhpho X"


def test_loai_het_dong_ke_ca_hoa_thuong_va_khoang_trang(tmp_path):
    p = _prereg(tmp_path)
    df = pd.DataFrame({"city": ["Thanhpho X", "thanhpho x ", "A", None, "B"], "v": range(5)})
    out = loai_thanh_pho_de_thi(df, prereg=p)
    assert list(out.v) == [2, 3, 4]
    assert "thanhpho x" not in out.city.dropna().str.strip().str.casefold().tolist()
    assert len(df) == 5  # không sửa df gốc


def test_sql_khop_pandas(tmp_path):
    p = _prereg(tmp_path)
    df = pd.DataFrame({"city": ["Thanhpho X", "A", "THANHPHO X", None]})
    con = duckdb.connect()
    con.register("t", df)
    n = con.execute(f"SELECT count(*) FROM t WHERE {sql_loai_thanh_pho_de_thi(prereg=p)}").fetchone()[0]
    assert n == len(loai_thanh_pho_de_thi(df, prereg=p)) == 2


def test_thieu_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        ten_thanh_pho_de_thi(tmp_path / "khong_co.md")


@pytest.mark.parametrize("dong", ["- Tên: `<TEN_THANH_PHO>`", "- Tên: chưa có", ""])
def test_cho_trong_mau_hoac_thieu_dong(tmp_path, dong):
    with pytest.raises(ValueError):
        ten_thanh_pho_de_thi(_prereg(tmp_path, dong))


def test_hai_dong_ten_bao_loi(tmp_path):
    with pytest.raises(ValueError):
        ten_thanh_pho_de_thi(_prereg(tmp_path, "- Tên: `A`\n- Tên: `B`"))


def test_thieu_cot(tmp_path):
    with pytest.raises(KeyError):
        loai_thanh_pho_de_thi(pd.DataFrame({"x": [1]}), prereg=_prereg(tmp_path))
