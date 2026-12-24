"""Render the ESP32-WROOM-32 + BME280 reference firmware for ESP-IDF 5.4."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .board_profile import pin_map

TEMPLATES = Path(__file__).parent / "templates" / "espidf"
STATIC_FILES = (
    "CMakeLists.txt", "main/CMakeLists.txt", "main/main.c",
    "main/bsp.h", "main/bsp.c", "main/bme280.h", "main/bme280.c", "README.md",
)


def sensor_address(board: dict) -> int:
    """Called after pin_map has verified SDA and SCL share one sensor."""
    devices = {d["ref"]: d for d in board["devices"]}
    sda = next(n for n in board["nets"] if n["name"] == "I2C_SDA")
    sensor = next(devices[e["ref"]] for e in sda["endpoints"]
                  if e["pin"] == "SDA" and devices[e["ref"]]["category"] == "i2c_sensor")
    if sensor["part"] != "BME280":
        raise ValueError("当前固件模板只支持 BME280")
    address = sensor.get("address")
    if isinstance(address, str) and re.fullmatch(r"0[xX][0-9a-fA-F]{2}|[0-9]{1,3}", address):
        address = int(address, 16 if address.lower().startswith("0x") else 10)
    if type(address) is not int or address not in (0x76, 0x77):
        raise ValueError("请明确提供 BME280 的 7 位地址 0x76 或 0x77")
    return address


def render_project(board: dict) -> dict[str, str]:
    pins, errors = pin_map(board, [])
    if errors:
        raise ValueError("板级检查未通过，" + "；".join(errors))
    address = sensor_address(board)
    lines = ["#pragma once", "// Generated for ESP32-WROOM-32."]
    lines.extend(f"#define BOARD_{name} {value}" for name, value in pins.items())
    lines.append(f"#define BOARD_I2C_ADDRESS 0x{address:02X}")
    files = {name: (TEMPLATES / name).read_text(encoding="utf-8") for name in STATIC_FILES}
    files["main/board_pins.h"] = "\n".join(lines) + "\n"
    files["board-ir.json"] = json.dumps(board, ensure_ascii=False, indent=2) + "\n"
    return files


def generate_project(board: dict, destination: Path) -> list[Path]:
    """Validate before creating a new or empty directory. Never replace existing files."""
    files = render_project(board)
    destination = destination.resolve()
    if destination.exists() and any(destination.iterdir()):
        raise FileExistsError(f"输出目录非空，拒绝覆盖 {destination}")
    destination.mkdir(parents=True, exist_ok=True)
    written = []
    for relative, content in files.items():
        path = destination / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
        written.append(path)
    return written
