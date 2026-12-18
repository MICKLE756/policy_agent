

# 单法规证据合同 1.0


## 对象与行粒度

一项政策工具一个档案，保留policy_id、正式名称、编号/会期、版本、辖区、与基础法/修订法/细则关系。一份来源可支持多条主张；一事件可被多来源报道。来源、事件、条款、主张分别建ID。表格一行是一项可独立核验的条款或主张，不是一篇新闻，也不一定是一个完整事件。事件ID用于去重统计，转载归同一independence_group。


## 结构

case.json根schema_version=mi08-policy-case/1.0，包含snapshot、regulations、requirements、dynamic_evidence、events、sources、regulation_outlook、coverage_audit、evidence_conflicts、amendment_links、research_log。snapshot含as_of和case_version。regulations至少一项，指定focus_policy_id；关联法保留身份，但不将本案证据当关联法已深研。

requirements沿用条款表：requirement_id、policy_id、law_name、provision、version、product_scope、business_stages、obligated_actor、regulated_action、norm_type、requirement、conditions、exceptions、operative_from/to、current_status、source_ids、source_locator、legal_force、verification、scope_boundary；参数存在时写值/单位/适用条件。业务环节多选但逐条有原文依据，不继承整法全环节。禁止、允许、定义、豁免、程序、义务分清。

dynamic_evidence：evidence_id、policy_id、law_name、event_id、event_date、event_type、evidence_nature、title、claim、content_detail、source_ids、source_locator、actor、actor_role、stance、stance_target、observed_outcome、analyst_inference、influence_evidence_level、representativeness、scope_boundary、important_node（布尔）、importance_reason、related_requirement_ids、reviewed_at。未知填明原因；不适用明确写不适用。主体多方意见不同拆主张，共享event_id。内容至少回答主体/对象/动作或论点/条件或范围/观察结果；无固定字数下限，不以堆字替代具体信息。

events：event_id、policy_id、event_date、event_label、evidence_ids、source_ids、important_node。重要节点包括提出、关键委员会、修订、两院表决、签署/否决、适用日、实施规则、执行转折及司法暂停。日期区分事件、发布、检索；不确定保留精度，不能编日。

条件字段：表决写机构、阶段、赞成/反对/弃权/缺席（未知为null）、通过结果、票数来源与冲突；修订写before/after、承接条款、提出者与可证实理由；民调写样本、地区、人群、日期、问题、抽样方法；新闻舆情不能冒充代表性民调；执行写主体/对象、行动→裁判→缴纳/整改→复发链、分母与观察窗口；司法写案号、程序和命令适用范围。可放类型专属对象，未发生或无资料记录缺口，不强填。

sources：source_id、title、publisher、url、source_type、published_at、accessed_at、read_status、content_summary、permitted_use、locator、independence_group。读不了原件可以用标明身份的可读镜像，保留待核；搜索摘要不支撑精细条款；未读来源不得充当已核依据。来源可信度、法律效力、代表性和独立性分别判断。

coverage_audit每轴：dimension、status、evidence、gap、next_action。dimension使用十个标准值：身份条款、程序表决、修订承接、人物立场、公众态度、实施资源、执行后果、司法、相关政策、未来研判。没有实质证据要记录已查未见/未查/受限/尚未发生/不适用与依据。research_log记录实际来源、查询、结果；不虚构检索。表决vote对象使用body/stage/result/status及yes/no/abstain/absent（缺失为null）；禁止把缺席改称弃权。重要标记与理由必须一致，历史不一致先列复核项，不静默改写。

regulation_outlook每单元记录baseline、关联条款/来源、short_term和mid_long_term；每窗口有window、judgment、basis、rule_path、enforcement_path、confidence、conditions、counter、trigger。国家快照中仍遵循outlook_contract_version=2.0的逐法→跨法→综合合同；单法简表不得替代该聚合结构。


## Excel与HTML

每项深研政策输出一个.xlsx，建议7表：概览、事件与表决、动态与立场、条款要求、未来研判、来源、缺口与冲突。用途不同才拆表，不为每标签建表。保留全文、ID、来源定位、状态、真实日期；主内容列靠前，来源与技术ID靠后，冻结识别列/表头并筛选。不能仅交CSV或截短内容。HTML同档案直接展开事件、条款、立场与两窗口，默认不需弹窗才能阅读。未读来源和冲突可见。


## 国家快照集成与历史

policy_world.json追加case_contract_version=1.0、inventory_ref={mode,inventory_id,version,content_hash,scope}（direct_case可免目录ID但写scope）和case_dossiers数组。每项档案自带focus_policy_id；快照policies均须有档案，目录未深研项只留inventory_ref，不冒充快照政策。
新增字段纳入哈希，B校验同一哈希。旧八字段和0—5详情仅作兼容投影，完整研究在case_dossiers；禁止旧投影限制新内容。case局部ID用focus_policy_id限定，跨法引用用policy_id+record_id；投影到全局evidence必须分配唯一ID并留映射。
增量新增case版本，旧snapshot不覆盖。沿用记录不改写；更正新ID并supersedes_id。Excel人工修改作为待合并修订，不能无审核覆盖证据事实。程序结构校验只核引用和字段；研究覆盖及解释需人工式内容检查。
