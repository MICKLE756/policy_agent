# GPT 技术创新专家群 · 共享深打协议 v3.2 / S1-0.5

**生效范围**：本包内新建、增量及存量补标。此协议优先于旧60列、v0.4 S1、历史 v3.1 试点或按需TRIZ回写的冲突描述；旧机器字段不删，仍作兼容投影。不是替换原文或旧证据；每个新增断言单独追溯版本。实际部署需更新运行器及共享库接口，未部署时不得声称已生效。

## 原则与运行顺序
- S0/P0：验证公开号、文献版本/DOI、来源身份、全文范围与哈希；隔离串档、摘要替代全文、不可得图表，保留未读清单。
- P1：按文献版本、实施方式/实验组切分原文；保留逐字段证据、原始段/权项/图表/页、原始语种，禁止把历史分析笔记冒充原文。保留原表、反例及试验边界；不得设定证据片段硬上限。旧证据复用但必须记录其实际来源与阅读范围。
- S1a/P2a：直接改动、直接作用、协同、上游依赖、下游正影响、下游负影响、约束、测试上下文；组件/材料/结构/界面/微观相/功能模块/工艺设备统一作为对象，但物质输入不冒充成品组件。对象关系为起点—谓词—终点，绑定同一实施方式与条件；通路、功能、物质/能量/信息流、接触/连接/装配/空间/时序逐项检查。背景提到但不参与的对象单列；未经证实的间接影响进入候选，不强行枚举全BOM。
- S1b/P2b：每个干预独立记录正负CTQ、护栏、真实对照、单位、方法、时间/工况。变化量与绝对值分开，作者主张/直接实测/归纳/推断分开。具体因果节点X/M/Y/C是本链角色；同一变量在不同链可担任不同角色。边保存方向、条件、证据、竞争解释、因果缺口。允许原文主张、证据支持、部分链、待验证假说；不得以未隔离中介为由不提取有依据的部分链。
- S1c/P2c：逐节点及边映射具体→抽象，保留作用方向、功能、物理条件、尺度、时序、状态及失效边界。抽象问题、功能、动作、机制签名、抽象结果；不得从通用机理反填原文；不允许整条路线共用模板冒充逐件因果链。
- S1d/P2d：对已出现方案进行**逆向**TRIZ映射：40原理（实际动作、依据、前后、置信）、39工程参数与实际技术矛盾、同一载体同一参数的物理矛盾、实际分离方式、功能/资源/科学效应、改动类型和系统层级。所有维度必回应，不要求硬填；没有充分证据则明确无/不适用/待核/弃权。原理映射是研究者归纳，不等于发明人使用TRIZ；不得把建议原理或矩阵推荐写成实际体现。物场及76标准解、矩阵推荐、迁移、进化趋势等由S2/S3/S4专家深化，不阻塞有证据的基础逆标。
- S2+：机理验证、材料工艺能力、失效、成熟度、跨行业适配、TRIZ正向创新独立回写，不覆盖证据事实。历史 S3/S4 可继续深化，不能代替 S1d。
- AU：候选、局部语义复核、已核事实及正式S1发布分别计数；原文获取率、每维度状态覆盖、对象及边召回率、抽象映射、TRIZ语义准确率、合理弃权率、证据身份、重复模板、同族变体与多工况混用分别验收。无金标准不得声称准确率。抽取完整性、因果验证程度独立评价。

## 状态与数据契约
以 `source_id+source_version+unit_id` 作为唯一粒度；family用于去重，论文与同源专利试验不能重复计证。每条事实或归纳至少一个证据ID，原文ID不得跨文献/实施例混用。源文献与目标平台适配分开。每条关系保存对象ID，不能仅存共现。旧词表保留兼容，行业扩展单独版本，找不到词汇使用 NEW+原词+候选父项+库，不强塞电子烟词。

新 S1 记录：`schema=tagging-v32/1.0`，`source_id/source_version/unit_id/family_id`，`source_identity_verified/read_scope`，`objects/relations/ctq_impacts/causal_nodes/causal_edges/abstract_nodes/abstract_edges/abstract_mapping/triz_principles/technical_contradictions/physical_contradictions/separations/functions/resources/scientific_effects`，`responses` 覆盖每个维度，`stage`。每个条目含唯一 `id`、`evidence_ids`、`nature`、`condition`、`confidence`，映射含 `concrete_id/abstract_id`，边含 `from/to`；TRIZ含 `mapping_type=actual_reverse`（与建议单独保存）。

合法回应状态：`supported`、`partial`、`not_stated`、`not_applicable`、`abstain`、`not_read`、`unavailable`、`pending`。所有非 supported 必有具体原因和后续动作（不适用/原文确无可合理说明无需后续）。`not_read/unavailable/pending/partial` 使记录不能计作完整正式S1，允许保存在候选隔离区。源证据至少 `id,source_id,source_version,unit_id,locator,text,kind`；文献级证据可显式 `unit_id=shared`，复核时判断适用范围。`kind=title_only/historical_note` 不可单独支持正式S1。`nature=author_claim/measured/derived/inferred/contradicted`，绝不以作者声称替代验证。`stage=reviewed`仅单人复核，`stage=release_ready`需要完整阅读、证据核验和全部维度闭环，不代表因果已验证。校验通过只说明结构门禁，不代表真值或穷尽覆盖。

## 执行发布
1. 保存新记录、证据、旧记录索引及补标账。用 `python3 references/tagging-v32/validate_v32.py formal --records TAGS.jsonl --evidence EVIDENCE.jsonl --expected-index UNITS.jsonl` 验收，其中 UNITS 为完整待发布实施方式键清单，每行 source_id/source_version/unit_id。错误必须补齐或降级，不得跳过。候选执行 `candidate --records candidate_records.jsonl --evidence 证据片段.csv`，只能产生候选审计。
2. 旧60列、技术树及旧库导入前必须通过对应新记录门禁；原有数据库可保持原结构，通过独立sidecar保存新字段，消费专家按相同稳定ID/实施方式关联。共享 evidence-store 未完成新字段适配前，不得称已正式写入新库。用 `run_shared_v32.py` 或已加门禁的 `run_shared_v04.py`；该旧库迁移不能替代S1新契约入库。
3. 同一批由审核专家检查完整待发布清单与旧导入记录的匹配、样本原文/图表及多标签召回。金标准初始目标：身份/引用100%，相关对象/原文因果边召回≥90%，抽象映射/TRIZ准确率≥85%；这些是待验证门槛非已经达到。规则候选不计正式深读。
