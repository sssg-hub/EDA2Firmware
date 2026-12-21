import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from embedded_ai_assistant.agent import Agent
from embedded_ai_assistant.board_task import BoardTask
from embedded_ai_assistant.providers import OfflinePolicy, OpenAICompatibleClient

BOARDS = ROOT / "examples" / "board_ir"
BASE = BOARDS / "minimal_esp32_i2c_uart.json"


class BoardTaskTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output = Path(tmp.name)
        self.header = self.output / "board_pins.h"

    def offline(self, board=BASE, generate=True):
        task = BoardTask(board, self.output, generate)
        agent = Agent(OfflinePolicy(), task.tools(), self.output)
        with patch("urllib.request.urlopen", side_effect=AssertionError("unexpected network")):
            answer = agent.run("检查", "系统")
        events = [json.loads(line) for line in agent.log_path.read_text(encoding="utf-8").splitlines()]
        return task.status(), [e["tool"] for e in events if "tool" in e], answer

    def test_generate_from_baseline(self):
        status, tools, _ = self.offline()
        self.assertEqual(status, "passed")
        self.assertEqual(tools, ["validate_board_ir", "generate_pin_header", "probe_local_environment"])
        self.assertIn("#define BOARD_I2C_SDA 21", self.header.read_text())

    def test_revision_changes_only_sda(self):
        self.offline()
        original = self.header.read_text().splitlines()[2:]
        self.header.unlink()
        self.offline(BOARDS / "revision_b.json")
        updated = self.header.read_text().splitlines()[2:]
        self.assertEqual(updated, [line.replace("SDA 21", "SDA 25") for line in original])

    def test_block_and_trace(self):
        status, tools, answer = self.offline(BOARDS / "conflict.json")
        self.assertEqual(status, "blocked")
        self.assertEqual(tools, ["validate_board_ir", "trace_conflict"])
        for ref in ("U1:GPIO21", "D1:A", "U2:SDA"):
            self.assertIn(ref, answer)
        self.assertFalse(self.header.exists())

    def test_check_only(self):
        status, tools, _ = self.offline(generate=False)
        self.assertEqual(status, "passed")
        self.assertEqual(tools, ["validate_board_ir"])
        self.assertFalse(self.header.exists())

    def test_repeated_generation_is_idempotent_and_no_overwrite(self):
        task = BoardTask(BASE, self.output, True)
        task.validate({})
        self.assertTrue(task.write_header({})["ok"])
        self.assertTrue(task.write_header({})["ok"])
        original = self.header.read_bytes()
        other = BoardTask(BOARDS / "revision_b.json", self.output, True)
        other.validate({})
        with self.assertRaises(FileExistsError):
            other.write_header({})
        self.assertEqual(original, self.header.read_bytes())

    @patch("urllib.request.urlopen")
    def test_premature_model_success_is_incomplete(self, urlopen):
        urlopen.return_value.__enter__.return_value.read.return_value = (
            b'{"choices":[{"message":{"content":"done"}}]}'
        )
        task = BoardTask(BASE, self.output, True)
        client = OpenAICompatibleClient("test", "https://example.test/v1", "mock")
        Agent(client, task.tools(), self.output).run("生成", "测试")
        self.assertEqual(task.status(), "incomplete")
        self.assertFalse(self.header.exists())

    def test_no_validation_no_write_and_no_false_success(self):
        task = BoardTask(BASE, self.output, True)
        self.assertFalse(task.write_header({})["ok"])
        self.assertEqual(task.status(), "incomplete")
        self.assertFalse(self.header.exists())
        task.validate({})
        self.assertEqual(task.status(), "incomplete")

    def test_refuses_extra_fields_or_unknown_conflict(self):
        task = BoardTask(BASE, self.output, True)
        tools = {tool.name: tool for tool in task.tools()}
        for invalid in ("null", "[]", "{", '{"path":"other.json"}'):
            self.assertFalse(tools["validate_board_ir"].invoke(invalid)["ok"])
        self.assertIsNone(task.check)
        for invalid in ("{}", '{"endpoint":1}', '{"endpoint":"U1:GPIO2"}'):
            self.assertFalse(tools["trace_conflict"].invoke(invalid)["ok"])

    def test_invalid_boards(self):
        path = self.output / "bad.json"
        for a, b in (("GPIO21", "GPIO34"), ("I2C_SDA", "I2C_SCL"), ("SCL", "XXX"),
                     ("ESP32-WROOM-32", "other"), ('"ref": "D1"', '"ref": "U3"')):
            with self.subTest(change=b):
                path.write_text(BASE.read_text().replace(a, b), encoding="utf-8")
                self.assertEqual(self.offline(path)[0], "blocked")
                self.assertFalse(self.header.exists())

    def test_limit_logged(self):
        task = BoardTask(BASE, self.output, True)
        agent = Agent(OfflinePolicy(), task.tools(), self.output, max_steps=1)
        with self.assertRaisesRegex(RuntimeError, "步数上限"):
            agent.run("test", "system")
        last = json.loads(agent.log_path.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(last["status"], "step_limit")
        self.assertFalse(self.header.exists())

    @patch("urllib.request.urlopen")
    def test_mock_provider_observes_tool_results_and_cannot_override_failure(self, urlopen):
        responses = iter([
            {"tool_calls": [{"id": "first", "type": "function", "function": {
                "name": "validate_board_ir", "arguments": "{}"}}]},
            {"tool_calls": [{"id": "second", "type": "function", "function": {
                "name": "generate_pin_header", "arguments": "{}"}}]},
            {"content": "生成成功"},
        ])

        def read():
            return json.dumps({"choices": [{"message": next(responses)}]}).encode()

        urlopen.return_value.__enter__.return_value.read.side_effect = read
        task = BoardTask(BOARDS / "conflict.json", self.output, True)
        client = OpenAICompatibleClient("example-test-key", "https://example.test/v1", "mock")
        agent = Agent(client, task.tools(), self.output)
        agent.run("生成", "测试")
        messages = json.loads(urlopen.call_args.args[0].data)["messages"]
        self.assertEqual(messages[-1]["tool_call_id"], "second")
        self.assertFalse(json.loads(messages[-1]["content"])["ok"])
        self.assertNotIn("example-test-key", agent.log_path.read_text(encoding="utf-8"))
        self.assertEqual(task.status(), "blocked")
        self.assertFalse(self.header.exists())
