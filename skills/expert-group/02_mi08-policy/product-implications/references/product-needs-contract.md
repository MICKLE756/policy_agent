

# 政策产品需求合同 2.2


## 产品范围门槛

问：谁希望改善什么结果？政策改变何种条件？哪个产品对象能影响结果？如果只能靠行政/运营流程解决，进入背景池。
产品对象含整机/组件/材料/配方的安全与体验、包装标识、内置数字控制、维护/兼容/寿命。与实体无关的名录订阅、合规工作台不在本项目核心范围。缺少已知可行方案不能成为排除需求的理由。
法律直接禁止目标结果时，需求仍可存在，但可满足的产品机会并不成立。保留冲突交下游，不能通过更换机制直接推定合规。必须保留受影响主体原本希望得到的结果，不能仅留下愿意接受合法替代的人群；关闭的是当前可推进的产品路线，不是需求记录。


## 政策归因门槛

核心需求须通过policy-attribution.md：填写policy_delta{trigger,before,after,affected_task,incremental_effect,counterfactual,route,source_ids,conditions}，route为rule_direct/response_mediated/prospective。validation.policy_attribution_review逐项写need_id/verdict/reason。unknown/unrelated政策贡献不进核心；已形成但未证明政策增量的成熟需求移交通用需求库并保留历史记录。


## 全政策覆盖

input_policy_ids中每条必须进入policy_coverage。disposition取mapped / baseline_only / conditional / no_product_need / evidence_gap，写明理由。mapped映射有效need_ids；conditional映射need_ids或held_signal_ids；evidence_gap可映射held_signal_ids；baseline_only映射baseline_ids。政策数不等于需求数。全部覆盖仅指输入政策集合，不是全国穷尽或行为证据充分。
同一任务与结果可合并，保留多政策作用链；不同主体的目标逐行写，冲突不合并成空泛的各方要合规。


## 未来情景

状态分binding / enacted_pending_trigger / draft / official_direction / analytical_scenario。每项future_scenarios有id/title/basis/source_ids/assumptions/trigger/counter_scenario/time_horizon；用need_ids、held_signal_ids或baseline_ids至少一项有效映射，不为填need_ids造需求。
推导句：如果X，则原满足方式Y受限，主体Z更需要结果R。当前证据支持R不等于X必然发生；单一辖区不等于全国，个案授权不等于通用批准。允许前瞻需求假设，不编已发生行为。正文须显示scope.future_horizon及每个情景的time_horizon，不得固定为12—24个月；承接A双窗口时保留短期和中长期的边界与触发条件。


## 需求与价值

need_status: supported_in_scope / hypothesis / public_goal / closed。
gap_status: observed / conditional / unknown / covered。
priority: 优先验证 / 条件储备 / 基本要求 / 暂存关闭。
三项独立。先通过need-specificity.md的具体问题门槛，再按结果重要性、政策暴露、剩余差距、多方冲突、持续性写价值理由，置信度另列，不算无数据总分。公共目标与研究主题不能通过排序升格需求；核心需求允许为零。
政策贡献沿用creates/amplifies/removes_solution/transfers_cost/changes_access/unrelated/unknown，并写归因限制；法规变严不证明市场增长。


## 数据合同 policy-product-needs/2.2

继承needs-discovery.md中policy-needs-focus/1.0核心字段；新增：

- input_policy_ids[]：输入政策集合；子集必须由scope说明。
- policy_coverage[]：policy_id/title/status/change/disposition/need_ids/reason/source_ids；baseline_only另有baseline_ids。
- future_scenarios[]：上节字段；为空时解释未来分析为何不适用。
- baseline_requirements[]：id/policy_ids/requirement/product_object/why_not_core/source_ids。
- exclusions[]：signal/reason/disposition。
- needs每项增加policy_ids、time_basis、product_relevance{object,outcome,path,gate="pass"}、stakeholders[]{actor,need,evidence_status}、priority、value_reason、evidence_boundary、brief_direction（可空）。
- needs每项必有product_mismatch{current_product,feature_or_constraint,task,barrier,consequence,basis,source_ids,conditions[]}，具体语义按need-specificity.md。basis为observed/conditional；conditional至少一项明确条件。来源只支持其实际支持的环节，事实/推断及定位写入既有facts/trace。
- held_signals可存研究主题及没有政策增量的成熟需求，后者disposition=transfer_to_general_needs；每项有id/title/policy_ids/reason/missing_evidence/next_validation/source_ids，不参与需求排序。旧记录ID可保留，迁移时保留supersedes或历史指向。
- 复核旧需求并移入研究主题时，保留已有facts、problem、current_satisfaction、stakeholders、trace与stop_condition（有则保留）；报告展开事实、尚缺环节和补证路径，不能只剩“缺证”二字。额外事实和轨迹仍须逐条核引用与蕴涵。
- validation.specificity_review逐条记录need_id/verdict/reason。所有核心需求须有pass及实质理由；hold项移到held_signals。程序检查字段及去向，语义由独立复核步骤完成，不能把程序通过写成需求已证。
- solution必须为null。brief_direction最多两句，不含详细工程参数或上市承诺。
- scope必须有coverage_boundary、stop_at、future_horizon。
- 来源去重，模型是索引和先验，不能自证需求。validation记实际完成检查和缺口。


## 报告版式

结论与优先需求→全政策覆盖表→逐项需求卡→未纳入政策核心的条目及去向→未来情景表→基本要求/排除项→来源与方法边界。简单产品方向单独短表。
卡片：标题/一句需求/现有产品特点→具体任务受阻及代价→期望结果/政策与情境/事实/各主体需求/已有满足和缺口/价值与证据边界/最小验证。直接展开核心和假设条件，不用弹窗。方法轨迹次要展示，不能把字段字典直接倾倒给业务读者。


## 验收

原政策逐项有去向；纯运营不混入核心；情景条件清楚；有已读现有产品对照；公共目标/研究主题与具体需求分开；需求不预置技术；研究优先级不冒充ROI；未执行的调研明确未执行。脚本只验证结构和引用，人工另审具体问题链及证据蕴涵。旧2.0/2.1可重渲染；必须补全本合同后才可称通过2.2。

## 3.0 增补（v16，兼容 2.2）
顶层新增 `design_space`（B-I）、`market_structure`（B-II）、`ranking`（B-rank）。`needs` 等 2.2 字段不变，作为 B-III。design_space 每项必须有 constraints（约束 ID 数组）；market_structure 每项必须有 archetypes（原型 ID 数组）。
