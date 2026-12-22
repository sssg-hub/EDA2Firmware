# EDA2Firmware · 嵌入式开发 AI 助手

用自己的 Python Agent 检查 ESP32 板级连接，追踪冲突，按需生成引脚头文件。当前原型从手写 Board IR（板级连接 JSON）开始。最终目标是从嘉立创 EDA 导出物生成 ESP-IDF 工程，完成编译、烧录、串口验证和故障恢复测试。

## 离线体验

在仓库根目录使用 Python 3.11+，仅需标准库。本地验证环境为 Windows 和 Python 3.13.1。省略 `--generate` 时只检查和诊断，不生成头文件。

```powershell
python tools/agent.py examples/board_ir/minimal_esp32_i2c_uart.json --generate
python tools/agent.py examples/board_ir/revision_b.json --generate
python tools/agent.py examples/board_ir/conflict.json --generate
python -m unittest discover -s tests -v
```

| 任务 | 预期结果 | 退出码 |
| --- | --- | --- |
| 基础板 | 生成包含 `BOARD_I2C_SDA 21` 的 board_pins.h | 0 |
| B 版 | SDA 改为 GPIO25，其余四路宏保持不变 | 0 |
| 错接 | 追踪 GPIO21 到 U2 的 SDA 与 D1 的 A，阻止生成 | 1 |

第三条命令返回 1 表示成功拦截错误设计。退出码 2 表示配置、输入、模型调用出错或任务未完成。每次运行使用独立的 `work/runs/<ID>/` 目录。正常结束后可查看 `report.json` 和调用日志 `*.jsonl`。只有通过检查并明确要求生成时才会写入 `board_pins.h`。

## 嘉立创 EDA 导出适配探针

适配器已读取新版官方 CLI 导出的原理图 `.enet` 网表和 BOM CSV，并按器件位号解析引脚到网络的连接。解析器不会推测 MCU 或器件语义。实际工程导出文件先放入本地 Git 忽略的 `work/`，再运行：

```powershell
python -S tools/adapt_lceda_exports.py work/input.enet work/input-bom.csv --output work/normalized-ir.json
```

CLI 导出路径已用嘉立创 EDA 专业版 4.1.128 和安装包自带的 Quickstart 示例验证。客户端打开工程会自动迁移并保存该工程，因此对用户工程的探针要先复制到 `work/`。目标比赛工程、完整目标板、电气规则检查和 `.eprj3` 访问仍需继续实测。

## 在线模型

默认执行 `offline-rules-v1` 规则策略，用于本地回归。要启用模型自主选择工具，需在本机环境中设置 `EMBEDDED_AI_BASE_URL`（HTTPS 基础地址，程序追加 `/chat/completions`）、`EMBEDDED_AI_MODEL`（支持工具调用的模型 ID）与 `EMBEDDED_AI_API_KEY`，再运行

```powershell
python tools/agent.py examples/board_ir/conflict.json --online --generate --prompt "查清冲突涉及的两个器件，给出复核步骤。"
```

在线模式会向所选服务发送提示词、工具定义和工具返回的引脚、冲突、输入摘要及命令可用性等信息。使用获准分享的样例。请勿把密钥写进提示词、代码或测试记录。日志包含任务文本和工具结果，公开前需要脱敏。DeepSeek Flash 已完成三个固定案例实测，通用兼容接口尚无真实厂商实测记录。

DeepSeek Flash 三案例统一验收会将所有请求（含连接重试）限制在 15 次以内：

```powershell
pythonw -I -S tools/deepseek_check.py
```

如果本机运行中断且仅冲突案例未完成，可从 `work/evaluations/<运行 ID>` 的摘要恢复；程序沿用原请求计数，显示剩余预算，并只恢复冲突案例：

```powershell
pythonw -I -S tools/deepseek_check.py --resume work/evaluations/<运行 ID>
```

密钥只在窗口内存中使用。验证记录写入忽略的 `work/` 目录，不应公开运行日志或密钥。

## 运行原理

- [Agent 循环](src/embedded_ai_assistant/agent.py) 限制可调用的工具，校验参数，将执行结果关联到对应调用并回传。默认最多 8 轮，每轮最多 8 次工具调用。
- [决策方式](src/embedded_ai_assistant/providers.py) 可切换离线规则和兼容 Chat Completions 的模型。离线策略遇到冲突会追踪第一处，全部冲突可查报告。
- [板卡任务](src/embedded_ai_assistant/board_task.py) 在启动时读取指定文件。模型没有任意文件读写或命令行权限。校验失败后即使模型要求生成，工具也拒绝执行。
- 对话结束只表示收到了最终回复。报告按本地检查和实际产物判定。生成任务还要求探测构建环境，缺少命令会显示为 false，不影响头文件验收。

## 工程边界与后续目标

当前模板只覆盖 ESP32-WROOM-32 样例中的五路信号，采用保守的 GPIO 支持列表。需另行确认 GPIO2 启动电平、I2C 上拉、LED 限流和 RS485 方向控制。样例省略了供电与部分外围电路，不能直接用作接线图。

| 目标 | 进度 |
| --- | --- |
| Board IR 校验、冲突追踪、引脚生成 | 三个手写样例可离线复现 |
| 嘉立创 EDA 网络、BOM 和器件适配 | 新版 CLI 已实际导出 `.enet` 与 BOM，并通过确定性适配器解析；目标比赛工程和 `.eprj3` 仍待验证 |
| ESP-IDF 工程、BSP、驱动框架和静态检查 | 待实现并用 idf.py 编译 |
| ESP32 真机、串口和故障注入 | 待烧录和测量恢复时间 |
| 多厂商兼容性 | 待同任务实际调用、记录版本和验收结果 |

[技术探针清单](docs/technical-probe.md) · [第一周验收](docs/week1-acceptance.md) · [DeepSeek Flash 实测记录](docs/runs/2026-12-21-deepseek-flash.md) · [嘉立创 EDA CLI 探针记录](docs/eda-eprj2-observation.md) · [已归档的 Harness 适配实验](experiments/harness-plugin/README.md)

独立 Agent 无需安装 Node.js 或 Harness。其他本地工具可用 `python tools/run_probe.py --output work/probe-report.json` 探测环境，或用 `python tools/validate_ir.py examples/board_ir/minimal_esp32_i2c_uart.json` 单独校验基础 IR。
