# 文档索引

> 本文为 `INDEX-en.md` 的中文对照版，以英文版为准。
> 同步于：2026-11-05

> 维护人：@FrozenYty · 重审时机：文档有增删改名时

一页回答三个问题：哪份文档回答什么、两份冲突时以谁为准、改一处要连带改哪些。**先看这页，再打开别的东西。**

## 一、从哪读起

两层，用一个问题判断：**这个文件下周会改吗？**

| 层 | 放什么 | 规则 |
|---|---|---|
| 仓库根目录 | `README`、`README-zh`、`AGENTS`、`CONTRIBUTING`、`LICENSE`、`PLAN`、`PROGRESS` | 会改——入口与实时状态 |
| `docs/` | 其余全部 | 不会改——参照资料，每个都在 `-en` / `-zh` 成对出现 |

`PLAN.md` 与 `PROGRESS.md` 放在根目录，因为它们天天在变；也正因如此，它们是线上唯一的两份单语文件。
`docs/` 内按用途分组：`requirements/`、`design/`、`quality/`、`operations/`、`rig/`、
`reports/`、`reference/`、`historical/`，旁边是 `adr/` 和 `figures/`；最快的路径是这张表：

| 你想做的事 | 读这份 |
|---|---|
| 第一次进这个仓库 | `README.md`，然后 `CONTRIBUTING.md` |
| 知道要做什么、怎么算过 | `requirements/srs-zh.md`——第 3 章需求、第 8 章验收 |
| 领一个任务 | `PLAN.md` 是契约，`PROGRESS.md` 说明它为什么动 |
| 理解系统怎么分层 | `design/architecture-zh.md`，再看相关那篇 ADR |
| 调接口或写接口 | `design/api-contract-zh.md` |
| 把它跑起来、备份或恢复 | `operations/runbook-zh.md` |
| 打包并核对演示现场用品 | `operations/demo-kit-card-zh.md` |
| 按分钟排练受评演示 | `operations/demo-script-zh.md` |
| 知道每条验收项是已闭环、待人工还是未覆盖 | `quality/acceptance-checklist-zh.md` |
| 按书面基准自审提交物 | `quality/self-audit-zh.md` |
| 复现一个测试数字 | `quality/test-report-zh.md` |
| 复现或核查训练指标 | `reports/training-report-zh.md` |
| 加表加字段 | `design/data-model-zh.md` |
| 买硬件、接线 | `operations/procurement-zh.md` |
| 知道原型展示什么 | `historical/prototype-zh.md` |
| 某个词该叫什么 | `reference/glossary-en-zh.md` |
| 为什么当初这么定 | `adr/` |
| 知道装置在任何情况下会做什么 | `rig/rig-state-machine-zh.md` |
| 知道装置怎么在无线缆的情况下抵达 PC | `rig/rig-transport-zh.md` |

## 二、文档地图

