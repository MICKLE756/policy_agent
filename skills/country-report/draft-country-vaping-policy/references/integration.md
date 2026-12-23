# 综合研究

从全部批次、专题、未使用事实和反证中寻找互相制约的判断。优先连接分属不同批次的义务与例外、法规与执行、目标与实际结果。按证据编号选出需要重新读原句的组合。地域、期间、行为主体、产品定义和统计口径不一致时写清限制。避免把共同变化当作因果。

规划返回 {groups:[{question,topic,facts:[编号]}],gaps:[具体缺口]}。topic 取已有专题，facts 至少两条，含本专题支持、潜在反证和需要补读的排除项。单个组合聚焦一个决策，避免重复原判断。无可靠联系时解释原因，不制造联系。

复读阶段仅依据组合原句生成新判断。写出规则如何改变成本、渠道、设计或风险，给出替代解释、可观察的触发信号和推翻判断的条件。只输出 synthesis 或 disputed 判断，按影响分配至摘要及相关章节。无法确认时逐条说明排除原因及 gap。

## 落盘

分阶段模式在各题 reviews 完成后，可以把综合结果写入工作目录的 integration.json。文件不存在时，收集步骤只合并各题判断，不报缺文件。生产流水线会写出该文件。独立执行若要纳入综合判断，按下列字段落盘。

- revision 等于对专题清单和各题 study 计算的摘要，须与收集时的现稿一致。
- plan.groups 是规划返回的组合。results 与 groups 等长，顺序对应。
- 每项 results 含 study、study_hash 和 review。study_hash 是该 study 的摘要，review.verdict 为 pass。
- study.claims 的 topic 等于对应 group.topic，facts 与 counter 不得超出该 group.facts。
