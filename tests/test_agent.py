import contextlib
import io
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import agent
from tools.registry import TOOL_FUNCTIONS, TOOLS, WRITE_TOOLS


def tool_call(name, **tool_input):
    return SimpleNamespace(type="tool_use", id="1", name=name, input=tool_input)


class AgentTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def run_tool_and_answer(self, name, answer):
        function = Mock(return_value="done")
        with patch.dict(TOOL_FUNCTIONS, {name: function}), patch("builtins.input", return_value=answer) as asked:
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

    def test_reading_does_not_ask(self):
        function, asked, _ = self.run_tool_and_answer("run_sql", "n")
        function.assert_called_once()
        asked.assert_not_called()

    def test_unknown_tool_is_an_error(self):
        self.assertTrue(agent.run_tool(tool_call("delete_everything"))["is_error"])

    def test_a_turn_stops_after_ten_rounds(self):
        fake_claude = Mock()
        fake_claude.messages.create.return_value = SimpleNamespace(
            stop_reason="tool_use", content=[tool_call("read_definitions")]
        )
        with patch("agent.client", fake_claude):
            agent.run_turn([{"role": "user", "content": "hi"}])
        self.assertEqual(fake_claude.messages.create.call_count, 10)
