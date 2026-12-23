

# 国家目录合同 1.0

根字段：schema_version=mi08-policy-inventory/1.0；snapshot={inventory_id,version,as_of,mode,scope,content_hash,parent_inventory_id}；policies、sources、coverage、research_queue、changes 为数组。

policies 每行：policy_id（辖区+立法体例标识+编号；美国用「辖区+会期+编号」，他国按本国立法体例；无编号使用稳定名称键）、policy_family_id、name、official_title、instrument_number（无编号明确填未编号）、session、instrument_type、jurisdiction、authority、status、status_as_of、product_scope、business_stages、relevance、priority（P1/P2/P3）、priority_reason、source_ids、related_policy_ids、discovery_status（verified/candidate）、deep_research_status（not_started/in_progress/complete/deferred）、defer_reason（延后时）、key_dates（日期+性质，未知留空）。

sources：source_id、title、url、publisher、source_type、accessed_at、read_status、permitted_use。官方入口不可读时记录镜像性质，不伪装已核官方。sources 以官方来源为主；**调查与行业监测（source_type=survey）在 `method.md` 5.5 与该国 `source_map` 声明 survey 时准入**——非官方性质不构成拒绝理由（publisher 照写、source_type=survey），只喂行业基线与执法效果对照，不支撑「现行规定」。新闻与行业评论仍不进 sources（2026-12-16 统一口径）。

coverage：coverage_id、jurisdiction、topic、product_scope、business_stage、status（found/searched_no_match/not_searched/inaccessible/not_applicable）、source_ids、query、checked_at、gap、next_action。searched_no_match不是无法规。scope包含included_jurisdictions、excluded_jurisdictions、limitations。

research_queue：policy_id、questions（数组）、priority、reason。changes：policy_id、field、old_value、new_value、reason、source_ids。关联政策不在本轮目录时建candidate条目或在excluded_dependencies说明，不留悬空关联。

国家Excel推荐4表：目录、覆盖与缺口、来源、变更与深研队列。深研完成状态只有验证过MI08-A档案后才能改为complete。

用 python scripts/inventory.py seal inventory.json 冻结哈希，再运行 validate。哈希覆盖除snapshot外全部内容，旧快照保持不变。validate 执行合同 1.1 字段与高影响未检索队列。国家报告主持阶段另传 `--require-survey`，检查调查来源配额。

## 合同 1.1 增补（v16）
- policies 每行新增 `instrument_family`（directory／flavor／disposable／origin／presentation／tariff／other）与 `market_weight`（辖区人口或销量占比，来源写入 sources）。
- `priority_reason` 必须包含市场暴露与节点临近两项判断。
- coverage 中 `topic` 或 `business_stage` 属于高影响清单（关税／HTS、即将生效的下层辖区法、准入门槛）且 `status=not_searched` 的行，validate 要求在 research_queue 中有 P1 条目。
- 新增 `family_scan`：每个家族一行，记录扫描的辖区范围、日期、已发现辖区、候选辖区与未扫辖区；单一辖区国家每个家族仍给全国一行，不虚构下层辖区。
- 档案声明 survey 时，`source_type=survey` 不少于 6 项，并覆盖用户规模与使用率、设备与一次性占比、青少年使用、非法市场与查获、渠道与价格；确不可得的主题在 coverage 写 searched_no_match 与实际检索词。