| 文档 | 回答什么 | 什么时候会变 | 维护人 |
|---|---|---|---|
| `requirements/srs-en/zh.md` | 系统做什么、怎么验收 | 需求条目或验收项变化 | @FrozenYty |
| `design/architecture-en/zh.md` | 分层、依赖方向、运行时模型 | 形状变化时，不是改代码时 | @FrozenYty |
| `design/design-en/zh.md` | 八个模块、每个设计问题由哪份文档回答、ER 图 | 模块边界或表集合变化 | @FrozenYty |
| `design/api-contract-en/zh.md` | 路径、封装、错误码、WebSocket | 接口或字段变化 | @Gtechson |
| `design/data-model-en/zh.md` | 表、字段、索引、文件落盘 | 加表或加字段 | @Gtechson |
| `quality/test-plan-en/zh.md` | 测试分层、数据集、指标、缺陷分级 | 指标或验收项变化 | @IkeaFyj |
| `historical/prototype-en/zh.md` | 11-06 走查展示什么，逐屏说明 | 原型被正式切片取代 | @chemflowers |
| `quality/traceability-en/zh.md` | 原型每个界面逐元素追踪到 SRS 表 3-1 | 界面或元素变化、或状态变化 | @chemflowers |
| `operations/procurement-en/zh.md` | 买什么、为什么买这些、怎么验收 | 换硬件 | @FrozenYty |
| `historical/copy-review-en/zh.md` | 界面文案的审阅结论，按页面 | 文案重写或页面集合变化 | @FrozenYty |
| `operations/handover-en/zh.md` | 交接出去的工作，以及它必须达到的标准 | 有事项关闭或新增 | @FrozenYty |
| `rig/rig-state-machine-en/zh.md` | 每一个状态与事件组合的结果 | 新增状态或事件时 |
| `rig/rig-transport-en/zh.md` | 两端的 BLE 层、两张迁移矩阵、时序，以及失败时的面孔 | 新增一种传输、一个 BLE 状态或一个超时 | @FrozenYty |
| `operations/runbook-en/zh.md` | 启动、备份、恢复、轮换密钥、升级 schema、读日志 | 部署步骤变化，或迁移机制到位时 | @FrozenYty | @FrozenYty |
| `operations/demo-kit-card-en/zh.md` | 现场用品清单、房间摆放顺序、到场检查，第一次彩排逐项打勾 | 用品、检查项或布置变化时 | @FrozenYty |
| `operations/demo-script-en/zh.md` | 八分钟受评演示、故障那句与十个问题 | 步骤、页面、问题或幻灯片变化时 | @IkeaFyj |
| `quality/test-cases-en/zh.md` | 每条验收项一条用例，以及怎么跑 | 验收项变化，或某条用例被执行 | @IkeaFyj |
| `quality/acceptance-checklist-en/zh.md` | 每条验收项一行，旁边是证据与状态 | 验收项变化，或证据移动时 | @IkeaFyj |
| `quality/self-audit-en/zh.md` | 按书面基准逐条自审提交物，并列出审计发现的缺陷 | 基准或交付物变化时 | @IkeaFyj |
| `quality/test-report-en/zh.md` | 跑了什么、通过了什么、跳过了什么及原因、每个缺陷的级别 | 再次跑测试套件，或某条验收用例变化时 | @IkeaFyj |
| `reports/training-report-en/zh.md` | 七项指标的总体与逐类结果、消融、复现性未达标、评估台账 | 新增训练记录，或交付版本变化时 | @Gtechson |
| `reference/glossary-en-zh.md` | 每个概念的唯一叫法 | 出现新概念 | @FrozenYty |
| `adr/0001-0017` | 为什么这样定、什么时候该重审 | 不改写，只被新 ADR 取代 | 该篇作者 |
| `PLAN.md` | 阶段、任务、门禁 | 任务交付或重新划范围 | 全员 |
| `PROGRESS.md` | 发生了什么、为什么动 | 持续追加，只追加 | 干活的人 |

## 三、两份文档冲突时

每份文档只在**自己的范围**内权威，没有哪一份在所有事上说了算：

- **验收标准**——以 SRS 为准；
- **接口形状**——以 `api-contract` 为准，即使 SRS 用叙述提过同一个调用；
- **表结构**——以 `data-model` 为准；
- **分层与依赖方向**——以 `architecture` 为准；
- **历史**——以 `PROGRESS` 为准，但它从不描述现状。

冲突如果来自「决定变了但文档没跟上」，改文档，不要改记忆。如果来自「这个决定还没人做过」，那就做决定、记进 `PROGRESS`，难改的补一篇 ADR。

## 四、改一处要连带改哪些

改动很少是局部的。下面这张表让 `grep` 不再是唯一的防线：

| 你改了什么 | 还要同步改 |
|---|---|
| 字段名或类型 | `data-model`、`api-contract`、mock 数据、SRS 字段表 |
| 一个接口 | `api-contract`、`api.js`、mock server、SRS 模块表 |
| 指标或验收项 | SRS 3.5 与 8、`test-plan`、`PLAN.md` 的 P4 |
| 类别或类别顺序 | `glossary`、`species_dict` 种子、`prepare_dataset.CLASS_CODES`、前端配色变量 |
| 硬件 | `procurement`、SRS 表 2-3、`PLAN.md` 的 P1-06 |
| 装置的传输 | `rig-transport`、`rig-state-machine` 第六与第九节、做决定的那篇 ADR、`PLAN.md` 的 P3-38 |
| 阶段边界 | `PLAN.md`、`PROGRESS.md`；若增减了文档，还有本页 |
| 任何成对的文档 | 两种语言，同一次提交 |

## 五、还不存在的文档

没有：训练报告已随 P4-04 交付，提交自审已随 P4-16 交付。新增文档仍须在创建它的同一个提交里
登记到本索引。

## 六、让这页保持诚实

上表中成对的文档写成两个文件：`name-en.md` 与 `name-zh.md`；`name-en/zh.md` 是简写，表示两个文件都存在，
并由 CI 保证同步。

**不在地图里的文档，对团队来说就不存在。** 新增、改名、删除文档，都要在同一次提交里改这页；PR 模板里有对应的勾选项。
