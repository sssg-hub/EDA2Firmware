# ESP32-WROOM-32 板级探针

在 ESP-IDF 5.4 环境下进入本目录，执行 `idf.py set-target esp32` 和 `idf.py build`。
引脚与地址见 `main/board_pins.h`，输入快照见 `board-ir.json`。

Windows 上若工作区路径包含中文，推荐从原始 Board IR 运行仓库的生成与编译脚本。它会在英文临时目录构建，并把日志和产物写回输出目录。在含中文的工程目录直接构建可能触发 ESP-IDF bundled ccache 路径编码错误。

上板前请核对 3.3 V 供电、共地、I2C 外部上拉、BME280 地址选择、GPIO2 启动电平和高电平点亮的 LED 限流电阻。
UART1 按 9600 8N1 输出状态，未控制 MAX3485 的 DE 和 /RE，请先确认方向控制和总线安全。
固件用 100 kHz I2C 读取 0xD0，每轮等待 1 秒。仅当读取到 0x60 才亮灯。
串口可能输出 sensor:ok、sensor:no_ack、sensor:wrong_id、sensor:io_error。
此探针未实现环境量采集或 RS485 协议。
