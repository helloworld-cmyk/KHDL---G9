import tempfile
import unittest
from pathlib import Path

from traffic_crawl.crawler import acquire_lock


class CrawlerLockTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lock_file = Path(self.tmp.name) / 'crawler.lock'

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_held_lock_refuses_a_second_crawler(self):
        held = acquire_lock(self.lock_file)
        try:
            with self.assertRaisesRegex(ValueError, 'Another crawler holds'):
                acquire_lock(self.lock_file)
        finally:
            held.close()
        acquire_lock(self.lock_file).close()

    def test_a_lock_file_left_by_a_stopped_crawler_does_not_block(self):
        self.lock_file.write_text('occupied', encoding='utf-8')
        acquire_lock(self.lock_file).close()


if __name__ == '__main__':
    unittest.main()
