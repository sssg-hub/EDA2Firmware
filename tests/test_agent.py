import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from embedded_ai_assistant.agent import Agent, Tool
from embedded_ai_assistant.providers import OpenAICompatibleClient


class FakeClient:
    model = "fake-model"

    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def complete(self, messages, tools):
        self.requests.append((list(messages), tools))
        return self.responses.pop(0)


class AgentTests(unittest.TestCase):
    def test_agent_runs_tool_and_returns_final_answer(self):
        client = FakeClient([
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [{
                    "id": "call-1",
                    "type": "function",
                    "function": {"name": "sum_values", "arguments": "{\"a\":2,\"b\":3}"},
                }],
            },
            {"role": "assistant", "content": "结果是 5。"},
        ])
        tool = Tool(
            name="sum_values",
            description="Add two numbers.",
            parameters={"type": "object", "properties": {"a": {"type": "number"}, "b": {"type": "number"}}},
            execute=lambda args: {"sum": args["a"] + args["b"]},
        )
        with tempfile.TemporaryDirectory() as directory:
            agent = Agent(client, [tool], Path(directory))
            answer = agent.run("算 2+3", "你是助手")
            records = list(Path(directory).glob("*.jsonl"))
            self.assertEqual(len(records), 1)
            contents = records[0].read_text(encoding="utf-8")

        self.assertEqual(answer, "结果是 5。")
        self.assertEqual(len(client.requests), 2)
        self.assertEqual(len(client.requests[0][0]), 2)
        self.assertEqual(client.requests[1][0][-1]["tool_call_id"], "call-1")
        self.assertIn('"event": "tool_finished"', contents)
        self.assertIn('"sum": 5', contents)

    def test_agent_turns_tool_error_into_observation(self):
        client = FakeClient([
            {"tool_calls": [{"id": "c1", "function": {"name": "broken", "arguments": "{}"}}]},
            {"content": "工具执行失败，我已记录原因。"},
        ])
        tool = Tool("broken", "Fail for test.", {"type": "object", "properties": {}}, lambda _args: (_ for _ in ()).throw(ValueError("expected")))
        with tempfile.TemporaryDirectory() as directory:
            agent = Agent(client, [tool], Path(directory))
            answer = agent.run("执行", "系统")
        self.assertIn("已记录", answer)
        self.assertIn('"ok": false', client.requests[1][0][-1]["content"])

    @patch("urllib.request.urlopen")
    def test_model_client_sends_openai_compatible_tool_schema(self, urlopen):
        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self):
                return b'{"choices":[{"message":{"content":"ok"}}]}'

        urlopen.return_value = Response()
        client = OpenAICompatibleClient("test-key", "https://example.test/v1", "test-model")
        tool = Tool("ping", "Ping.", {"type": "object", "properties": {}}, lambda _args: {})
        response = client.complete([{"role": "user", "content": "ping"}], [tool])
        request = urlopen.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(response["content"], "ok")
        self.assertEqual(payload["tools"][0]["function"]["name"], "ping")
        self.assertEqual(request.full_url, "https://example.test/v1/chat/completions")


if __name__ == "__main__":
    unittest.main()

