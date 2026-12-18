

# 政策世界模型合同 v1


## 趋势扩展 v2.0

新运行必备outlook_contract_version="2.0"、policy_outlook和handoff.changed_outlook_ids，具体字段见policy-outlook.md。policy_outlook是推断对象，不是新法规/来源/标签；每项政策通过regulation_outlook_ids引用本法独立预测；outlook_scope解释关键条款覆盖。policy_relations连接逐法预测，policy_outlook从这些输入综合；outlook_ids仅指综合关联，不满足逐法覆盖。其证据与监测来源必须存在。历史无扩展快照可读取验证，但不满足新报告趋势验收。
report.sections中08.1含各一个outlook_horizon=short_term与mid_long_term子区块，渲染器从派生对象生成双窗口表。时间使用连续的start_date/end_date；法定排期、程序能力和净效果分别判断。
content_hash在原有8表之外，条件包含存在的outlook_contract_version、policy_outlook、regulation_outlook和policy_relations；无扩展历史快照哈希算法不变。任何趋势修改必须重新seal并交接；B引用未来趋势须保存outlook_id、时间窗口和条件，当前状态仍取policies。


## 必备对象

schema_version固定mi08-policy-world/1.0。snapshot包含snapshot_id、version、as_of、timezone、mode、scope、content_hash、parent_snapshot_id。sources/events/evidence/annotations/policies/policy_findings/coverage/monitor_runs均为数组。report是正式报告内容，不是证据真值来源。

- sources：source_id/title/publisher/url/source_type/published_at/accessed_at/content_summary/read_status/independence_group/review_status。read_status=full/partial/search_only/unavailable；review_status=new/rechecked/retained/unavailable。补read_scope。
- events：event_id/event_name/event_date/jurisdiction/event_kind/match_basis。节点日期未知用null；发布/发生/有效/获取日期分开。
- evidence：evidence_id/source_id/event_id/policy_ids/modules/claim/evidence_nature/jurisdiction/product_scope/regulated_actions/event_date/valid_from/valid_to/locator/verification/representativeness/tags/missingness。modules仅08.1—08.3。新证据tags为空对象，核心标签在annotations。纠错新ID加supersedes_id。
- annotations：annotation_id/evidence_id/core/detail_type/details/review。core仅topic,jurisdiction,product_scope,regulated_actions,evidence_nature,event_type,event_date,event_status。与证据重叠字段必须一致。
- policies：policy_id/title/jurisdiction/topic/provision_scope/snapshot_at/legislative_status/legal_effect_status/implementation_status/transition_status/enforcement_status/judicial_status/current_summary/evidence_ids/next_trigger/completeness/dossier。
- dossier：instrument_type/instrument_number/display_title/summary/timeline/requirements/execution/watch。summary只能总结政策；timeline每项date/stage/detail/kind/evidence_ids；requirements/execution每项title/detail/evidence_ids；watch每项trigger/consequence/evidence_ids。不得包含商业impacts/actions。
- policy_findings：finding_id/module/type/statement/evidence_ids/policy_ids/status；module仅08.1—08.3，type=factual_synthesis/institutional_inference，status=supported/conditional/needs_review；推断补conditions/alternatives。
- monitor_runs：monitor_id/policy_id/last_checked_at/checked_scope/coverage_status/findings/evidence_ids/gaps/next_trigger。coverage_status=changed/no_change_within_checked_scope/partial/not_checked/inaccessible。
- coverage：coverage_id/jurisdiction/topic/status/checked_scope/gaps/next_action。


## 兼容索引与详情（不限制新单法档案）

evidence_nature=document_rule/observed_event/attributed_claim/forecast/commentary/analyst_inference。event_status=observed/scheduled/pending_verification；observed只表示文件或动作出现，不证明当事方主张成立。
event_type=signal/consultation/draft/enactment/effective/amendment/operational/authorization/priority/warning/inspection/arrest/complaint/seizure/decision/payment/remediation/recurrence/lawsuit/motion/stay/market_observation/statement。
旧annotations投影的详情最多5项；完整内容写入case_dossiers，不截断。投影类型：rule(requirement/legal_force/key_dates/parameters/eligibility)，execution(actor_target/action_stage/metrics/case_followup/selection_scope)，judicial(case_id/procedural_status/order_scope/penalty/next_step)，position(actor_role/position_objective/support_barriers)，market(observation/sample_period/comparison/alternatives)，none。


## 交接

handoff包含changed_policy_ids/changed_evidence_ids/unresolved_questions。本Skill不能携带08.4—08.6 analyses/context_packets/企业建议作为政策输入。
content_hash对sources/events/evidence/annotations/policies/policy_findings/coverage/monitor_runs计算规范JSON SHA256；报告措辞修改不改变证据哈希。B保存该哈希、snapshot_id和所用ID。
事实=来源范围内的陈述；制度洞察=跨证据综合；制度机理=解释条款如何进入执行的有界假设。市场销量/产品/企业战略推断属于B。


## 命令

python scripts/policy_world.py migrate-legacy LEGACY --out WORLD
python scripts/policy_world.py seal WORLD --out WORLD
python scripts/policy_world.py validate WORLD [--previous PREVIOUS_WORLD]
python scripts/policy_world.py export WORLD --out-dir DIR
python scripts/formal_report.py WORLD --out REPORT.html [--font-file FONT.woff]
工具不检索、不判法、不自动生成策略。新世界模型先按合同研究写入，再seal与validate。

增量运行必须使用--previous核旧events/evidence/annotations逐记录不被删除或改写；纠错用新ID及supersedes_id，报告和政策当前状态可更新。


## 详细档案扩展 2026-10-24

新运行必须遵循case-contract.md：case_contract_version=1.0、inventory_ref和case_dossiers纳入content_hash。旧八表及annotations保留兼容投影；不再用8标签/5详情限制研究内容。validate --require-cases验证新交付，旧档案可无扩展验证。B须读取详细档案、覆盖和冲突。数据库和JSON为共同来源，逐法Excel与HTML由同一冻结版本生成。
