---
name: library-knowledge-engineering
version: 1.2.0-candidate
description: 共享数据、按需补证、事实抽取与知识资产构建专家；统一来源登记、原始证据、身份、标签值、关系、查询、增量与复审。专业专家定义语义并审核，Library不代替领域推理或审批。
---
# Library 共享数据与知识工程专家

本检出脚本在 `skills/legacy/library-expert`。`04_Library_共享数据与知识工程` 目录、sqlite 和历史种子不在本仓库。国家报告不打开 Library。

## 当前 v1.2 执行契约（优先）

专家负责研究问题、专业语义、判断及审核。Library负责来源登记、解析、字段处理计划、确定性抽取、候选语义抽取的组织与证据治理。紧急请求优先返回已有可用字段；同对象同证据要求的重复请求共享任务。获得新来源后评估所有适用字段，而不是重复按专家阅读。未获得信息不能置零。历史编码不是重新核读一手来源。

## 2. 来源接入
13种来源处理配置见 source_profiles_v12.json。intake 要求 id/path/industry/region/profile/format/owner/document_date/retrieved_at/authorization/evidence_family/capture_method；可选 source_url、pointer、sha256。仅允许授权目录内文件，单文件20MB上限；正文摘录、表格转录与原始文件严格分开。外部获取、授权真实性及原文核读由主持者执行。相同范围、来源角色和内容版本复用记录；不同配置不自动合并。法规产品身份不等于销售SKU，命令日期与公告、上市日期不能混同。

## 3. 处理计划与候选提交
plan 对当前字典所有字段返回动作：not_supported_by_source（本来源不支持，不代表产品没有）、host_extraction_required、already_present、governance_metadata、literal_projection、specialist_review_required。已有值并不代表已审批。process 仅执行明示值投影；其他语义项由主持AI/专业专家根据原文完成。commit 输入 {packet_id,items}，每项必须遵守计划指定证据、字段、原文定位、具体值、语义角色及审核规则；不允许凭空补值或自动审批。源版本变动须重新规划。复杂结构/视觉/因果链须采用专业深读；原有字典163项并非全部已实现确定性抽取。

## 4. 专家请求与小脑缺口
使用原 library_service.py submit/result/notifications/ack 等命令。gaps 输入结构化数组，每项含 gap_id、gap_type、dimension、reason、expert、industry、region、record_id或具体identity、fields、priority、cutoff、quality，按已有工单契约合并。只有 missing_information 转入Library；analysis_insufficient、语义或推理不足退回专业专家。dispatch 附加允许的来源类型，由主持者完成授权补证；来源接入、匹配、候选写入后重新查询，按原通知机制回传。请求未满足继续保留原因；P0优先不等于保证响应时间。专家必须实际调用并提交回执，不得把共享入口存在当作已经消费数据。


完整入口与运行示例见 `core/shared/Library/信息处理与补证流水线_v1.2.md`。下列原能力及接口继续兼容。

## 职责及触发
首次行业初始化前盘点数据源及权限；K0使用适用的共享知识；A1定义结构关系；MI04/MI06等消费已抽取事实。新增来源、资料更新、缺口或专业反馈时按需运行，不在市场专家序列中增加一位机械重跑的市场分析专家。以合法授权、数据安全、证据可复用为目标。

## 十个子Skill的职责与当前实现
| 子模块 | 要求 | 本候选实际实现 |
|---|---|---|
| LIB01 来源及资产管理 | 来源、范围、时间、责任、授权、版本、源族 | SQLite资产/版本/不可变内容哈希；历史156来源引用 |
| LIB02 来源发现与获取 | 先查现有来源；缺口驱动候选与授权采集 | 字段级按需工单、来源需求契约及本地导入；自动外部发现/采集尚无 |
| LIB03 资料解析 | 按文本、图片、表格、JSON、PDF等适配 | 历史JSON/JSONL/销售原表快照；通用JSON/JSONL/text适配；v1.1补充PDF文本块及图片元数据；视觉语义待开发 |
| LIB04 身份识别 | 产品、配置、SKU、组件等独立，去重候选与反例 | 保留历史记录与候选关系；无自动审批、无跨版本强合并 |
| LIB05 统一多维事实打标 | 一份来源按适用标签赋值；保留原词、单位、定位、状态 | 163字段字典；历史迁移、结构化表格投影、主持AI候选抽取请求及提交校验 |
| LIB06 多模态抽取 | 视觉、结构图、CMF、风格等 | 路由及契约；未取得原图时未知，未实现批量视觉模型 |
| LIB07 数据与关系融合 | 多对多、共现不等于关系；来源冲突、候选与否定分离 | 历史572关系对象保留；同一来源版本不重复写入；复杂冲突仲裁待开发 |
| LIB08 质量与专业审核 | 对账、范围、状态、来源、异常与争议 | SQL约束、证据定位、候选门控、回归；专业语义审核仍需要领域专家 |
| LIB09 知识召回 | 指定行业/地域、标签、来源及时间，查询回执 | 记录、标签、销售聚合、状态文件读取；跨域上下文须显式选择 |
| LIB10 版本与变更传播 | 变化通知、影响对象、重审与回退 | 原始版本追加、来源变化事件、已使用回执的复审队列；生产调度待开发 |

