# DeepSeek Harness 历史接入方案

以下记录仅描述实验分支 `experiment/deepseek-harness` 在 `dc0917b` 时的设计与进度。主线已切换到独立 Python Agent，未完成的 Harness 步骤已暂停。

## 已核实的上游信息

本项目接入的上游是 [deepseek-ai/deepseek-harness](https://github.com/deepseek-ai/deepseek-harness)。当前读取到的上游提交为 `9e7a0955611d0ce6ad198b8b750cbb90ee1d120b`。

- 开源许可证为 MIT。
- 官方仓库采用 everything-is-a-plugin 架构。
- 工具插件通过 `apply(ctx)` 注册，并使用 `ctx.tools.register(defineTool(...))`。
- 工具参数和返回值需要声明 Schema。
- 工具执行函数接收 `exec.signal`，应支持取消。
- 上游目前是 developer preview，存在兼容性破坏变更。
- 上游开发文档要求 Node.js 24.22.3 以上的 24.x，或 26.13.1 以上版本。

当前系统默认 Node.js 仍为 22.16.0，NVM 中已安装 Node.js 24.22.3。插件已在 Node.js 24.22.3 下独立编译，尚未执行 Harness 完整运行时构建和加载。

## 仓库关系

我们的仓库保持独立。上游源码只放在本地 `work/` 目录用于阅读和版本比对，不作为本项目提交内容。

首选接入方式是编写项目自己的插件。只有需要修改 Agent Loop、会话系统或插件装载行为时，才建立上游 Fork。

## 工具分层

```text
DeepSeek Harness
    ↓
agent-plugin/src/index.ts
    ↓
tools/agent_bridge.py
    ↓
Board IR 校验、环境探针、后续生成器和硬件测试器
```

Python 工具桥接层让确定性逻辑可以独立运行、单独测试，也让后续替换 Harness 时不需要重写硬件工具。

## 第一批工具

| 工具 | 当前状态 | 作用 |
| --- | --- | --- |
| `embedded_validate_ir` | 已写插件骨架 | 调用仓库中的 Board IR 校验器 |
| `embedded_probe_environment` | 下一步 | 汇总 Python、ESP-IDF 和候选 EDA 文件状态 |
| `embedded_generate_esp_idf` | 后续 | 根据通过校验的 Board IR 生成工程 |
| `embedded_build_firmware` | 后续 | 调用 `idf.py build` 并保存日志 |
| `embedded_serial_test` | 后续 | 读取串口并输出结构化测试结果 |

## 接入步骤

1. 将开发机 Node.js 升级到上游要求的版本。
2. 在 Harness 开发环境中安装并构建上游源码。
3. 将 `agent-plugin` 作为独立插件加载，验证 `embedded_validate_ir`。
4. 接入环境探针、工程生成和编译工具。
5. 为每个工具补充结构化返回值、错误码、日志和取消处理。
6. 使用同一任务集验证 DeepSeek、OpenAI 兼容接口和其他模型适配器。

## 版本和证据要求

- 记录 Harness 上游提交号，不使用未记录的浮动版本。
- 记录 Node.js、pnpm、模型适配器和 ESP-IDF 版本。
- 不把 API Key、串口日志中的敏感信息和本地路径写入公开提交。
- 每次工具调用保存输入摘要、返回值、退出码和错误信息。

