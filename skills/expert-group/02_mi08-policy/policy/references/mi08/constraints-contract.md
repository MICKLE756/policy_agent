# 约束记录合同 1.0（A4c，单写者）

约束记录是“条款 → 产品属性”的桥：把已核条款写成机器可判定的规则，供可售矩阵（T1）、日历（T2）、设计空间（B-I）使用。它是研判产物，由 A4c 单一节点写入 `constraints.json`；代码只执行，不解释法律。

## 字段
| 字段 | 含义 |
|---|---|
| id | `C-<家族>-<辖区>[-行为]`，稳定 |
| jurisdiction | 辖区代码：国家级用国家码（UK/DE/FR），州/省级用下层码（US 用州两字母码）；中央/超国家层（US 联邦、EU TPD）另在 `central`（旧名 `federal`）按准入状态给 |
| family | directory／flavor／disposable／origin／presentation／tariff／tax… 与扩散表同名 |
| kind | `prohibit`（条件成立即禁止）、`gate`（须具备资格，资格内为“有条件”）、`condition`（须满足某手续，如列入 UTL）、`note`（候选或未生效，不进入矩阵） |
| actions | manufacture／import／wholesale／retail／online |
| effective_from | ISO 日期；`current` 表示现行但起始日待核（必须在扩散表注明） |
| when / logic | 本体属性条件；`logic: either` 表示任一属性命中即成立（如加州 AB 762），默认全部命中 |
| unless | 豁免条件（如 MGO 豁免） |
| ambiguous_if | 属性取值为“待核”时判“未定”，不得猜 |
| allow_access / condition_label | gate 放行的准入状态（用 `market_access` 取值）；`allow_fda` 是 US 旧别名，等价于对 `fda_status` 的放行 |
| certainty | deep／catalog／new／candidate；candidate 一律写成 note |
| refs | 政策 ID、新增检索项 ID 或来源 ID，用“；”分隔，必须可回溯。用本国政策 ID（美国示例 `US-CA-…`；英国 `UK-…`，他国按本国编号体例） |

## 规则
1. 只能使用共享本体（references/shared/product-ontology.yaml）的属性与取值；要用新属性先改本体并通知 MI04。
2. 一条条款可产生多条约束（不同行为、不同日期分开写），一条约束可引用多条条款。
3. 定义的连接词（“任一／全部”）必须以成法原文核定，并在 note 中写出原文关键词。
4. 未生效、被暂停、仅候选的工具写成 note，在扩散表中可见，不进入矩阵。
5. 中央/超国家准入不写成下层辖区约束：中央列（`central`，旧名 `federal`）按 `market_access`（US 旧数据用 `fda_status`）单独给出，避免把“执法低优先”误写成“可售”。单一辖区国家（UK/DE/FR）的中央层与国家级可同码，仍分字段，不混写。
