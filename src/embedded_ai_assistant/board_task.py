"""One immutable board input and one private output directory per task."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from .agent import Tool
from .board_profile import pin_map
from .espidf_generator import generate_project, sensor_address


class BoardTask:
    def __init__(self, path: Path, output: Path, generate: bool, *, raw: bytes | None = None,
                 espidf: bool = False):
        if raw is None:
            raw = path.read_bytes()
        self.digest = hashlib.sha256(raw).hexdigest()
        self.board = json.loads(raw.decode("utf-8-sig"))
        self.output = output
        self.generate = generate or espidf
        self.espidf = espidf
        self.check = None
        self.generated = False
        self.environment = None

    def validate(self, _args):
        conflicts = []
        pins, errors = pin_map(self.board, conflicts)
        if self.espidf and not errors:
            try:
                sensor_address(self.board)
            except ValueError as exc:
                errors.append(str(exc))
        warnings = []
        if 2 in pins.values():
            warnings.append("GPIO2 是启动配置引脚，请核对上电电平。")
        if pins:
            warnings.append("仅映射 UART 收发，引脚表未覆盖 RS485 方向控制。")
        self.check = {"ok": not errors, "sha256": self.digest, "pins": pins,
                      "errors": errors, "warnings": warnings, "conflicts": conflicts}
        return self.check

    def trace(self, args):
        endpoint = args["endpoint"]
        if not self.check or not any(c["endpoint"] == endpoint for c in self.check["conflicts"]):
            return {"ok": False, "error": "请使用本次检查返回的冲突端点"}
        connections = []
        for net in self.board["nets"]:
            if not isinstance(net, dict) or not isinstance(net.get("endpoints"), list):
                continue
            ends = [f"{e.get('ref')}:{e.get('pin')}" for e in net["endpoints"] if isinstance(e, dict)]
            if endpoint in ends:
                connections.append({"net": str(net.get("name")), "ends": ends})
        return {"ok": True, "connections": connections}

    def write_header(self, _args):
        if self.espidf or not self.generate or not self.check or not self.check["ok"]:
            return {"ok": False, "error": "未授权生成或本次板级检查尚未通过"}
        if not self.generated:
            lines = ["#pragma once", f"// Board IR SHA-256: {self.digest}"]
            lines.extend(f"#define BOARD_{name} {pin}" for name, pin in self.check["pins"].items())
            with (self.output / "board_pins.h").open("x", encoding="ascii", newline="\n") as stream:
                stream.write("\n".join(lines) + "\n")
            self.generated = True
        return {"ok": True, "artifact": "board_pins.h"}

    def write_espidf_project(self, _args):
        if not self.espidf or not self.check or not self.check["ok"]:
            return {"ok": False, "error": "未授权生成或本次板级检查尚未通过"}
        if not self.generated:
            generate_project(self.board, self.output / "firmware")
            self.generated = True
        return {"ok": True, "artifact": "firmware/"}

    def probe(self, _args):
        self.environment = {k: shutil.which(k) is not None for k in ("idf.py", "cmake", "ninja")}
        return {"ok": True, "commands": self.environment}

    def tools(self) -> list[Tool]:
        schema = {"type": "object", "properties": {}, "additionalProperties": False}
        tools = [
            Tool("validate_board_ir", "检查已选板卡结构、引脚冲突和五路信号。", schema, self.validate),
            Tool("trace_conflict", "按 conflicts 中的 endpoint 追踪冲突网络两端。", {
                "type": "object", "properties": {"endpoint": {"type": "string"}},
                "required": ["endpoint"], "additionalProperties": False,
            }, self.trace),
            Tool("probe_local_environment", "检查 PATH 中 ESP-IDF 构建命令的可用性。", schema, self.probe),
        ]
        if self.generate:
            if self.espidf:
                tools.append(Tool("generate_espidf_project", "检查通过后生成完整 ESP-IDF 5.4 板级工程。", schema,
                                  self.write_espidf_project))
            else:
                tools.append(Tool("generate_pin_header", "校验通过后生成 board_pins.h。", schema, self.write_header))
        return tools

    def status(self) -> str:
        if self.check is None:
            return "incomplete"
        if not self.check["ok"]:
            return "blocked"
        if self.generate and (not self.generated or self.environment is None):
            return "incomplete"
        return "passed"