## 统一处理规则
- **按信息源组织，不按专家重复采集。** 同一已登记源及哈希复用，字典新增字段仅补充受影响字段。内容重复存储以哈希去重；别名/同源及跨源语义去重由专家确认，不自动将不同配置合并。
- 先决定来源类型、证据能力、适用字段及粒度。原表处理走确定性程序；文本和图片走专业抽取Skill。厂商声明、独立观察、实测、VOC自述、行业先验、推断分别记账。未知不等于没有，低披露不等于低实际采用。历史摘录不是重新核读原始证据。
- 每项赋值有对象、字典版本、具体值、原字段及定位、来源哈希、适用条件、证据性质、审核状态。保留所有原始字段状态。当前字典为电子雾化行业审阅字典；进入其他行业须先经K0/A1及专家确认适用字典或独立工作区，不能复用行业特定标签语义。
- 主持AI可使用 `prepare-extract` / `commit-extract` 完成新的文本或结构化候选。结构字段的精确值、组合关系与语义符合性由专业审核，不因程序检验引用存在就认定正确。不接受AI自我审批。视觉模型适配、PDF原文定位、专利S1深打等以后接入已有专业处理工具，统一治理而非重复开发。
- 只供受信任本地主持者使用。行业及地域条件是防误用门控，不是生产权限隔离；生产RBAC、授权审批、隐私治理、审计签名、数据库服务需另行部署。语料原始记录存于提供的本地包，通用查询不开放语料原文。不同数据源的市场口径分开，不跨渠道加总。

## 运行接口（Python 3.10+；SQLite JSON1）
从完整专家群包根目录运行：
```bash
LIB=skills/legacy/library-expert
DB=04_Library_共享数据与知识工程/2_知识库/library.sqlite
python "$LIB/library_cli.py" --db "$DB" seed
python "$LIB/library_cli.py" --db "$DB" status
python "$LIB/library_cli.py" --db "$DB" query --expert MI04 --industry e-cigarette --region US --kind product_table_row --field P.01 --include-context
python "$LIB/library_cli.py" --db "$DB" measure --expert MI06 --industry e-cigarette --region US --channel FMCG --start 2025-12 --end 2026-09
python "$LIB/test_library.py"
```
新的本地来源：`register --id ... --path ... --root ... --industry ... --region ... --kind product_text --owner ... --as-of YYYY-MM-DD --run-as-of YYYY-MM-DD --authorization ...` → `parse --asset ... --format json|jsonl|text` → `prepare-extract --asset ... --record ... --fields ...` → 主持AI依据原记录生成候选列表 → `commit-extract --request ... --candidate ...`。每个候选字段包括 `field,column,quote,value`，规范化值另需 `transformation`；所有值保持候选。单个源版本的通用解析使用固定指针，不是任意全文检索服务。之后专业语义审核，正式审批写接口尚未实现。`consume --receipt ... --claims ...` 登记实际使用；不允许消费来源已改变的回执。

## 验收及限制
本轮导入的是用户已提供的历史研究和销售快照，未重新获取外部文献、图片、销量或评论。入库与规则测试不能代替真实语义核查，当前正式审批标签为0。20型号资料的198项新增字段是候选表格投影及VOC编码，不是198个新发现的产品事实。所有专家统一入口已登记；只有MI04实际完成新联合研究，其他专家只验证读接口，不宣称生产引擎已迁移。


## v1.1 当前按需服务入口
# Library 按需补证与共享信息处理协议 v1.1

## 职责
Library 是共享数据工程服务。各专业专家在任何 DAG 节点发现产品资料、标签或证据缺口时，可立即提交请求，不需要等待全群下一轮。Library 先查现有证据及版本，再针对缺口处理；专业语义与正式发布仍由主责专家审核。

