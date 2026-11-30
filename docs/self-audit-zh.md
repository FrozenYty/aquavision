# 提交自审

> 本文为 `self-audit-en.md` 的中文对照版，以英文版为准。
> 维护人：@IkeaFyj · 重审时机：验收基准或交付物清单变化时

**课程没有评分表。** 2026-11-29 项目负责人确认课程不提供评分标准，仓库与
`local/aquavision/reference/` 里也没有（该目录只有设计样例、数据手册和相机笔记）。因此
`PLAN.md` P4-16 被重新定义：自审对着一份写明的基准进行，而不是对一份不存在的评分表；并把这个事实
写下来，而不是编一张表。

## 一、基准

| 标准集 | 写在哪 | 这里的“证据”指什么 |
|---|---|---|
| 36 条验收项 | `docs/srs-zh.md` 表 8-1 | 在该项不成立时会失败的测试、文档章节，或演示中的某一分钟 |
| 提交交付物 | 本页第三节 | 真实存在的文件，或能生成它的命令 |

没有证据的行就是缺陷，不是理由。这是 P4-16 的规则，基准换了它仍然成立。

## 二、验收项

本页不重复三十六行：`docs/acceptance-checklist-en/zh.md` 是逐行的记录，随代码更新。

| 状态 | 2026-11-29 数量 | 含义 |
|---|---|---|
| 已闭环 | 22 | 有自动化证据；`check-ac-coverage.py` 证明每条闭环项都点名了存在的测试 |
| 待人工 | 13 | 仍需人、部署机或台架执行；行里写明做什么、证据落在哪 |
| 未覆盖 | **1** | **AC-07 重拍标记**——`media_asset.is_retake` 每次采集都写 0，没有路由写过它，所以重拍不是自己的记录。这是有主的缺陷，不是承诺 |

十三条待人工项在这里不算通过。验收清单把它们按硬件、部署、GPU 和彩排分组；与彩排相关的在
GATE P3/P4 和 `P4-07` 中现场演示。

## 三、交付物

| 交付物 | 证据 | 状态 |
|---|---|---|
| 需求基线 | `docs/srs-en/zh.md`；验收表就是上面的基准 | 完整 |
| 设计与架构 | `docs/design-en/zh.md`、`docs/architecture-en/zh.md`、`docs/data-model-en/zh.md` | 完整 |
| 接口契约 | `docs/api-contract-en/zh.md`；`tests/test_api_skeleton.py` 把挂载的操作与表绑定 | 完整（49 个操作） |
| 追溯矩阵 | `docs/traceability-en/zh.md`；十三张图是当前构建（修订 1.6） | 完整；`tests/test_traceability.py` 守行规则 |
| 测试文档 | `docs/test-plan-en/zh.md`、`docs/test-cases-en/zh.md`、`docs/test-report-en/zh.md` | 完整；报告写明跑了什么、跳过了什么、哪些是人工 |
| 演示材料 | `docs/demo-script-en/zh.md`、`docs/demo-kit-card-en/zh.md`、`local/aquavision/deliverables/` 里的打印卡片 | 完整；彩排是 `P4-07` 的事 |
| 运维 | `docs/runbook-en/zh.md`；`scripts/drill_restore.py` 与 `tests/test_drill_restore.py` | 完整；PostgreSQL 部分声明不在范围内，而不是假装通过 |
| 计划与进度 | `PLAN.md`、`PROGRESS.md`；`scripts/check-plan.py` 与 `check-progress.py` 守其形状 | 完整 |
| 提交包 | `local/aquavision/submissions/2026-11-29-final/`，含 `MANIFEST.md`、哈希与 `checks.txt` | **缺陷：构建于 `5e4ca7e`，必须在冻结提交上重建（`P4-15`）** |
| 源码归档 | 该包内的 `git archive` | 随提交包的缺陷 |
| 发布标签 | `v1.0.0-demo` | **尚无：`P4-15`，按设计在彩排之后** |

## 四、本次自审发现的缺陷

1. **AC-07 重拍标记**——验收清单里未覆盖，归采集模块的下一项任务。
2. **提交包是快照**——它写的是 `5e4ca7e`，而代码树已经前进；要在冻结提交上重建，在那之前不能当作最终版提交。
3. **发布标签还不存在**——`P4-15`，按设计要等 `P4-07` 的彩排。

其余行没有无法解释的。待人工的数量是范围声明，不是缺陷清单。

## 五、本页不做什么

它不声称存在课程评分表，也不把待人工项算作通过。它是 `P4-16` 现在依据的书面基准；若课程之后给出
评分表，本页按其重写，而不是就地打补丁。
