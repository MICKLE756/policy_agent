

# 输出合同 mi08-policy-opportunity/2.1（兼容2.0）

字段属于推理对象，不是每条新闻的标签。UTF-8 JSON。


## 顶层

schema_version；run {run_id,as_of,timezone,scope,enterprise_role,decision_horizon}；
policy_inputs [{snapshot_id,content_hash,path,scope}]；
sources,claims,context_packets,policy_changes,gaps,mechanisms,design_space,candidates,competitor_scenarios,scenarios,opportunities,portfolio,research_requests,trace,report。
各表ID唯一，引用必须存在；无资料列表可空并解释，不填假内容。


## 来源与主张

sources: source_id,title,url,publisher,published_at,retrieved_at,source_type,read_scope,limitations。
claims: claim_id,text,nature(fact/insight/mechanism/hypothesis),source_ids,scope,limitations。来自A另有policy_ref {snapshot_id,evidence_id}。fact必须有来源。企业营销性能不是独立实测。
context_packets: context_id,module,artifact_id,artifact_version,read_scope,status(used_fact/used_hypothesis/method_only/missing/excluded),claim_ids,scope,limitations。missing须artifact_id=null/claim_ids=[]；公开包不能假称内部模型。


## 推理对象

policy_changes: change_id,title,goal,rule,execution,future,scope,design_variables,claim_ids,counterfactual。
gaps: gap_id,title,adult_segment,job,scenario,desired_outcome,current_solution,baseline_satisfaction,policy_change_ids,sacrifice,claim_ids,alternative_explanation,falsifier,confidence。
mechanisms: mechanism_id,title,change_ids,gap_ids,chain(有序字符串数组),lag,alternative_explanation,falsifier,claim_ids。
design_space: dimension,options(字符串数组),reason,claim_ids。
candidates: candidate_id,title,gap_ids,configuration(键为设计维度的对象),benefit,sacrifice,engineering_conditions,legal_status,claim_ids,baseline_comparison。
competitor_scenarios: scenario_id,title,classification(legal_innovation/interpretation_uncertain/explicitly_illegal/hypothesis),retained_value,changed_attribute,adoption_conditions,regulator_response,signals,company_response,claim_ids。
scenarios: scenario_id,title,assumptions,triggers。


## 机会

opportunities: opportunity_id,title,kind(改进型/新形态候选/已有形态增长/能力或平台),novelty_reference,gap_ids,mechanism_ids,candidate_ids,claim_ids,status(hypothesis/validation_candidate/conditional/established/rejected),why_now,counterfactual,selection_reason,hard_constraints,scenario_assessment,product_definition,validation,refutation。
scenario_assessment每行 {scenario_id,result,reason}，result=holds/conditional/fails/unknown。
product_definition必须有 target_user,scenario,job,value_proposition,configuration,non_goals,benchmark,ctqs,legal_boundary,tradeoffs。
ctqs每行 {metric,definition,baseline,target,target_status,verification,claim_ids}；target_status=legal_limit/measured/proposed/to_measure。无值null/待测；暂定值显式标注。
validation数组每行 {question,method,decision_rule,required_inputs}；写什么结果改变决策，不只写进一步测试。
refutation写使机会失效的事实，不只是风险名词。


## 布局/轨迹/正文

portfolio: action_id,opportunity_ids,layer(整机/组件/平台/验证能力/渠道依赖),priority(现在验证/条件储备/观察/不推进),action,deliverable,trigger,stop_condition,capability_gap。
research_requests: request_id,target,question,affected_ids,priority,status。
trace: node_id,inputs,recall,outputs,checks,gaps；覆盖B0—B9，保存简洁决策依据和反证，不要求私有思维链。
report: title,subtitle,executive(段落数组),sections(08.4/08.5/08.6),limitations。
段落{text,claim_ids}；section含id,title,paragraphs，可加tables[{title,headers,rows[{cells,claim_ids}]}]及subsections。
08.5渲染器自动直接展开机会卡、指标、验证与情景；08.6自动展开portfolio。正文由研究者写成正式分析段落。


## 命令

python scripts/opportunity_analysis.py validate INPUT --world WORLD [--world WORLD2]
python scripts/opportunity_report.py INPUT --out REPORT --evidence-csv EVIDENCE
校验检查字段/引用/A哈希/定义/轨迹，不证明事实和因果。先校验后渲染。


## 2.1 发现记录（新增四个对象，不给每条新闻加标签）

顶层discovery包含：

- questions: [{question_id,question,policy_change_ids,initial_hypothesis,alternatives,discriminating_evidence,search_plan}]。
- updates: [{update_id,question_id,prior_position,claim_ids,new_position,change_kind,decision_consequence}]；change_kind=strengthen/weaken/reframe/reject/unchanged。
- branches: [{branch_id,question_ids,proposition,policy_delta,baseline,claim_ids,update_ids,disposition,reason}]；disposition=promote/research_only/reject。
- coverage: [{area,searched,used,limitations}]；文字/列表记录读取和覆盖，不以全部filled作为完整研究证明。
每个opportunity新增discovery_basis {branch_ids,baseline_expectation,new_information,policy_delta,selection_effect,remaining_explanation,claim_ids,gate}；gate同disposition。正文重点机会只用promote，research_only须清晰标研究线索。
顶层checkpoint_directory为运行检查点目录（相对JSON文件）；由research_checkpoint.py实际生成receipts.jsonl和封存JSON。交付时一起保存，最终审阅核文件哈希与先后。
2.1允许opportunities为空，须有branches的否定/未升级依据及完整08.4—08.6。空机会不是校验错误。

阶段绑定：B0保存run_id及snapshot {snapshot_id,content_hash}；B2/B3/B6阶段中分别保留questions/updates/branches（可在discovery内）。最终定稿后执行research_checkpoint.py --directory DIR --bind-analysis INPUT，生成analysis_binding.json，记录最终文件哈希、运行身份、A版本及所采用对象的阶段哈希。新修订新增对应节点封存再重建绑定，旧阶段不覆盖。验证器核绑定与最终JSON相容，不证明定向搜索前冻结或语义正确；这些需查看实际时序与独立评审。


# B2 需求发现接口补充（v8）

新运行须先形成 policy-needs-focus/1.0 需求产物，再进入产品机会。完整模式以 need_discovery_ref 记录该文件/持久身份、run_id、版本或内容散列；候选机会保留 need_ids，指向其中的需求。旧2.0/2.1数据可读取，不得因此声称已运行新的B2协议。旧完整模式校验器并不自动验证外部需求文件，需另运行 needs_focus.py validate 并人工核对机会与需求对应、来源适用及剩余差距。不得用一张新的需求卡替代缺失的原始证据。