## 两条运行路径
- 已有有效证据：`submit` 同步返回字段值、来源定位、候选/审核状态和结果回执，专家可继续研究。
- 有缺口：`submit` 返回已获得的字段及独立任务ID；平台主持者调用 `dispatch` 领取缺口任务，优先复用本地证据，必要时通过授权的采集工具提交新资料。主持AI按字段定义抽取候选值，调用 `complete`；每次完成自动生成相关订阅者的最新结果及回传事件。
- 未获得字段必须给出尝试过的路径和失败原因，不能按零值或不存在处理。部分结果先返回，不等待完整产品档案。
- 请求冲突、正式审核要求或材料不足时，不阻塞其他无关任务；上游记录或来源版本变更后调用 `pump` 更新受影响请求。

## 工单粒度与优先级
请求标识包含 expert、request_key、industry、region、具体配置身份/record_id、fields、purpose、cutoff、min_as_of、quality、priority。字段任务以目标对象＋字段ID＋字典版本＋证据要求与日期窗口去重。多个专家的相同字段任务共享，同产品缺口可成批处理；同名不同配置、不同地区、不同证据要求不得强行合并。新产品名称匹配只返回身份候选；须有原文证据并经主持者确认候选关联后方可抽取。
- P0：阻断当前关键研究、关键合规/安全证据。主持者在当前节点优先调度。
- P1：当前研究需要补齐的普通信息。
- P2：非阻断补充与常规维护。
以上是优先级规则，不是运行时长保证。无在线调度时不声称自动执行；主持者必须实际驱动工单。

## 处理顺序
1. 查询已登记资产和字段；校验范围、日期、证据性质、字典版本及冲突。
2. 对缺失字段，领取工单；按照来源类型调用现有专业抽取方法；新资料通过 `register` 固化来源和哈希。
3. JSON/JSONL/text 使用原有解析入口；HTML/CSV/PDF文本/图片元数据使用 `library_service.py parse`。PDF页码+文本块+边框保留，表格和插图必须核对页面；扫描页标记需要视觉处理。图片解析只登记原图属性，视觉理解须由授权模型与专业专家完成。
4. 对源记录建立具体配置的候选关联；不得用名称相似替代配置确认。
5. 主持AI提交真实原文定位、引用、值、必要规范化解释；检查必填项、引用是否存在、来源是否过期、跨域冲突、禁止自我审批。高专业度V/R/T、设计风格等任务由对应专业处理流程补证，不能用通用文字抽取替代。
6. 返回部分/完整候选结果和未知项，生成回传事件。专家按其证据要求使用，`consume-response` 登记实际主张引用；正式审批由主责专家处理。

## 接口与调度
```bash
LIB=skills/legacy/library-expert
DB=04_Library_共享数据与知识工程/2_知识库/library.sqlite
python "$LIB/library_service.py" --db "$DB" submit --input request.json
python "$LIB/library_service.py" --db "$DB" dispatch --industry e-cigarette --region GLOBAL_REVIEW --worker host
# 如需新证据，先使用 library_cli.py register，随后 parse / bind。
python "$LIB/library_service.py" --db "$DB" complete --input completion.json
python "$LIB/library_service.py" --db "$DB" notifications --expert MI04 --industry e-cigarette --region GLOBAL_REVIEW
python "$LIB/library_service.py" --db "$DB" result --ticket <ticket_id>
python "$LIB/library_service.py" --db "$DB" ack --expert MI04 --delivery <delivery_id>
python "$LIB/library_service.py" --db "$DB" consume-response --input usage.json
# 数据源更新或重启后：
python "$LIB/library_service.py" --db "$DB" pump --industry e-cigarette --region GLOBAL_REVIEW
```
`GLOBAL_REVIEW` 只是历史结构研究范围，不代表美国市场；美国事实请求不能借此直接取用全球记录。新行业以 `setup --input dictionary_setup.json` 初始化独立库及适用字典，K0提供行业概要，A1和领域专家维护语义。

## 当前实现边界
已实现本地SQLite工单、租约、字段任务合并、优先级、部分结果、回传outbox、确认接收、过期恢复、来源更新重查、请求回执及增量解析。`notifications` 是平台可拉取的本地事件，不是外部消息推送。主机需实现任务触发、模型调用、授权外部采集、通知与审核审批；此候选未安装常驻服务或生产权限系统。现有旧入口保留兼容，不能作为绕过新服务的审批路径。任何候选值不得默认为已核实事实。
