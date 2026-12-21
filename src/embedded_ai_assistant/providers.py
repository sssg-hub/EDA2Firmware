"""Online chat completions adapter and reproducible offline board policy."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from .agent import Tool


class OpenAICompatibleClient:
    def __init__(self, api_key: str, base_url: str, model: str, timeout: float = 90.0):
        if not all(x.strip() for x in (api_key, base_url, model)):
            raise ValueError("在线模式需设置 EMBEDDED_AI_API_KEY、EMBEDDED_AI_BASE_URL 和 EMBEDDED_AI_MODEL")
        url = urlsplit(base_url)
        if url.scheme != "https" or not url.hostname or url.username or url.query or url.fragment:
            raise ValueError("请使用模型服务的 HTTPS 基础地址")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    @classmethod
    def from_environment(cls):
        return cls(*(os.getenv("EMBEDDED_AI_" + k, "") for k in ("API_KEY", "BASE_URL", "MODEL")))

    def complete(self, messages: list[dict], tools: list[Tool]) -> dict:
        payload = {
            "model": self.model, "messages": messages, "stream": False,
            "tools": [tool.model_definition() for tool in tools], "tool_choice": "auto",
        }
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        request.add_unredirected_header("Authorization", f"Bearer {self.api_key}")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                choice = json.loads(response.read())["choices"][0]
                message = choice["message"]
                if not isinstance(message, dict) or choice.get("finish_reason") in ("length", "content_filter"):
                    raise ValueError
                return message
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"模型 API 返回 HTTP {exc.code}") from exc
        except OSError as exc:
            raise RuntimeError("模型连接失败或超时") from exc
        except (KeyError, ValueError, IndexError, TypeError) as exc:
            raise RuntimeError("模型响应格式错误或输出被截断") from exc


class OfflinePolicy:
    """Exercise the same tool protocol without a model, network or credentials."""

    model = "offline-rules-v1"

    def complete(self, messages: list[dict], tools: list[Tool]) -> dict:
        def call(name, **args):
            return {"role": "assistant", "tool_calls": [{
                "type": "function", "id": f"call-{len(messages)}",
                "function": {"name": name, "arguments": json.dumps(args)},
            }]}

        if messages[-1]["role"] == "user":
            return call("validate_board_ir")
        observation = json.loads(messages[-1]["content"])
        last = messages[-2]["tool_calls"][0]["function"]["name"]
        if not observation["ok"]:
            conflicts = observation.get("result", {}).get("conflicts", [])
            if last == "validate_board_ir" and conflicts:
                return call("trace_conflict", endpoint=conflicts[0]["endpoint"])
            return {"content": "检查未通过，已停止。请核对原理图与网络连接。"}
        if last == "trace_conflict":
            links = [c["net"] + "  " + " ↔ ".join(c["ends"])
                     for c in observation["result"]["connections"]]
            return {"content": "首处冲突涉及以下连接\n" + "\n".join(links)
                    + "\n请核对原理图并重新导出，已阻止生成。"}
        if last == "validate_board_ir":
            if any(t.name == "generate_pin_header" for t in tools):
                return call("generate_pin_header")
            return {"content": "已完成板级检查。"}
        if last == "generate_pin_header":
            return call("probe_local_environment")
        missing = [k for k, found in observation["result"]["commands"].items() if not found]
        return {"content": "已生成引脚头文件。" + (
            "当前 PATH 未发现 " + "、".join(missing) if missing else "已找到构建命令，尚未编译。"
        )}
