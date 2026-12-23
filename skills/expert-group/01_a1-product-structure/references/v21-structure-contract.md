> **v2.2优先规则**：必要条件门控已更新，旧文中沉默否定、文本子串及支持类型的描述仅供历史阅读。以 [市场桥接协议 §计算准入](market-bridge/protocol.md) 为准。

# v2.1 结构可比性、平台合约与同级协作

v2.0提出“用关系而非部件名形成平台”，但实体角色全部写成“组件或功能部件”、34条关系用了25种自由文本谓词，必要关系是自然语言句子，因此“confirmed”无法被检查。v2.1把这条原则落成可计算的结构。

## 1. 受控角色与谓词（B3）

- 每个实体给 `role`（取自 `assets/vocab.<domain>.json`），原名留在 `name`；必要时给 `attributes`（如发热元件 `form`、导液介质 `material`）。
- 每条关系给受控 `predicate`，原文谓词留在 `source_label`，限定细节写 `qualifier` 与 `condition`。
- 词表缺项时新增词条（定义、例子、提出样本），并回查旧样本；不得为了凑词表把不同关系压成同一谓词。

## 2. 必要关系模式与匹配计算（B4）

`prototypes[].required_patterns` 是原子条件列表，每个原子三选一：
- `{"type":"relation","from":{"role":..,"attrs":{..}},"predicate":..,"to":{"role":..,"attrs":{..}},"either_direction":false}`
- `{"type":"entity","role":..,"attrs":{..},"min_count":1}`
- `{"type":"facet","dimension":..,"value_in":[..],"negate":false}`。旧写法 `contains_any` 只作为精确值别名，不做子串匹配。

`scripts/compute_matches.py BUNDLE.json` 对每个样本×平台计算：全部原子满足→confirmed；部分满足→conditional；均不满足→evidence_missing。结果写入 `matches[].computed`，与人工 `status` 不一致时列入 `coverage.match_disagreements`，由B5逐条裁决（改标注、改模式或改结论），不得静默覆盖。自然语言 `required_relations` 保留用于阅读。

三条防误判规则（来自v2.1首轮演示的分歧）：
- **沉默否定封顶**：`negate:true` 的字段原子只由“资料未提及”满足时，结果最高为conditional。确认否定要求样本字段 `assertion=explicit_absence`，并且 `absent_targets` 覆盖规则目标。规则上的 `explicit:true` 不能单独证明否定。
- **标签推出的关系不计**：关系标 `support: source_stated | label_inferred | ai_inferred`。由产品标签推出的关系（如“薄膜陶瓷芯”→膜与陶瓷耦合）不满足必要关系原子。
- **优先实体/关系原子**：字段文本匹配会被否定句误触发（“不能据此确认网片”含“网片”）。字段原子只用于生命周期、容量等本身就是字段的条件；形态与拓扑用实体/关系原子。字段已核读但未建实体时，B5补标实体而不是放宽模式。

裁决记录写入 `coverage.match_adjudications`（decision：compute_revised / pattern_revised / human_downgraded / annotation_completed / keep_human），保留的分歧在 `match_disagreements` 中标 `accepted:true` 与理由。

## 3. 平台流程路径模板（B4/B6）

每个整机或关键子系统平台给 `flow_templates[]`：`flow`（liquid/air/pressure_balance/power/heat/information）、`chain`（角色序列）、`interfaces`（相邻角色间的密封/连接界面）、`supported_by`（支持该链条的样本ID）、`status`（sample_supported/partially_supported/generic_assumption/unknown）。
- 链条只能用受控角色；样本未披露的环节标 `unknown`，不由品类补全。
- 这些模板是机理库“通路”槽位、失效库故障树结构和A2场景条件的入口。

## 4. 用户任务与产品状态（B4）

整机平台给 `user_tasks`（取自词表tasks）与 `product_states`（取自词表states），每项标 `applies`（yes/no/conditional）与依据。A2据此决定旅程任务和CTQ适用性；不再由“开放式/封闭式”名称推断。

## 5. 平台合约（项目入口）

`platform_contracts[]` 是下游各库引用的“目标平台”定义：
| 字段 | 说明 |
|---|---|
| id、name | 稳定ID与中文名，例如“大容量明油一次性（棉/陶棉复合）” |
| system_id | 整机平台 |
| subsystem_rules | `required`/`allowed`/`excluded` 子系统ID及理由；`required` 项可带 `alt_ids` 表示“任选其一” |
| axis_values | 合约轴取值：容量档、油仓可视、芯材、补液、电源、启用方式等；阈值未知时写定义与null |
| tasks / states | 适用的用户任务与产品状态（继承整机平台，可收窄） |
| flow_templates | 引用的流程模板，标出未知环节 |
| anchor_samples | 最接近的样本与差异 |
| unknowns | 影响下游的结构未知（例如气路与压力平衡） |
| downstream_refs | 引用方：技术树平台约束、A2范围轴、机理库骨架、失效库平台、A4组件目录 |

合约变更发新版本；下游只引用合约ID与版本，不各自重写目标平台。

## 6. 问题导向补证（B2/B5）

当A2给出重点CTQ时，按CTQ→维度映射加深相关维度的召回与标注（漏液：storage_feed、air_pressure、interfaces、coupling），并在覆盖表单列这些维度的已知/未知；与当前问题无关的维度不强求补齐。

## 7. 同级协作

A1是第六个同级专家（共享层collaboration-protocol）。只读上一轮冻结快照，登记 `peer_inputs`；回写为 `writebacks`（proposed）。
| 来源 → A1 | 用途 |
|---|---|
| 技术树 | 专利实施例中的结构路线（尤其气液平衡、密封接口）作为技术端召回线索与候选子系统 |
| A2 | 重点CTQ决定加深哪些维度；未满足需求提示新架构 |
| 机理库 / 失效库 | 关键界面与通路遗漏（只作检索线索，机理假设不写成结构事实） |
| A4 | 可制造结构与组件实现 |
| A1 → 下游 | 平台合约、流程模板、任务与状态、组件角色表 |

从其他库导入的候选子系统标 `origin: peer_candidate`，在A1有样本支持前不得确认。

## 8. 反模板与独立性

- 字段理由、关系理由、平台理由、四项评估在各自集合中逐字相同不超过30%。
- 至少20%样本标 `role: holdout`（不参与初始归纳，用于B5增量匹配），或在B5说明为何不能设留出集。
