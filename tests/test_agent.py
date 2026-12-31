import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import agent
from tools.registry import TOOL_FUNCTIONS, TOOLS, WRITE_TOOLS


def tool_call(name, **tool_input):
    return SimpleNamespace(type="tool_use", id="1", name=name, input=tool_input)


class AgentTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.log_file = Path(self.enterContext(tempfile.TemporaryDirectory())) / "agent.jsonl"
        self.enterContext(patch("log.LOG_FILE", self.log_file))

    def run_tool_and_answer(self, name, answer):
        function = Mock(return_value="done")
        with patch.dict(TOOL_FUNCTIONS, {name: function}), patch("agent.application_name"), patch("builtins.input", return_value=answer) as asked:
            result = agent.run_tool(tool_call(name, id=1))
        return function, asked, result

    def test_every_tool_has_a_function(self):
        self.assertEqual({tool["name"] for tool in TOOLS}, set(TOOL_FUNCTIONS))

    def test_the_write_tools_need_approval(self):
        self.assertEqual(WRITE_TOOLS, {"add_application", "update_application", "add_note", "save_story"})

    def test_a_change_only_runs_after_y(self):
        for name in WRITE_TOOLS:
            for answer in ("n", "", "sure"):
                with self.subTest(name=name, answer=answer):
                    function, _, result = self.run_tool_and_answer(name, answer)
                    function.assert_not_called()
                    self.assertTrue(result["is_error"])
            with self.subTest(name=name, answer="y"):
                function, _, _ = self.run_tool_and_answer(name, "y")
                function.assert_called_once()

    def test_approval_names_the_application(self):
        for name, field in (("update_application", "id"), ("add_note", "application_id")):
            for found, shown in (("Acme, Engineer", "for: Acme, Engineer"), (None, "for: no application has id 7")):
                screen = io.StringIO()
                with self.subTest(name=name, found=found), patch("agent.application_name", return_value=found) as lookup, \
                        patch("builtins.input", return_value="n"), contextlib.redirect_stdout(screen):
                    agent.approved(tool_call(name, **{field: 7}))
                    lookup.assert_called_once_with(7)
                    self.assertIn(shown, screen.getvalue())

    def test_reading_does_not_ask(self):
        function, asked, _ = self.run_tool_and_answer("run_sql", "n")
        function.assert_called_once()
        asked.assert_not_called()

    def test_unknown_tool_is_an_error(self):
        self.assertTrue(agent.run_tool(tool_call("delete_everything"))["is_error"])

    def run_turn(self, tool):
        fake_claude = Mock()
        fake_claude.messages.create.return_value = SimpleNamespace(
            stop_reason="tool_use", content=[tool_call("read_definitions")], usage=Mock(to_dict=lambda: {"output_tokens": 5})
        )
        with patch("agent.client", fake_claude), patch.dict(TOOL_FUNCTIONS, read_definitions=tool):
            agent.run_turn([{"role": "user", "content": "hi"}])
        return fake_claude

    def logged(self):
        return [json.loads(line) for line in self.log_file.read_text().splitlines()]

    def test_a_turn_stops_after_ten_rounds(self):
        fake_claude = self.run_turn(Mock(return_value="done"))
        self.assertEqual(fake_claude.messages.create.call_count, 10)
        self.assertEqual([line["event"] for line in self.logged()], ["question", *["claude", "tool"] * 10, "stopped"])

    def test_the_log_keeps_a_whole_tool_result(self):
        self.run_turn(Mock(return_value="long " * 1000))
        self.assertEqual(self.logged()[2]["result"], "long " * 1000)

    def test_the_log_shows_what_was_running_when_it_crashed(self):
        with self.assertRaises(KeyboardInterrupt):
            self.run_turn(Mock(side_effect=KeyboardInterrupt))
        self.assertEqual(self.logged()[-1]["tools"], [{"name": "read_definitions", "input": {}}])
