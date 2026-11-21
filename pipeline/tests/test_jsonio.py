"""Test cho `pipeline.utils.jsonio` (đọc JSON an toàn, dòng cuối có nội dung).

Chạy: python -m unittest discover -s pipeline/tests -v
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pipeline.utils.jsonio import last_line, read_json  # noqa: E402


class ReadJsonTests(unittest.TestCase):
    def test_reads_valid_object(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "doc.json"
            path.write_text('{"no_new_data": true, "release": 3}', encoding="utf-8")
            self.assertEqual(read_json(path), {"no_new_data": True, "release": 3})

    def test_reads_valid_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "list.json"
            path.write_text("[1, 2, 3]", encoding="utf-8")
            self.assertEqual(read_json(path), [1, 2, 3])

    def test_missing_file_is_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(read_json(Path(tmp) / "missing.json"))

    def test_broken_json_is_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.json"
            path.write_text("{not json", encoding="utf-8")
            self.assertIsNone(read_json(path))

    def test_empty_file_is_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "empty.json"
            path.write_text("", encoding="utf-8")
            self.assertIsNone(read_json(path))

    def test_directory_is_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(read_json(Path(tmp)))


class LastLineTests(unittest.TestCase):
    def test_picks_last_non_empty_line(self):
        self.assertEqual(last_line("first\nsecond\n\n"), "second")

    def test_strips_surrounding_whitespace(self):
        self.assertEqual(last_line("a\n   lý do bỏ qua   \n"), "lý do bỏ qua")

    def test_empty_text_is_none(self):
        self.assertIsNone(last_line(""))

    def test_whitespace_only_is_none(self):
        self.assertIsNone(last_line("  \n\t\n"))

    def test_single_line(self):
        self.assertEqual(last_line("done"), "done")


if __name__ == "__main__":
    unittest.main()
