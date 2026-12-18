# A1 v2.2.0 · 共享产品结构与市场桥接协议（开发候选）

## 版本边界
技术深打仍采用 S1 v3.2/S1-0.5，不被市场字典 v1.2（163个逻辑字段、36类设计风格）替代。A1只负责其结构对象及平台语义；MI04负责产品配置身份和市场侧字段；MI06负责独立的测量口径。企业工程平台、供应商技术平台、行业组合平台及产品实例分别建ID。研究记录ID不能充当SKU。历史154条观察为审阅区，不是154个唯一型号，不是正式A1发布库；记录与候选词表存仓库根 `data/a1/market-bridge/`（已移出本包，见 docs/method.md P1）。

## 模式与调度
- 首次建库 full：B1–B6，六路召回、证据标注、覆盖审计、语义复核、发布门禁。旧工况与技术同级依赖继续按上一轮冻结快照。
- ensure_snapshot：市场调度前置检查域、地域/版本适用范围、证据日期、标签和平台合约版本、状态及哈希；已有有效发布快照直接读，不重跑B1–B6。
- incremental：新品或未决关系按受影响范围补证。MI04提交候选而不直接修改合约；MI06提交未映射身份/统计口径问题给MI04。
- refresh：审阅候选、冻结新版本、计算变更影响；回写在下一轮吸收。无有效快照时可生成候选研究报告，不得标为已确认平台或正式份额。禁止用缓存的过期状态冒充当期结果。
- 刷新触发：新结构/反例、界面或必要条件冲突、源材料版本变化、下游无法匹配、经批准到期复查；不强制每次MI04运行时重做全行业。有效期限由管理者设置，未设时标明策略缺失，不自行认定永久有效。

## 三个层级及六路召回
L1基础拓扑，L2行业/系统组合平台（可交叉），L3子系统/组件/界面；原 prototypes.level 保持 system/subsystem/variant，另用 market_layer 与 object_type 表达用途，不重写旧ID。B1建立分类维度与反例矩阵；B2同时检查市场观测、品牌历史目录、结构反向、专业社区、技术/创新资料、地区版本六路来源，样本池区分常见、近期、历史、利基、边界和留出。B3逐配置/实施方式提取对象、端点和证据。B4依据必要关系归纳并运行匹配；行业名称、功能和体验可辅助命名，不能替代结构事实。B5按必要字段/关系、平台候选、界面、组合界面、跨产品比较独立验收，未匹配不直接新增平台。B6发布独立的工程快照与市场投影视图。

## 关系层契约
继承 CMP/STR/IF/PLT；REL/COMB/IFG 单独记录。S.28–S.35 与 L.08 使用 v1.2 字典。每个节点、边、界面、组合记录独立ID、同一配置/实施方式边界、source_ids、locator、kind、reason、confidence、状态；多成员组合需保留成员、关系、界面及共同条件。局部结构相似只作比较关系，不代表兼容或整个系统相同。NEW 词条进入 A1 审批，未审核不强制归并。公开产品资料中没有工程细节可标未知；不从属性共现补画关系。工程S1入库仍必须经过正式S1验收；市场结构事实不因未有TRIZ记录而被删除，但不得冒充正式S1记录。

## 计算准入 v2.2
- `kind` 为 product_fact/manufacturer_disclosure/patent_disclosure、source_ids 非空且来源 original_read、locator 非空；推断、假设、历史迁移、冲突不准入。来源声明仅支持其限定范围，专利不是上市产品采用证据。
- 关系必须 support=source_stated，端点同样本且自身有证据；实体属性须独立语义核查。若规则带 condition 则精确匹配，不合并不同条件。
- facet 优先 value_in 精确枚举。兼容 contains_any 只按精确值匹配，不进行子串匹配。经审核规范化值需 normalization_reviewed=true；否则只读原值。unknown/null/冲突不满足任何必要条件。负向原子必须有来源支持的 assertion=explicit_absence 与 absent_targets，且逐个覆盖规则目标。不能由规则 explicit=true 或资料沉默推断否定。已确认状态与程序不一致须降级或补证，不允许人工静默覆盖。
- 计算器只检验必要原子，不检查资料真伪、适用性、全行业覆盖或分类准确率。发布还需人工审核同版本/条件/来源、组合成员及实际适用范围。历史候选不能自行升级。

## 下游输出
发布清单 `snapshot_id, schema_version, domain, scope, as_of, dictionary_version, contract_version, vocab_version, evidence_version, review_status, content_hashes, supersedes, unresolved_count`；市场投影包括 platform_id/version、层级、必要条件及缺口、产品配置ID、关联证据ID、confirmed/conditional/unresolved、适用地区。结构不推导法规授权；MI06另审核SKU、渠道、时间、指标与分母，不直接把重叠平台加总。市场投影没有验证过的统计映射时不得发布平台份额。
