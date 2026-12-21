# 嘉立创 EDA `.eprj2` 只读观察

## 环境与边界

- 本机安装包版本：嘉立创 EDA 专业版 3.2.149。
- 已查阅的官方 CLI 指南要求客户端版本 4.1.70 或更高。本机版本不满足，未宣称本地 CLI 可用，也没有下载、安装或覆盖客户端。
- 样例来自本机安装包自带的工程示例，副本放在 Git 忽略的 `work/eda-probe/`。
- 探针使用 SQLite `mode=ro&immutable=1`，并启用 `query_only` 和 `trusted_schema=OFF`。
- 该实验针对 `.eprj2`。没有读取或修改运行中的工程，也没有从它推断 `.eprj3` 的目录 API。

对已安装的 `lceda-pro.exe --help` 做了 CLI 探针。本机 3.2.149 进程输出了 Electron 启动版本、库路径等启动诊断信息并常驻，未输出可识别的 CLI 帮助或命令树。探针进程已终止。由于它未提供所需帮助，`doc api`、`doctor`、会话、网表及 BOM 导出命令均标为未验证，不用于实现或比赛声明。

## 观察到的字段

`documents` 表包含原理图和 PCB 的逐行 JSON 数组。原理图记录中观察到 `COMPONENT`、`ATTR`、`WIRE`，PCB 记录中观察到 `COMPONENT`、`ATTR`、`NET` 和 `PAD_NET`。`devices` 与 `attributes.device_uuid` 可连接器件库属性。符号数据里的 `PIN`、`NAME`、`NUMBER` 可用于后续引脚映射探针。

运行 `tools/probe_eprj2.py` 得到以下本地摘要

- 原理图有 58 条组件记录、33 个不同位号、34 条 `WIRE` 记录和 5 个带名网络属性。`U3` 是双单元器件，两个单元记录合并到同一位号。
- PCB 摘要有 33 个组件位号、18 个不同 `PAD_NET` 网络名和 98 条线段记录。
- `U4` 的器件为 `NE555DR`，BOM 供应商编号为 `C7593`。器件目录默认封装和项目实例封装的观察结果不一致，后续适配时需分别保留，不可静默覆盖。

## 复现

将本机 `.eprj2` 示例复制到 Git 忽略的工作目录后运行

```powershell
python -S tools/probe_eprj2.py work/eda-probe/quickstart-demo.eprj2 --output work/eda-probe/quickstart-summary.json
```

工具输出不包含原始用户路径。测试使用合成 SQLite 文件，验证只读、输出摘要与 `.eprj3` 明确拒绝。

## 未验证事项

当前探针没有把原理图几何线段解析成完整电气网表。PCB `PAD_NET` 和原理图命名网络分开记录，没有宣称两者已经做端到端一致性校验。CLI 命令、`.eprj3` 访问、比赛指定 555 呼吸灯工程以及正式导出样例，都还需要实际新版本客户端和人工导出结果。
