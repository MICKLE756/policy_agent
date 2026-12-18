---
name: mi08-0-landscape
description: 'MI08 国家政策版图：建立或更新国家／州的电子烟政策目录、覆盖矩阵、工具家族与深研队列。用于首次建库、查漏、增量发现；由 mi08-policy-expert 调度。'
version: 16.0.0
---

# MI08-0 国家政策版图（v16）

先确定研究哪些政策，再交接逐法深研。目录只核身份、状态、关联、重要性、家族与覆盖，不替代条款解释。读 `references/contract.md`（合同 1.1）与 `references/discovery.md`。

## 执行顺序
- L0 范围：国家、品类、业务环节、截点、模式（baseline／incremental／rebaseline）。
- L1 来源地图：立法、公报／法典、主管机关、执法与法院入口；新闻只作线索。
- L2 覆盖矩阵：主题 × 辖区 × 产品 × 业务环节，状态五分（found／searched_no_match／not_searched／inaccessible／not_applicable）。
- L3 双向发现：矩阵检索 + 引用关系追溯。
- L3f **工具家族**（v16 新增）：把同类工具（名录、口味禁令、一次性结构限制、产地限制、呈现限制、关税）登记为 `instrument_family`，并对每个家族做“全州扫一遍”的轻量检索：只核成法、生效日、资格门槛，不做深研。上一版漏掉西弗吉尼亚、夏威夷名录与夏威夷一次性禁令，正是缺这一步。
- L4 消歧与关系。
- L5 排序（v16 修改）：优先级理由必须包括 **市场暴露**（辖区人口或销量权重）与 **节点临近**（12 个月内生效）；“高影响×未检索”的覆盖格自动成为 P1 缺口（例：进口关税／HTS）。
- L6 冻结目录：Excel＋JSON＋覆盖／来源／变更＋深研队列。

## 交接与验收
交接 inventory_id／version／as_of／content_hash、稳定 ID、关系、家族、优先级、覆盖与研究问题。`scripts/inventory.py seal/validate` 校验结构；结构通过不证明没有漏法。
