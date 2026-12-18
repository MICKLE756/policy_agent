# 输出契约 v2.0
保留v1.0根字段以读取旧图鉴；新增字段使分层归纳与覆盖可审计。UTF-8 JSON；对象ID唯一，引用必须存在。

## 共同字段
root: schema_version、title、scope、sources、samples、prototypes、cards、coverage、runs。
scope: text、as_of、mode、geography、exclusions、classification_version。
sources: id、title、url、kind、locator、scope、root_evidence_id、read_status（original_read/inherited_summary）、access_date。
confidence用高/中/低/未知，必须reason和source_ids；限定陈述置信度不是准确率。

## v2 必需字段
dimensions: id、name、definition、required（bool）、applies_to、seed_or_discovered、source_ids。
samples: id、name、unit_type（product_model/patent_embodiment/supplier_platform）、status、signature、source_ids、confidence、reason、facets、evidence_unit、role（seed/holdout/boundary）、market_scope。
facets为dimension_id到对象映射；每必查维度都存在。对象含value（unknown时null）、state（known/unknown/conflict/not_applicable）、kind、source_ids、locator、confidence、reason。not_applicable解释；conflict保留双方。known只指明确披露部分。
evidence_unit描述型号代际或专利实施例/段落，不混合不同实施例当真实产品。
entities: id、sample_id、name、role。样本局部对象，跨样本同名组件不是同一实体。
relations: id、sample_id、from_id、predicate、to_id、condition、kind、source_ids、locator、confidence、reason。from/to引用同样本entities。
kind: product_fact/manufacturer_disclosure/patent_disclosure/inference/assumption/unknown/conflict。

prototypes保留id、name、definition、required_relations（字符串数组）、variants、exclusions、sample_ids、source_ids、confidence、reason、status。
新增level（system/subsystem/variant）、parent_ids（可空，禁止循环）、subsystem、assessments（existence、independence、typicality、adoption各给说明）。
matches: id、sample_id、prototype_id、status（confirmed/conditional/evidence_missing/rejected/combination）、reason、source_ids、missing_relations。confirmed缺失关系为空；匹配确认不表示量产验证。
classification_decisions: id、sample_ids、decision、level、reason、evidence_ids、next_action；decision=existing_instance/variant/new_subplatform/new_system/combination/insufficient_evidence/revise_taxonomy。
coverage: summary、gaps、unmatched_sample_ids、dimension_counts（逐维度4状态计数，按samples计算）、cross_checks、not_searched。
runs: B1—B6分别id、inputs、queries、evidence_ids、decisions、outputs、gaps、status。
可选upstream_refs、old_to_new、validation_status；后续模块回写只作提案。

## 卡片
cards: id、prototype_id、title、summary、claims、images、modules、paths、variants、gaps。
claims: id、text、kind、confidence、reason、source_ids。
images: role（appearance/internal/schematic）、status（available/missing）、relation（corresponding_product/manufacturer_system/analogous_patent/analyst_schematic）、caption、source_id、path。available文件须存在；missing需reason。专利caption包括公开号、图号、PDF页及对应范围。子系统可用宿主外观但说明关系。
taxonomy可无cards；full/cards至少一张代表卡且每卡有外观与内部槽位。代表卡数不等于平台数，报告制卡覆盖。
格式检查不能证明提取真实、聚类正确或技术有效；不得用校验代替原文核读。

## 可移植图证
交付JSON时，将available图片保留相对路径或写入embedded_data_url（data:image/...;base64,...）。无配套资产文件时应嵌入图片；校验与渲染可使用嵌入数据。不要只交付失效的本机绝对路径。HTML保持自包含。

## v2.1 扩展（schema_version 2.1）
- entities增加role（受控）、attributes；relations增加source_label、qualifier，predicate取受控词。
- prototypes增加required_patterns（见v21-structure-contract.md）、origin（a1_samples/peer_candidate）；整机平台增加user_tasks、product_states、flow_templates。
- matches增加computed{status,satisfied,missing}；coverage增加match_disagreements、ctq_focus{ctq_ids,dimensions,known,unknown}、holdout_note。
- 新增platform_contracts、legacy_option_map（旧选项→新平台）、peer_inputs、writebacks、round、vocab_version。

## v2.2 增量
新增结构与市场桥接协议：`references/market-bridge/protocol.md`。工程根契约沿用v2.1，schema_version=2.2启用新门控与独立关系层。对确认实体补kind/source_ids/locator；新增structures/interfaces/combinations/interface_groups/comparisons为独立集合，关联同配置对象ID，保留状态及来源。候选保留历史版本，发布需独立审核。
