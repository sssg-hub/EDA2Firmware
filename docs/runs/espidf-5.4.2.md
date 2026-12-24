# ESP32-WROOM-32 双板编译记录

Windows，ESP-IDF `v5.4.2-568-g11edebdbbe`，Python 3.11.2，目标 `esp32`。输入是两个手写 Board IR 样例，均指定 BME280 地址 0x76。未连接硬件。

| 输入 | SDA | 离线 Agent | 独立构建脚本 |
| --- | --- | --- | --- |
| minimal_esp32_i2c_uart.json | GPIO21 | 生成工程 | 退出码 0，应用 181424 字节 |
| revision_b.json | GPIO25 | 生成工程 | 退出码 0，应用 181424 字节 |
| conflict.json | GPIO21 与 LED 冲突 | 追踪到 U2:SDA 和 D1:A，退出码 1 | 生成器在写入前拒绝，未编译 |

两版工程的源文件仅 `main/board_pins.h` 中的 SDA 宏发生变化，输入快照另存。检查了引导程序、分区表、应用 ELF 和应用 BIN 四项产物。以下为两版构建日志的共同摘录。

```text
-- Building ESP-IDF components for target esp32
eda2firmware_board.bin binary size 0x2c4b0 bytes. Smallest app partition is 0x100000 bytes. 0xd3b50 bytes (83%) free.
Project build complete. To flash, run:
```

Windows 的 ccache 在包含中文的工程路径下出现过 `Cannot convert character sequence`。构建脚本使用独立临时目录，避免复用旧缓存，结束后保留输出目录中的源码、日志和产物。完整日志含本机路径，仅保存在本地。复现命令见 [README](../../README.md#生成与编译-esp-idf-工程)。

实际原理图映射、上电、芯片 ID 读回、UART1 状态和断线恢复均需另行验证。
