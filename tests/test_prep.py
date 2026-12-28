import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from tools import prep


def reply(text, *urls):
    citations = [SimpleNamespace(url=url) for url in urls]
    return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=text, citations=citations)])


class PrepTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("tools.prep.PREP_DIR", self.folder))

    def test_only_the_call_without_web_search_gets_private_text(self):
        claude = Mock()
        claude.messages.create.side_effect = [reply("Sells maps.", "https://acme.example/about"), reply("Hello")]
        with patch("tools.prep.client", claude), patch("tools.prep.read_resume", return_value="SECRET RESUME"), patch("tools.prep.read_stories", return_value="SECRET STORY"), patch("tools.prep.read_about_me", return_value="SECRET ABOUT"):
            prep.create_prep_doc("Acme", what_i_know="SECRET NOTE")
        research, writing = [call.kwargs for call in claude.messages.create.call_args_list]
        self.assertIn("tools", research)
        self.assertNotIn("SECRET", str(research["messages"]))
        self.assertNotIn("tools", writing)
        self.assertIn("SECRET RESUME", str(writing["messages"]))
        self.assertIn("https://acme.example/about", str(writing["messages"]))

    def test_links_that_are_not_in_the_sources_are_removed(self):
        document = "Real (https://acme.example/a). Made up (https://acme.example/b)."
        cleaned = prep.remove_unknown_links(document, "Seen at https://acme.example/a.")
        self.assertIn("https://acme.example/a)", cleaned)
        self.assertNotIn("https://acme.example/b", cleaned)

    def test_an_earlier_document_is_never_replaced(self):
        first = prep.save_document("Acme", "with my notes")
        second = prep.save_document("Acme", "new")
        self.assertNotEqual(first, second)
        self.assertEqual(first.read_text(), "with my notes")

    def test_a_company_name_cannot_choose_the_folder(self):
        self.assertEqual(prep.save_document("../../etc/Acme, Inc.", "text").parent, self.folder)
