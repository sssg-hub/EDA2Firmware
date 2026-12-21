"""Bounded tool-calling loop. The caller supplies the policy and allowed tools."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Protocol


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict
    execute: Callable[[dict], dict]

    def model_definition(self) -> dict:
        return {"type": "function", "function": {
            "name": self.name, "description": self.description, "parameters": self.parameters,
        }}

    def invoke(self, raw: str) -> dict:
        """Accept only the flat string and number arguments supported here."""
        try:
            args = json.loads(raw)
        except (ValueError, TypeError, RecursionError):
            return {"ok": False, "error": "参数必须是 JSON 对象"}
        props = self.parameters["properties"]
        required = set(self.parameters.get("required", []))
        if not isinstance(args, dict) or args.keys() - props.keys() or required - args.keys():
            return {"ok": False, "error": "缺少参数或包含未声明的参数"}
        kinds = {"string": (str,), "number": (int, float)}
        if any(type(v) not in kinds.get(props[k]["type"], ()) for k, v in args.items()):
            return {"ok": False, "error": "参数类型错误"}
        try:
            result = self.execute(args)
        except Exception as exc:
            # Do not forward local exceptions, paths or credentials to a provider.
            return {"ok": False, "error": type(exc).__name__}
        return {"ok": result.get("ok", True), "result": result}


class Client(Protocol):
    model: str

    def complete(self, messages: list[dict], tools: list[Tool]) -> dict: ...


class Agent:
    def __init__(self, client: Client, tools: list[Tool], run_dir: Path, max_steps: int = 12):
        self.client = client
        self.tools = {tool.name: tool for tool in tools}
        if len(self.tools) != len(tools) or not 1 <= max_steps <= 32:
            raise ValueError("工具名不能重复，步数须在 1 到 32 之间")
        self.run_dir = run_dir
        self.max_steps = max_steps

    def run(self, user_text: str, system_text: str) -> str:
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = self.run_dir / f"{uuid.uuid4().hex}.jsonl"
        self.status = "failed"
        messages = [
            {"role": "system", "content": system_text},
            {"role": "user", "content": user_text},
        ]
        self._record("run_started", model=self.client.model, tools=list(self.tools),
                     prompt=user_text, system=system_text)
        return self._continue(messages, 1)

    def resume(self, messages: list[dict], log_path: Path, first_step: int) -> str:
        """Continue an interrupted run from its recorded provider conversation."""
        if not log_path.is_file() or not 1 <= first_step <= self.max_steps:
            raise ValueError("恢复记录或起始步骤无效")
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = log_path
        self.status = "failed"
        self._record("run_resumed", model=self.client.model, first_step=first_step)
        return self._continue(messages, first_step)

    def _continue(self, messages: list[dict], first_step: int) -> str:
        step = first_step - 1
        try:
            for step in range(first_step, self.max_steps + 1):
                response = self.client.complete(messages, list(self.tools.values()))
                calls = response.get("tool_calls")
                content = response.get("content")
                if calls is None or calls == []:
                    if not isinstance(content, str) or not content.strip():
                        raise RuntimeError("模型未返回文本或工具调用")
                    self._record("answer", step=step, content=content)
                    self.status = "completed"
                    return content
                self._check_batch(calls)
                # Keep provider-specific fields needed for multi-turn requests in memory.
                messages.append({**response, "role": "assistant"})
                for call in calls:
                    function = call["function"]
                    name = function["name"]
                    tool = self.tools.get(name)
                    result = (tool.invoke(function.get("arguments")) if tool else
                              {"ok": False, "error": "未注册的工具"})
                    self._record("tool_finished", step=step, tool=name, call_id=call["id"],
                                 arguments=function.get("arguments"), **result)
                    messages.append({
                        "role": "tool", "tool_call_id": call["id"],
                        "content": json.dumps(result, ensure_ascii=False),
                    })
            self.status = "step_limit"
            raise RuntimeError(f"达到步数上限 {self.max_steps}，未收到最终回答")
        finally:
            self._record("run_finished", status=self.status, steps=step)

    @staticmethod
    def _check_batch(calls: Any) -> None:
        if not isinstance(calls, list) or not 1 <= len(calls) <= 8:
            raise RuntimeError("每轮须包含 1 到 8 次工具调用")
        ids = set()
        for call in calls:
            if not isinstance(call, dict) or call.get("type", "function") != "function":
                raise RuntimeError("不支持的工具调用")
            ident = call.get("id")
            fn = call.get("function")
            if not isinstance(ident, str) or not ident or ident in ids:
                raise RuntimeError("工具调用 ID 缺失或重复")
            if not isinstance(fn, dict) or not isinstance(fn.get("name"), str):
                raise RuntimeError("工具调用格式错误")
            ids.add(ident)

    def _record(self, event: str, **fields: Any) -> None:
        row = {"time": datetime.now(timezone.utc).isoformat(), "event": event, **fields}
        with self.log_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
