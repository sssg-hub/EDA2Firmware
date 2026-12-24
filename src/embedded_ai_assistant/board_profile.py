"""Shared pin checks for ESP32-WROOM-32."""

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
