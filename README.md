# 嵌入式开发 AI 助手

面向 ESP32 / ESP-IDF 的嵌入式开发 AI Agent。项目从 EDA 导出的结构化网络连接、BOM 和器件信息开始，生成引脚配置、BSP、外设驱动框架和业务固件骨架，并编排编译、静态检查、测试和真实上板联调。

当前阶段是技术探针和中间表示（IR）基线。工作区目前没有嘉立创 EDA 工程文件，也没有验证出嘉立创 CLI 或 `.eprj3` API，因此仓库只记录可复现的本机观察结果，不对未验证接口作假设。

## 当前已验证状态

| 项目 | 结果 |
| --- | --- |
| 工作区 | 空目录，已初始化本地 Git |
| Python | `python.exe` |
| Git | `git.exe` |
| ESP-IDF `idf.py` | 未发现 |
| CMake / Ninja | 未发现 |
| GitHub CLI `gh` | 未发现 |
| EDA 工程输入 | 尚未提供 |
| 嘉立创 CLI / `.eprj3` API | 尚未验证 |

## 快速开始

```powershell
python tools/run_probe.py --output work/probe-report.json
python tools/validate_ir.py examples/board_ir/minimal_esp32_i2c_uart.json
python -m unittest discover -s tests -v
```

探针只检查本地命令和文件候选项，不联网、不解析未知 EDA 格式，也不会把文件扩展名当成已支持的接口。

## 目录

```text
docs/                         计划、探针任务和验收标准
docs/harness-integration.md   DeepSeek Harness 接入方案和版本证据
examples/board_ir/            可审查的 Board IR 样例
schemas/                      Board IR / Device IR JSON Schema 初版
src/embedded_ai_assistant/    可复用的确定性校验代码
tools/                        本地探针和 IR 校验 CLI
agent-plugin/                 DeepSeek Harness 插件骨架
tests/                        3 个本地可运行测试案例
work/                         探针运行产物，默认不提交
```

## 目标边界

第一版只实现 ESP32 + ESP-IDF。MVP 设备组合为 I2C 传感器、UART/RS485 和 LED 或蜂鸣器。AI 负责需求理解、配置生成、错误解释和工具编排。EDA 解析、规则检查、模板生成和测试脚本负责可复现结果。

高级能力会通过扩展接口接入，并先保留数据模型和目录位置：器件手册解析、跨架构迁移、时钟树/DMA/中断分析、FreeRTOS 任务时序分析、硬实时响应测试、总线抗干扰测试、故障自恢复测试。

## 赛事探针入口

具体任务、证据要求和第一周验收标准见 [docs/technical-probe.md](docs/technical-probe.md) 与 [docs/week1-acceptance.md](docs/week1-acceptance.md)。

