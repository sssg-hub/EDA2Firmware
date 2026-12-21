# 嵌入式 AI 助手 Harness 插件

已归档的可选适配实验，见 [接入记录](integration.md)。主线使用仓库内的 Python Agent。

这是 DeepSeek Harness 的项目插件骨架。插件只负责把嵌入式领域工具注册给 Agent。Board IR 校验、环境探针和后续 ESP-IDF 工具仍然位于仓库自己的 `tools/` 和 `src/` 中。

## 当前状态

`src/index.ts` 已按照上游工具文档的最小注册形式编写，并已使用 Node.js 24.22.3 和 TypeScript 独立编译通过。插件尚未由 DeepSeek Harness 完整运行时加载执行。

## 运行约定

插件通过 `EMBEDDED_AI_ASSISTANT_ROOT` 找到本项目根目录。未设置时使用当前进程工作目录。正式启动 Harness 前应显式设置这个变量，避免 Agent 在错误目录中读取或生成文件。

## 设计原则

- 工具返回结构化 JSON，模型可见文本由 Harness 的 renderer 生成。
- 工具不直接修改 EDA 工程文件。
- 编译、烧录和串口操作都保留原始命令、退出码和日志摘要。
- 任何真实硬件写入操作都保留人工确认入口。

