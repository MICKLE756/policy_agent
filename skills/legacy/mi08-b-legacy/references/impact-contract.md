

# 影响研判接口合同 v1

输入A的mi08-policy-world/1.0。A交付08.1—08.3全部证据与状态，B不得把自己的结论写入A真值层。
输出schema_version=mi08-policy-impact/1.0；run含run_id/as_of/timezone/scope/enterprise_role；policy_input含snapshot_id/content_hash；context_requests/context_packets/analyses/analysis_dependencies/research_requests/report。
context_requests：request_id/question/target_model/variables/scope/priority。根据受影响变量选择，不要求每次全模型都填满。
context_packets：context_id/module/question/artifact_id/artifact_version/read_scope/source_data_end/retrieved_at/jurisdiction/claims/applicability/limitations。claims含claim_id/text/nature。applicability=applicable/conditional/method_only/missing/excluded；缺资料artifact_id=null/claims=[]。
analyses：analysis_id/module/type/title/statement/policy_ids/evidence_ids/conditions/alternatives/refutation/next_test/status。module仅08.4/08.5/08.6；type=insight/mechanism/scenario/decision；status=supported/conditional/needs_review/withdrawn。补mechanism、impact_direction、horizon、product_configuration、tradeoffs、triggers等按内容需要，不作新事实行标签。
analysis_dependencies：dependency_id/analysis_id/context_id/claim_id/usage/rationale；usage=used_fact/used_hypothesis/method_only/excluded/missing。每个有效分析至少一条采用或缺失记录，理由必须说明输入如何改变判断。仅英国数据不能记作美国市场事实。
research_requests：request_id/target/question/affected_analysis_ids/priority/status；target=A/MI06/MI07/needs/competitor/technology/enterprise。A未解决的状态缺口不能被B“补猜”。补证改世界模型版本后再运行依赖节点。
report：title/executive/sections/limitations；sections固定08.4、08.5、08.6，可加专题/附录。每段paragraph包含text/evidence_ids/analysis_ids；table有headers和rows（cells/evidence_ids/analysis_ids）。正文只展示内容与编号来源，隐藏内部IDs。
验证命令：python scripts/impact_analysis.py validate INPUT --world POLICY_WORLD。B引用哈希不一致则标过期，须重审后更新，不可只替换字符串。

详细A合同兼容：哈希追加case_contract_version/inventory_ref/case_dossiers（存在时），保留旧哈希算法。产品需求分析除六状态和预测，还读取完整条款、动态内容、来源边界和缺口；不把目录complete以外项目当已深研。
