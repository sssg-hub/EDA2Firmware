"""Small, dependency-free checks for the first Board IR draft."""

from __future__ import annotations

from collections import defaultdict
from typing import Any


def validate_board_ir(board: Any, *, conflicts: list[dict] | None = None) -> list[str]:
    """Return human-readable validation errors without changing the input."""
    errors: list[str] = []
    if not isinstance(board, dict):
        return ["root must be an object"]
    if board.get("ir_version") != "0.1":
        errors.append("ir_version must be '0.1'")
    if not isinstance(board.get("board_id"), str) or not board["board_id"]:
        errors.append("board_id must be a non-empty string")

    mcu = board.get("mcu")
    if not isinstance(mcu, dict):
        errors.append("mcu must be an object")
    else:
        for key in ("family", "model", "framework"):
            if not isinstance(mcu.get(key), str) or not mcu[key]:
                errors.append(f"mcu.{key} must be a non-empty string")
        if mcu.get("framework") != "esp-idf":
            errors.append("mcu.framework must be 'esp-idf' in the first version")

    endpoints_seen = set()
    net_names_seen = set()
    nets = board.get("nets")
    if not isinstance(nets, list):
        errors.append("nets must be an array")
    else:
        used_pins: dict[str, list[str]] = defaultdict(list)
        for net_index, net in enumerate(nets):
            if not isinstance(net, dict):
                errors.append(f"nets[{net_index}] must be an object")
                continue
            name = net.get("name")
            endpoints = net.get("endpoints")
            if not isinstance(name, str) or not name:
                errors.append(f"nets[{net_index}].name must be a non-empty string")
            elif name in net_names_seen:
                errors.append(f"duplicate net name: {name}")
            else:
                net_names_seen.add(name)
            if not isinstance(endpoints, list) or len(endpoints) < 2:
                errors.append(f"nets[{net_index}].endpoints must contain at least 2 items")
                continue
            for endpoint_index, endpoint in enumerate(endpoints):
                if not isinstance(endpoint, dict):
                    errors.append(f"nets[{net_index}].endpoints[{endpoint_index}] must be an object")
                    continue
                ref = endpoint.get("ref")
                pin = endpoint.get("pin")
                if not isinstance(ref, str) or not ref or not isinstance(pin, str) or not pin:
                    errors.append(f"nets[{net_index}].endpoints[{endpoint_index}] needs ref and pin")
                    continue
                endpoints_seen.add(ref)
                pin_key = f"{ref}:{pin}"
                if str(name) in used_pins[pin_key]:
                    errors.append(f"duplicate endpoint at {pin_key} in {name}")
                used_pins[pin_key].append(str(name))
        for pin_key, net_names in sorted(used_pins.items()):
            unique_names = sorted(set(net_names))
            if len(unique_names) > 1:
                errors.append(f"pin conflict at {pin_key}: {', '.join(unique_names)}")
                if conflicts is not None:
                    conflicts.append({"endpoint": pin_key, "nets": unique_names})

    devices = board.get("devices")
    if not isinstance(devices, list):
        errors.append("devices must be an array")
    else:
        refs: set[str] = set()
        for index, device in enumerate(devices):
            if not isinstance(device, dict):
                errors.append(f"devices[{index}] must be an object")
                continue
            for key in ("ref", "part", "category"):
                if not isinstance(device.get(key), str) or not device[key]:
                    errors.append(f"devices[{index}].{key} must be a non-empty string")
            ref = device.get("ref")
            if isinstance(ref, str) and ref:
                if ref in refs:
                    errors.append(f"duplicate device ref: {ref}")
                refs.add(ref)
        for ref in sorted(endpoints_seen - refs):
            errors.append(f"unknown device ref: {ref}")
    return errors

