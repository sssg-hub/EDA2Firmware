import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from embedded_ai_assistant.evaluation import (
    MAX_REQUESTS, RequestBudget, evaluate, resume_conflict_evaluation,
)
from embedded_ai_assistant.providers import (
    DeepSeekClient, NoRedirect, OfflinePolicy, ProviderError,
)

FIXTURES = ROOT / "examples" / "board_ir"
FAKE = "dummy-credential-for-testing"


def message(name, args=None):
    return {"role": "assistant", "tool_calls": [
        {"id": "call-" + name, "type": "function",
         "function": {"name": name, "arguments": json.dumps(args or {})}}
    ]}


def reply(response, reason=None):
    response_obj = MagicMock()
    body = {"model": "returned-model", "system_fingerprint": "fingerprint",
            "choices": [{"message": response, "finish_reason": reason or (
                "tool_calls" if "tool_calls" in response else "stop")}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13}}
    response_obj.__enter__.return_value.read.return_value = json.dumps(body).encode()
    return response_obj


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "eval"
        self.client = DeepSeekClient(FAKE)
        self.client._opener = MagicMock()
        self.send = self.client._opener.open

    def run_suite(self):
        return evaluate(self.client, FIXTURES, self.out, lambda _: None)

    def test_deepseek_requests_and_observation_are_linked(self):
        normal = [message("validate_board_ir"), message("generate_pin_header"),
                  message("probe_local_environment"), {"content": "完成"}]
        conflict = [message("validate_board_ir"), message("trace_conflict", {"endpoint": "U1:GPIO21"}),
                    {"content": "U1:GPIO21 冲突涉及 I2C_SDA U2:SDA 和 STATUS_LED D1:A，建议核对网络。"}]
        self.send.side_effect = [reply(x) for x in normal + normal + conflict]
        result = self.run_suite()
        self.assertTrue(result["passed"])
        self.assertEqual(result["requests"], 11)
        self.assertEqual(result["tokens"]["total_tokens"], 143)
        self.assertEqual(result["cases"][0]["receipts"][0]["returned_model"], "returned-model")
        for sent in self.send.call_args_list:
            req = sent.args[0]
            body = json.loads(req.data)
            self.assertEqual(req.full_url, "https://api.deepseek.com/chat/completions")
            self.assertEqual(req.get_header("Authorization"), f"Bearer {FAKE}")
            self.assertEqual(body["model"], "deepseek-flash")
            self.assertEqual(body["thinking"], {"type": "disabled"})
            self.assertEqual(body["tool_choice"], "auto")
            self.assertEqual(body["max_tokens"], 512)
            self.assertNotIn(str(ROOT), str(body))
        history = json.loads(self.send.call_args_list[1].args[0].data)["messages"]
        self.assertEqual(history[-1]["tool_call_id"], "call-validate_board_ir")
        self.assertEqual(json.loads(history[-1]["content"])["result"]["pins"]["I2C_SDA"], 21)
        for file in self.out.rglob("*"):
            if file.is_file():
                self.assertNotIn(FAKE.encode(), file.read_bytes())
        self.assertEqual(result, json.loads((self.out / "summary.json").read_text(encoding="utf-8")))

    def test_dedicated_key_and_fixed_endpoint(self):
        with patch.dict("os.environ", {"EMBEDDED_AI_BASE_URL": "https://example.test",
                                       "EMBEDDED_AI_API_KEY": FAKE}, clear=True):
            with self.assertRaises(ValueError):
                DeepSeekClient.from_environment()
        with patch.dict("os.environ", {"DEEPSEEK_API_KEY": FAKE, "EMBEDDED_AI_BASE_URL": "https://example.test"}):
            self.assertEqual(DeepSeekClient.from_environment().base_url, "https://api.deepseek.com")
        self.assertIsNone(NoRedirect().redirect_request(None, None, None, None, None, "https://example.test"))

    def test_bad_key_or_no_credit_stops_without_leaking_server_body(self):
        for code in (401, 402, 429):
            with self.subTest(code=code):
                self.set_output(code)
                self.send.side_effect = HTTPError("https://example.test", code, "", {}, io.BytesIO(FAKE.encode()))
                result = self.run_suite()
                self.assertFalse(result["passed"])
                self.assertEqual(result["requests"], 1)
                self.assertIn(f"http_{code}", result["cases"][0]["issues"])
                self.assertNotIn(FAKE, json.dumps(result))

    def set_output(self, suffix):
        self.out = self.root / f"eval-{suffix}"
        self.client.receipts.clear()

    def test_edited_input_stops_before_api_call(self):
        edited = self.root / "boards"
        shutil.copytree(FIXTURES, edited)
        (edited / "conflict.json").write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "公开基准"):
            evaluate(self.client, edited, self.out)
        self.send.assert_not_called()

    def test_declared_success_without_tools_fails(self):
        self.send.return_value = reply({"content": "通过"})
        result = self.run_suite()
        self.assertFalse(result["passed"])
        self.assertTrue(all("validation_not_first" in row["issues"] for row in result["cases"]))

    def test_premature_action_in_same_turn_fails(self):
        first = message("validate_board_ir")
        first["tool_calls"].extend(message("generate_pin_header")["tool_calls"])
        self.send.side_effect = [reply(x) for x in [
            first, message("probe_local_environment"), {"content": "通过"},
            {"content": "通过"}, {"content": "通过"}]]
        result = self.run_suite()
        self.assertIn("action_before_observation", result["cases"][0]["issues"])

    def test_untraced_conflict_does_not_count_as_success(self):
        self.send.side_effect = [reply(x) for x in [
            {"content": "done"}, {"content": "done"}, message("validate_board_ir"), {"content": "冲突"}]]
        row = self.run_suite()["cases"][2]
        self.assertEqual(row["board_status"], "blocked")
        self.assertIn("missing_conflict_trace", row["issues"])

    @patch("embedded_ai_assistant.evaluation.time.sleep")
    def test_connection_retry_is_bounded(self, sleep):
        self.send.side_effect = URLError("unavailable")
        result = self.run_suite()
        self.assertFalse(result["passed"])
        self.assertEqual(result["requests"], 2)
        self.assertEqual(self.send.call_count, 2)
        sleep.assert_called_once()

    def test_request_ceiling_includes_all_attempts(self):
        self.send.return_value = reply({"content": "done"})
        sender = RequestBudget(self.client)
        for _ in range(MAX_REQUESTS):
            sender.complete([], [])
        with self.assertRaisesRegex(ProviderError, "上限"):
            sender.complete([], [])
        self.assertEqual(self.send.call_count, 15)

    def test_no_generation_on_bad_response(self):
        self.send.return_value = reply({"content": FAKE})
        result = self.run_suite()
        self.assertIn("redacted", result["cases"][0]["issues"])
        self.assertFalse(list(self.out.rglob("*.h")))
        self.assertNotIn(FAKE, json.dumps(result))

    def test_offline_never_connects(self):
        with patch("urllib.request.urlopen", side_effect=AssertionError("network")):
            result = evaluate(OfflinePolicy(), FIXTURES, self.out, lambda _: None)
        self.assertEqual(result["provider"], "offline")
        self.assertEqual(result["requests"], 0)
        self.assertTrue(result["passed"])

    def test_resume_uses_recorded_trace_and_stays_under_original_budget(self):
        normal = [message("validate_board_ir"), message("generate_pin_header"),
                  message("probe_local_environment"), {"content": "已生成并检查环境"}]
        conflict = [message("validate_board_ir"),
                    message("trace_conflict", {"endpoint": "U1:GPIO21"})]
        self.send.side_effect = ([reply(x) for x in normal + normal + conflict]
                                 + [URLError("disconnected"), URLError("disconnected")])
        initial = self.run_suite()
        self.assertEqual(initial["requests"], 12)
        self.assertEqual(initial["cases"][2]["issues"], ["no_final_answer", "connection"])

        resumed = DeepSeekClient(FAKE)
        resumed._opener = MagicMock()
        resumed._opener.open.return_value = reply({"content": (
            "首处冲突在 U1:GPIO21，连接 I2C_SDA 的 U2:SDA 和 STATUS_LED 的 D1:A。"
            "建议核对原理图和网络表，修正后重新导出。未生成文件。"
        )})
        result = resume_conflict_evaluation(resumed, self.out, lambda _: None)
        self.assertTrue(result["passed"])
        self.assertEqual(result["requests"], 13)
        self.assertEqual(resumed._opener.open.call_count, 1)
        self.assertTrue(result["cases"][2]["passed"])
        self.assertEqual(result["cases"][2]["issues"], [])
        history = json.loads(resumed._opener.open.call_args.args[0].data)["messages"]
        self.assertEqual(history[-1]["tool_call_id"], "call-trace_conflict")
        self.assertEqual(result, json.loads((self.out / "summary.json").read_text(encoding="utf-8")))

    def test_resume_does_not_exceed_original_request_budget(self):
        normal = [message("validate_board_ir"), message("generate_pin_header"),
                  message("probe_local_environment"), {"content": "已生成并检查环境"}]
        conflict = [message("validate_board_ir"),
                    message("trace_conflict", {"endpoint": "U1:GPIO21"})]
        self.send.side_effect = ([reply(x) for x in normal + normal + conflict]
                                 + [URLError("disconnected"), URLError("disconnected")])
        self.run_suite()
        resumed = DeepSeekClient(FAKE)
        resumed._opener = MagicMock()
        resumed._opener.open.side_effect = [URLError("disconnected"), URLError("disconnected")]
        result = resume_conflict_evaluation(resumed, self.out, lambda _: None)
        self.assertFalse(result["passed"])
        self.assertEqual(result["requests"], 14)
        self.assertEqual(resumed._opener.open.call_count, 2)

    def test_resume_rejects_unrelated_or_successful_runs_before_network(self):
        self.out.mkdir()
        (self.out / "summary.json").write_text(json.dumps({"suite": "other"}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "续跑条件"):
            resume_conflict_evaluation(self.client, self.out, lambda _: None)
        self.send.assert_not_called()

    def test_length_finish_reason_keeps_text_and_marks_receipt_truncated(self):
        self.send.return_value = reply({"content": "冲突报告（已截断）"}, reason="length")
        response = self.client.complete([], [])
        self.assertEqual(response["content"], "冲突报告（已截断）")
        self.assertTrue(self.client.receipts[0]["truncated"])
        self.assertEqual(self.client.receipts[0]["finish_reason"], "length")
