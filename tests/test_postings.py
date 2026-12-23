import json
import unittest
from unittest.mock import patch

from tools.postings import DATA_DIR, posting_path, save_posting


class PostingsTest(unittest.TestCase):
    def test_saved_posting_is_found(self):
        self.assertIsNotNone(posting_path("lumen-labs.md"))

    def test_files_outside_the_folder_are_refused(self):
        self.assertTrue((DATA_DIR / "definitions.md").is_file())
        self.assertIsNone(posting_path("../definitions.md"))
        self.assertIsNone(posting_path(str(DATA_DIR / "definitions.md")))

    def test_save_refuses_a_name_that_is_a_path(self):
        with patch("tools.postings.fetch_page_text") as fetch:
            result = json.loads(save_posting("https://93.184.216.34", "../resume"))
        self.assertIn("name must be", result["error"])
        fetch.assert_not_called()
