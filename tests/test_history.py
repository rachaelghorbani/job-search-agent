import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from evals import history


class HistoryTest(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("evals.history.HISTORY_FILE", folder / "history.jsonl"))

    def test_a_case_is_compared_with_the_last_run_that_had_it(self):
        history.save({"adds": 3, "updates": 5}, 5, "model", "aaa")
        history.save({"adds": 5}, 5, "model", "bbb")
        saved = history.load()
        self.assertIn("same as 5/5", history.compare("adds", 5, 5, saved))
        self.assertIn("down from 5/5", history.compare("updates", 2, 5, saved))
        self.assertIn("aaa", history.compare("updates", 2, 5, saved))
        self.assertEqual(history.compare("new case", 5, 5, saved), "first saved score")

    def test_different_numbers_of_runs_can_be_compared(self):
        history.save({"adds": 1}, 1, "model", "aaa")
        self.assertIn("same as", history.compare("adds", 10, 10, history.load()))
        self.assertIn("down from", history.compare("adds", 9, 10, history.load()))
