import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from tools.company import look_up_company


def text(words):
    return SimpleNamespace(type="text", text=words)


def search(content):
    return SimpleNamespace(type="web_search_tool_result", content=content)


FOUND = search([SimpleNamespace(url="https://acme.example")])
FAILED = search(SimpleNamespace(error_code="unavailable"))


class CompanyTest(unittest.TestCase):
    def look_up(self, *blocks):
        claude = Mock()
        claude.messages.create.return_value = SimpleNamespace(stop_reason="end_turn", content=blocks)
        with patch("tools.company.client", claude):
            return json.loads(look_up_company("Acme"))

    def test_only_the_answer_after_the_search_is_kept(self):
        result = self.look_up(text("Let me search."), FOUND, text("Sells maps to hikers."))
        self.assertEqual(result, {"company_summary": "Sells maps to hikers."})

    def test_an_answer_from_memory_is_refused(self):
        self.assertIn("error", self.look_up(text("Sells maps to hikers.")))
        self.assertIn("error", self.look_up(FAILED, text("Sells maps to hikers.")))

    def test_an_unknown_company_has_no_summary(self):
        self.assertIn("error", self.look_up(FOUND, text("UNKNOWN")))
