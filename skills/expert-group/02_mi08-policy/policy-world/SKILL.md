---
name: mi08-a-policy-world
description: 'MI08-A 逐法证据与政策趋势：逐法采集条款、程序、执行、司法与六状态，做逐法两窗口研判；把条款写成约束记录；做工具家族扩散研判与 outlook-v3 综合趋势。由 mi08-policy-expert 调度；指定单法可直接深研。'
version: 16.0.0
---

# MI08-A 逐法证据与政策趋势（v16）

v15 的证据流程全部保留（A0—A9、六状态、十轴、逐法先于综合、证据不可改写、supersedes）。合同与方法见 `references/case-contract.md`、`references/contract.md`、`references/research.md`、`references/policy-outlook.md`、`references/report.md`。

## v16 新增与修改
- **A4c 约束记录（单写者）**：把已核条款写成 `constraints.json`，属性只用共享本体；连接词（任一／全部）以成法原文核定。合同见入口 Skill `references/mi08/constraints-contract.md`。
- **A5e 扩散研判**：对每个工具家族判断下一批跟进州与资格门槛分化；使用 AI 先验做排序时标注。见 `references/mi08/diffusion.md`。
- **A5d 综合改为 outlook-v3**：正面判断、可能性档位、最早时间、证伪条件与检查日、业务含义；两个窗口不得复用同一组条件。见 `references/mi08/outlook-v3.md`。逐法研判（A5b）仍按 `policy-outlook.md`。
- **报告**由入口 Skill 渲染（报告契约 v16）；逐法档案折叠呈现，重复边界说明只写一次。

## 执行
A0 合同 → A1—A4 取证与核验（逐法并行）→ A4c 约束 → A5—A7 方向／六状态／执行 → A5b 逐法研判 → A5e 扩散 → A5c 关系 → A5d 综合（单写者）→ A9 冻结。
脚本：`scripts/case_contract.py`、`scripts/policy_world.py`（validate／export／migrate-legacy）、`scripts/outlook_contract.py`、`scripts/formal_report.py`（旧版式，仅兼容）。v16 校验由入口 Skill `validate.py` 执行。

## 国家报告生产路径
`country-report` 第 6 步直接交付引擎六键：`snapshot`、`constraints`、`archetypes`、`forecasts`、`law_families`、`law_dossiers`。该路径不建立、也不校验 v1.0 世界模型。落盘后先由 `cover_law_families.py` 补归族，再运行 `scripts/validate_engine_stage.py <工作区>`。独立使用本技能、需要八表世界模型时，仍走 `policy_world.py`。

## 发布给市场及渠道研究的事件
凡有日期比较、政策效果或跨专家交接，按 [条款与执行事件](references/dated-enforcement.md) 区分法律节点、过渡安排与实际行动。输出带适用条件的事件及证据定位，供市场和需求专家比对。
