# 第一周验收标准

第一周结束时，以下结果必须能在一台干净的 Windows 开发机上复现。

## 已完成的本地基线

- [x] 本地 Git 仓库已初始化。
- [x] 中文 README 已说明当前范围、工具状态和未知接口。
- [x] `tools/run_probe.py` 可生成本地环境和候选输入文件报告。
- [x] Board IR / Device IR Schema 和最小 ESP32 样例已提交。
- [x] IR 校验器能发现引脚冲突和重复器件引用。
- [x] 三个可运行测试案例已写入 `tests/`。

## 必须在真实环境补齐

- [ ] 有嘉立创 EDA 专业版版本记录和 555 示例打开记录。
- [ ] 至少保存一份真实导出网络连接、器件信息和 BOM 的脱敏样例。
- [ ] 对嘉立创 CLI、插件入口和 `.eprj3` 只记录已观察到的事实。
- [x] 有 ESP-IDF 版本、目标芯片和 `idf.py build` 成功日志，见[双板编译记录](runs/espidf-5.4.2.md)。
- [ ] 有 ESP32 串口联调记录，包含一次正常读数和一次故障注入。

## 三个本地测试案例

1. 最小 Board IR 能通过结构校验。
2. 同一 MCU 引脚被两个功能占用时，校验器报告冲突。
3. 探针在没有 EDA 工程和 ESP-IDF 的环境下仍能生成报告，并明确列出缺失工具。

## 验收命令

```powershell
python tools/run_probe.py --output work/probe-report.json
python tools/validate_ir.py examples/board_ir/minimal_esp32_i2c_uart.json
python -m unittest discover -s tests -v
```

