"""Online chat completions adapter and reproducible offline board policy."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from .agent import Tool

DEEPSEEK_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-flash"


class ProviderError(RuntimeError):
    """Report a stable category without exposing request headers or server bodies."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class OpenAICompatibleClient:
    def __init__(self, api_key: str, base_url: str, model: str, timeout: float = 90.0):
        if not all(x.strip() for x in (api_key, base_url, model)):
            raise ValueError("在线模式需设置 EMBEDDED_AI_API_KEY、EMBEDDED_AI_BASE_URL 和 EMBEDDED_AI_MODEL")
        url = urlsplit(base_url)
        if (url.scheme != "https" or not url.hostname or url.username is not None
                or url.query or url.fragment or any(c.isspace() for c in base_url)):
            raise ValueError("请使用模型服务的 HTTPS 基础地址")
        if not api_key.isascii() or not api_key.isprintable() or any(c.isspace() for c in api_key):
            raise ValueError("密钥格式不正确，检查是否复制了空格或换行")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.receipts = []

    @classmethod
    def from_environment(cls):
        return cls(*(os.getenv("EMBEDDED_AI_" + k, "") for k in ("API_KEY", "BASE_URL", "MODEL")))

    def _options(self) -> dict:
        return {}

    def _open(self, request):
        return urllib.request.urlopen(request, timeout=self.timeout)

    def complete(self, messages: list[dict], tools: list[Tool]) -> dict:
        payload = {
            "model": self.model, "messages": messages, "stream": False,
            "tools": [tool.model_definition() for tool in tools], "tool_choice": "auto",
            **self._options(),
        }
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        request.add_unredirected_header("Authorization", f"Bearer {self.api_key}")
        receipt = {"status": "failed"}
        self.receipts.append(receipt)
        started = time.monotonic()
        try:
            with self._open(request) as response:
                body = json.loads(response.read())
                if self.api_key in json.dumps(body, ensure_ascii=False) and len(self.api_key) >= 12:
                    raise ProviderError("redacted", "服务返回敏感内容，已停止记录")
                choice = body["choices"][0]
                message = choice["message"]
                usage = body.get("usage")
                finish_reason = choice.get("finish_reason")
                receipt.update({
                    "status": "received", "returned_model": body.get("model"),
                    "system_fingerprint": body.get("system_fingerprint"),
                    "finish_reason": finish_reason,
                    "usage": {k: v for k, v in usage.items() if type(v) is int and v >= 0}
                    if isinstance(usage, dict) else {},
                })
                if (not isinstance(message, dict) or message.get("role", "assistant") != "assistant"
                        or finish_reason not in (None, "stop", "tool_calls", "length")):
                    raise ValueError
                if finish_reason == "length":
                    receipt["truncated"] = True
                return message
        except urllib.error.HTTPError as exc:
            receipt["http_status"] = exc.code
            receipt["error_code"] = f"http_{exc.code}"
            hint = {401: "请核对密钥", 402: "请检查可用余额", 429: "请求受到限流"}.get(
                exc.code, "请检查服务状态或请求格式"
            )
            raise ProviderError(f"http_{exc.code}", f"模型 API 返回 HTTP {exc.code}，{hint}") from None
        except OSError:
            receipt["error_code"] = "connection"
            raise ProviderError("connection", "模型连接失败或超时") from None
        except (KeyError, ValueError, IndexError, TypeError) as exc:
            receipt["error_code"] = "invalid_response"
            raise ProviderError("invalid_response", "模型响应格式错误或输出被截断") from exc
        finally:
            receipt["elapsed_ms"] = round((time.monotonic() - started) * 1000)


class DeepSeekClient(OpenAICompatibleClient):
    """Fixed official endpoint. Never reuse this key with another compatible endpoint."""

    def __init__(self, api_key: str):
        if not api_key.strip():
            raise ValueError("请设置 DEEPSEEK_API_KEY 或使用 --ask-key 在本机输入")
        super().__init__(api_key.strip(), DEEPSEEK_URL, DEEPSEEK_MODEL)
        self._opener = urllib.request.build_opener(NoRedirect())

    @classmethod
    def from_environment(cls):
        return cls(os.getenv("DEEPSEEK_API_KEY", ""))

    def _open(self, request):
        return self._opener.open(request, timeout=self.timeout)

    def _options(self) -> dict:
        return {"thinking": {"type": "disabled"}, "temperature": 0, "max_tokens": 512}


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
            if any(t.name == "generate_espidf_project" for t in tools):
                return call("generate_espidf_project")
            if any(t.name == "generate_pin_header" for t in tools):
                return call("generate_pin_header")
            return {"content": "已完成板级检查。"}
        if last in ("generate_pin_header", "generate_espidf_project"):
            return call("probe_local_environment")
        missing = [k for k, found in observation["result"]["commands"].items() if not found]
        artifact = "ESP-IDF 工程" if any(t.name == "generate_espidf_project" for t in tools) else "引脚头文件"
        return {"content": f"已生成{artifact}。" + (
            "当前 PATH 未发现 " + "、".join(missing) if missing else "已找到构建命令，尚未编译。"
        )}
