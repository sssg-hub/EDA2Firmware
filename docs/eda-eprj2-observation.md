# 嘉立创 EDA CLI 与导出适配探针

## 环境与边界

- 本机更新后客户端版本：JLCEDA Pro 4.1.128.eafc08c8，超过 CLI 最低版本 4.1.70。
- 已从该版本实际读取 `lceda-pro --help`、`doctor` 和 `doc api` 返回值，验证 CLI 可用。
- 示例来自安装包自带 Quickstart 工程副本，位于 Git 忽略的 `work/eda-probe/`。
- CLI 创建隐藏会话并仅打开工作区副本的原理图页 P1。未访问用户其它工程。
- BOM 和 JLCEDA 网表 API 当前在官方文档中标记为 Beta。

## 实测调用链

在本机 CLI 内查询到 `SCH_ManufactureData.getBomFile()`、`getNetlistFile()`、`DMT_EditorControl.openDocument()` 和 `waitForDocumentReady()` 的准确参数。随后依次打开 P1、等待文档就绪、导出 BOM 与网表，并通过 `SYS_FileSystem.saveFileToFileSystem()` 保存到忽略目录。

**客户端打开工程会自动迁移并保存该副本。** 原始包内样例 SHA-256 为 `f478a9e3f881c381978b3e1fdb601815a79075cae4c66fdb5c5a11f56ef62520`。CLI 打开后副本变为 6,144,000 字节，SHA-256 为 `83ff1fe75592f6f4c65d686fb03fe167444160911f021087b133d4bc3a585291`。原始包内样例已重新复制到标准探针文件，并把 CLI 写回的版本保留为 Git 忽略的诊断副本。后续验证用户工程应先复制到 `work/`，再让 CLI 打开副本。

- `getBomFile("eda2firmware-probe", "csv")` 返回 UTF-16LE、制表符分隔的 BOM，文件大小 3,678 字节。
- `getNetlistFile("eda2firmware-probe", "JLCEDA")` 返回 JSON v2.0.0 `.enet`，文件大小 95,152 字节。
- 两个文件都由本机官方 API 实际生成，未手工修改。

## 观察和解析结果

JLCEDA 原理图网表 JSON 的 `components` 包含器件 `props` 与 `pinInfoMap`。引脚映射直接给出编号、逻辑名称和网络名。适配器将 BOM 与网表按位号合并，输出器件、封装、引脚、网络和未连接引脚。不会从封装或零件名称猜测 MCU 角色。

本机 Quickstart 示例的摘要为

- 33 个器件位号、16 个有名网络、3 个未连接引脚。
- `U4` 是 `NE555DR`，供应商编号 C7593。引脚 1–8 及网络均从实际 `.enet` 解析。
- U4 器件库默认封装与实例 BOM 封装不同，适配器保留项目实例的 BOM 封装。
- 该示例并非比赛指定 555 呼吸灯，也不是 ESP32 目标板，不能据此宣称已生成或验证 ESP32 固件。

## 复现

```powershell
python -S tools/adapt_lceda_exports.py work/eda-probe/official-netlist.enet work/eda-probe/official-bom.csv --output work/eda-probe/normalized-ir.json
```

公开代码里的测试使用合成 `.enet` JSON 与 UTF-16 BOM，验证 BOM 位号分组、引脚网络连接、未连接引脚和畸形输入。原始厂商导出和规范化摘要只保留在 `work/`。

## 后续验证

本次已证明新版 CLI 和官方导出路径可用，但尚未打开用户指定的比赛工程。`.eprj3` 工程访问、目标 MCU 板级检查、导出一致性规则和 ESP-IDF 生成仍需实际目标工程。继续前需要明确哪份真实工程用于比赛。
