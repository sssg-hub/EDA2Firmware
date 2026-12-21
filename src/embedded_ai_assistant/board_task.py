"""One immutable board input and one private output directory per task."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from .agent import Tool
from .ir import validate_board_ir

# A narrow, explicit profile for the three fixtures. No inferred pin swaps.
SIGNALS = {
    "I2C_SDA": ("i2c_sensor", "SDA"),
    "I2C_SCL": ("i2c_sensor", "SCL"),
    "UART_TX": ("rs485_transceiver", "DI"),
    "UART_RX": ("rs485_transceiver", "RO"),
    "STATUS_LED": ("indicator", "A"),
}
# Conservative subset of output-capable GPIO on the WROOM-32 module.
GPIO = {2, 4, 13, 14, 16, 17, 18, 19, 21, 22, 23, 25, 26, 27, 32, 33}


def pin_map(board: dict, conflicts: list[dict]) -> tuple[dict, list[str]]:
    errors = validate_board_ir(board, conflicts=conflicts)
    if errors:
        return {}, errors
    if board["mcu"]["family"] != "ESP32" or board["mcu"]["model"] != "ESP32-WROOM-32":
        return {}, ["当前模板仅支持 ESP32-WROOM-32"]
    devices = {d["ref"]: d for d in board["devices"]}
    mcus = [ref for ref, d in devices.items() if d["category"] == "mcu"]
    if len(mcus) != 1 or devices[mcus[0]]["part"] != board["mcu"]["model"]:
        return {}, ["需要唯一且型号匹配的主控"]
    mcu = mcus[0]
    nets = {net["name"]: net["endpoints"] for net in board["nets"]}
    pins = {}
    peers = {}
    for signal, (category, target_pin) in SIGNALS.items():
        ends = nets.get(signal, [])
        gpio = [e["pin"] for e in ends if e["ref"] == mcu]
        targets = [e["ref"] for e in ends if e["pin"] == target_pin
                   and devices[e["ref"]]["category"] == category]
        if len(gpio) != 1 or len(targets) != 1:
            errors.append(f"{signal} 需要一个主控 GPIO 和一个 {category}.{target_pin}")
            continue
        if peers.setdefault(category, targets[0]) != targets[0]:
            errors.append(f"{signal} 的另一根总线信号连接到了不同器件")
        if gpio[0] not in {f"GPIO{n}" for n in GPIO}:
            errors.append(f"{signal} 超出模板支持范围，收到 {gpio[0]}")
            continue
        pins[signal] = int(gpio[0][4:])
    return ({} if errors else pins), errors


class BoardTask:
    def __init__(self, path: Path, output: Path, generate: bool, *, raw: bytes | None = None):
        if raw is None:
            raw = path.read_bytes()
        self.digest = hashlib.sha256(raw).hexdigest()
        self.board = json.loads(raw.decode("utf-8-sig"))
        self.output = output
        self.generate = generate
        self.check = None
        self.generated = False
        self.environment = None

    def validate(self, _args):
        conflicts = []
        pins, errors = pin_map(self.board, conflicts)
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
        if not self.generate or not self.check or not self.check["ok"]:
            return {"ok": False, "error": "未授权生成或本次板级检查尚未通过"}
        if not self.generated:
            lines = ["#pragma once", f"// Board IR SHA-256: {self.digest}"]
            lines.extend(f"#define BOARD_{name} {pin}" for name, pin in self.check["pins"].items())
            with (self.output / "board_pins.h").open("x", encoding="ascii", newline="\n") as stream:
                stream.write("\n".join(lines) + "\n")
            self.generated = True
        return {"ok": True, "artifact": "board_pins.h"}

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
