"""Lightweight OpenDocument Spreadsheet (.ods) parser using Python stdlib only."""

from __future__ import annotations

import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

OFFICE_NS = "urn:oasis:names:tc:opendocument:xmlns:office:1.0"
TABLE_NS = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"

TABLE_TAG = f"{{{TABLE_NS}}}table"
TABLE_NAME_ATTR = f"{{{TABLE_NS}}}name"
ROW_TAG = f"{{{TABLE_NS}}}table-row"
ROW_REPEAT_ATTR = f"{{{TABLE_NS}}}number-rows-repeated"
CELL_TAG = f"{{{TABLE_NS}}}table-cell"
COVERED_TAG = f"{{{TABLE_NS}}}covered-table-cell"
COL_REPEAT_ATTR = f"{{{TABLE_NS}}}number-columns-repeated"
VALUE_TYPE_ATTR = f"{{{OFFICE_NS}}}value-type"
VALUE_ATTR = f"{{{OFFICE_NS}}}value"


def _cell_text(cell: ET.Element) -> str:
    """Return exact numeric string for float/percentage cells, else stripped text."""
    vtype = cell.attrib.get(VALUE_TYPE_ATTR)
    raw_val = cell.attrib.get(VALUE_ATTR)
    if vtype in ("float", "percentage", "currency") and raw_val is not None:
        return raw_val
    return "".join(cell.itertext()).strip()


def read_ods_sheets(
    path: Path,
    sheet_names: set[str] | None = None,
    max_cols: int = 256,
) -> dict[str, list[list[str]]]:
    """Read sheets from an .ods archive as lists of trimmed row string lists.

    Trailing empty column/row repeats (ODS frequently pads up to 16,384 cols
    or 1,048,576 rows) are skipped so large tables parse quickly in memory.
    """
    out: dict[str, list[list[str]]] = {}
    with zipfile.ZipFile(path) as zf:
        with zf.open("content.xml") as handle:
            root = ET.parse(handle).getroot()

    for table in root.findall(f".//{TABLE_TAG}"):
        name = table.attrib.get(TABLE_NAME_ATTR, "")
        if sheet_names is not None and name not in sheet_names:
            continue
        rows: list[list[str]] = []
        for row_el in table.findall(ROW_TAG):
            row_repeat = int(row_el.attrib.get(ROW_REPEAT_ATTR, "1"))
            vals: list[str] = []
            for cell in row_el:
                if cell.tag not in (CELL_TAG, COVERED_TAG):
                    continue
                col_repeat = int(cell.attrib.get(COL_REPEAT_ATTR, "1"))
                txt = _cell_text(cell) if cell.tag == CELL_TAG else ""
                if not txt:
                    # Skip absurd trailing empty-cell padding while preserving inner blanks
                    if len(vals) + col_repeat > max_cols:
                        break
                    vals.extend([""] * col_repeat)
                else:
                    vals.extend([txt] * min(col_repeat, max_cols - len(vals)))
                if len(vals) >= max_cols:
                    break
            while vals and vals[-1] == "":
                vals.pop()
            if not vals:
                continue
            # Cap row repeats on non-empty rows to avoid pathological padding
            for _ in range(min(row_repeat, 1000)):
                rows.append(list(vals))
        out[name] = rows
    return out
