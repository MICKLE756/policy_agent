# 判断协议：事实、洞察与机理（共享 Skill · 专家群统一）

来源：MI04 Skill v1.0 规范 06；《专家 Skill 架构规范 v1.1》第 07 节。所有专家共用，渲染与入库前逐条校验。

| 类型 | 准入定义 | 必填字段 | 不应写入 |
|---|---|---|---|
| 事实 fact | 直接观察或可复算；写明对象、范围、时期、单位、分母、来源；厂商说法保留“宣称”身份 | evidence 或 computation、scope、as_of | 把缺失当 0；把宣传当实测；把当前配置当历史已验证；在事实句子里夹带解释 |
| 洞察 insight | 多个事实经推理形成新的、有业务含义、可证伪且范围明确的判断 | supporting、reasoning、business_meaning、boundary、falsification | 复述数字；“需要更多数据”；“应再画图”；泛泛结论 |
| 机理 mechanism | 原因经中间过程产生结果 | supporting、causal_chain、conditions、rivals（≥1）、prediction、minimum_test、status | 只给合理故事；用同期相关宣称因果；为每个对象硬填一个机理 |
| 预测 prediction | 下一期数据可以证伪的判断 | 阈值、校验时点、依据 | 无法证伪的表述 |

规则
1. 谁写什么：代码只产出事实，以及能用已有数据检验预测的候选机理；洞察与其他机理由主持人撰写，人工审后发布。
2. 字段不全不发布：渲染器与入库前校验字段与引用；不全的不显示，并在质量检查中列出。
3. 摘要不升格：首页与摘要只压缩正文已成立的结论；候选机理在摘要中仍标“候选”。
4. 机理状态：candidate_unvalidated（候选·未验证）／partially_supported（部分支持）／supported_relation（关系已支持）／refuted（已否定）；状态由可区分预测的观察结果决定，随新数据更新。
5. 口径用词：只有单位确认为数量时才称“销量”；否则称“原指标”。已匹配子样本（W/A）与全样本下界（W/S）分别给出。
6. 重要判断的研究循环：初始判断 → 至少一个实质竞争解释 → 两者预测的差异 → 最能改变判断的新证据 → 保持／收窄／拆分／替换／撤回。不得事后虚构补证过程。

主张 JSON（主持人撰写，放在 runs/<category>/agent_notes.json 的 claims 数组）：
```json
{"id": "I-01", "kind": "insight", "q": "Q6", "section": "s2", "title": "…",
 "supporting": ["F-FEAT"], "reasoning": "…", "business_meaning": "…", "boundary": "…", "falsification": "…"}
{"id": "M-01", "kind": "mechanism", "q": "Q7", "section": "s3", "title": "候选机理：…",
 "supporting": ["F-PARAM"], "causal_chain": "A → B → C", "conditions": "…", "rivals": ["…"],
 "prediction": "…", "minimum_test": "…", "status": "candidate_unvalidated"}
```
