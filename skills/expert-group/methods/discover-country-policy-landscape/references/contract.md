# 国家目录合同 1.0

根字段：schema_version=mi08-policy-inventory/1.0；snapshot={inventory_id,version,as_of,mode,scope,content_hash,parent_inventory_id}；policies、sources、coverage、research_queue、changes 为数组。

policies 每行：policy_id（辖区+会期+编号；无编号使用稳定名称键）、policy_family_id、name、official_title、instrument_number（无编号明确填未编号）、session、instrument_type、jurisdiction、authority、status、status_as_of、product_scope、business_stages、relevance、priority（P1/P2/P3）、priority_reason、source_ids、related_policy_ids、discovery_status（verified/candidate）、deep_research_status（not_started/in_progress/complete/deferred）、defer_reason（延后时）、key_dates（日期+性质，未知留空）。

sources：source_id、title、url、publisher、source_type、accessed_at、read_status、permitted_use。官方入口不可读时记录镜像性质，不伪装已核官方。

coverage：coverage_id、jurisdiction、topic、product_scope、business_stage、status（found/searched_no_match/not_searched/inaccessible/not_applicable）、source_ids、query、checked_at、gap、next_action。searched_no_match不是无法规。scope包含included_jurisdictions、excluded_jurisdictions、limitations。

research_queue：policy_id、questions（数组）、priority、reason。changes：policy_id、field、old_value、new_value、reason、source_ids。关联政策不在本轮目录时建candidate条目或在excluded_dependencies说明，不留悬空关联。

国家Excel推荐4表：目录、覆盖与缺口、来源、变更与深研队列。深研完成状态只有验证过MI08-A档案后才能改为complete。

用 python scripts/inventory.py seal inventory.json 冻结哈希，再运行 validate。哈希覆盖除snapshot外全部内容，旧快照保持不变。
