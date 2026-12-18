

# A5b—A5d：从逐法规研判到综合趋势


## 研究顺序

A5b读取目标、六状态与执行证据，先完成逐法规判断；A5c研究相互作用；A5d综合。报告可以先显示综合，但不能以已写综合倒填各法。
预测单元为“法规/政策文件＋关键条款”。遇到不同对象、触发日期、主管机关、司法约束或机制，按足以改变未来判断的差异拆分；不为每个小条款造对象。政策的outlook_scope说明全部重要条款和拆分理由。每项政策至少有一个独立预测，不能仅引用全局outlook_id。


## A5b：六步

1. 固定本法基线：版本、现行义务、六状态、地区/对象/行为及证据时效。既有法律稳定也可以是预测结论。
2. 提炼变化机理：公共目标→本法工具及实施缺口→有权限的主体/程序→执行依赖。明确推动依据及阻力；未知能力标未知，不能杜撰反对者。
3. 短期1—2年：写“从什么状态→预计到什么状态”，分别写规则变化与执行变化。已定排期是预测依据；节点清单本身不构成分析。复核历史状态能否继续沿用。
4. 中长期默认3—5年：识别运行反馈、制度稳定或工具重构。不得把短期改写一遍；没有方向证据时说明不足，以及为何无法外推。不给伪精确概率和通过年份。
5. 对每个窗口给成立条件、延迟/反向情景、修正触发及其对判断的影响。例如“正式法院命令暂停该条款→下调落地置信度”；仅“跟进新闻”不合格。
6. 分别评价方向与时点可信度。高置信排期不代表高置信覆盖率或净效果。移除法规名仍适用于多部无关法规的空泛预测需重写。


## A5c：关系分析

从逐法对象中找：reinforcement（工具强化）、cumulative_gate（门槛叠加）、dependency（前提依赖）、tension（工具/目标张力）、divergence（辖区或范围差异）。每条关系写作用机制、适用范围、实际含义、成立条件和反证，不把主题相似等同相互影响。冲突是司法待决还是分析者判断必须明确。无重要相互作用时允许空数组，但记录relation_scope_note。


## A5d：综合

每个综合趋势必须指向input_forecast_ids与input_relation_ids，且有synthesis_delta解释综合新增认识。核对所有重要逐法方向被综合采纳、作为稳定底座或在综合范围说明中排除；禁止由一个辖区推全国、由一项授权推全品类放开。综合不能提高底层证据未支持的确定性；共同目标不等于相同工具。


## 派生数据合同 v2.0（不增加新闻八标签）

顶层outlook_contract_version="2.0"，保留policy_outlook综合数组，新增regulation_outlook、policy_relations。

regulation_outlook每项：

- forecast_id、policy_id（单一）、title、provision_scope、jurisdiction、as_of。
- outlook_status=change_expected/stable_baseline/insufficient_signal；baseline={statement,evidence_ids}。
- drivers/barriers：非空数组，事实依据须在本对象的证据中。未知可直写，不虚构。
- short_term和mid_long_term：window/start_date/end_date、from_state/to_state、judgment、basis_type=scheduled/official_signal/conditional_inference、evidence_ids、rule_path、enforcement_path、direction_confidence/timing_confidence=high/medium/low/insufficient、confidence_basis、conditions、counter_scenario、revision_trigger、monitor_sources。
每个窗口至少有一条直接属于本法的证据；其他政策可补机制证据，但不能只有跨法引用。稳定判断仍写两窗口；中长期证据不足不等于未来不变。
时间默认短期从截点至两周年；中长期次日至五周年，两窗口连续。用户另定须在合同说明。政策保存regulation_outlook_ids及outlook_scope说明条款覆盖。outlook_ids仅是向上追溯综合，不能满足逐法覆盖门。

policy_relations每项：relation_id/title/type/forecast_ids（至少两个独立单元，来自至少两项政策）、mechanism/implication/conditions/counter_condition/evidence_ids；可加jurisdiction。不得以空关系凑数。

policy_outlook保留v1字段（outlook_id/title/jurisdiction/policy_ids/as_of/drivers/barriers及两窗口），新增input_forecast_ids/input_relation_ids/synthesis_delta。每个综合至少两个政策预测；仅一部法的专属判断留在档案，综合通过解释主题联动纳入。两窗口字段除from_state/to_state外与逐法相同。综合policy_ids必须等于输入预测涉及政策的集合；关系的参与预测必须在输入内。

handoff新增changed_regulation_outlook_ids、changed_relation_ids，继续changed_outlook_ids。增量更新：证据/六状态变更→重判受影响逐法→重判关联关系→重判综合→给B传递变化ID。历史v1允许读取，但不能作为v2新运行通过。
content_hash条件纳入新派生数组，B的绑定算法保持兼容。


## 来源与质量门

核法案原文/版本、审议与配套、官方计划、资源/系统、法院命令、监督审计、执行反馈及相反信号。新闻是线索，无法回到原件须限制用途。未取到预算、结果或最新司法命令，明确影响哪一个预测，而非把缺口当零执行。
先逐法，再关系，再综合；保留稳定/不足项。拒绝逐法预测完全复用全局句子、跨政策相同两窗口判断、只有日历、草案算现行、到期算执行、查扣算净效果。脚本检查ID/覆盖/引用/日期/完全重复；人工还要核语义差异、条款和判断是否具体，以及综合是否越过底层依据。
报告每部法直接显示基线、推动/阻力和两个窗口的结论、规则与执行、条件/反证/修正、置信度；综合只展示主题结论并链接底层档案。八标签保持不变。

## v16 说明
逐法研判（A5b）沿用本文件；综合趋势（A5d）改用入口 Skill 的 `references/mi08/outlook-v3.md`：在本文件的要求之上增加可能性档位、证伪检查日与业务含义，且两个窗口不得复用同一组条件。
