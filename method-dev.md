# 国家报告开发契约

本文描述仓库中的 Python 生产入口。研究方法见 [method.md](method.md)，独立使用报告技能时的文件示例见 [workflow.md](skills/country-report/draft-country-vaping-policy/references/workflow.md)。所有命令从仓库根目录执行，代码示例中的 ZX 为虚构国家。

## 入口与依赖

使用 Python 3.10 或更高版本，执行 `python -m pip install -r requirements.txt`。下载器依赖 requests，PDF 提取依赖 pypdf，HTML 解析依赖 beautifulsoup4。PyYAML 用于专家脚本，pytest 用于测试。curl_cffi 是下载失败时的可选回退依赖。

[cli.prepare](country-report/cli.py) 将国家代码转为大写，默认 US，校验字母和截止日期后加载环境并配置日志。包括本地引擎在内的驱动入口都会调用 prepare。帮助命令提前返回，无须密钥。配置和目录以 [core/config.py](country-report/core/config.py) 为准。

- 环境文件按 country-report/.env、根目录 .env 的顺序选择第一份存在的文件，不合并。两者均不存在时 prepare 退出。进程环境已有值优先。Api 需要 OPENAI_API_KEY，读取 OPENAI_MODEL 和 OPENAI_BASE_URL。不要提交真实密钥。
- 下载器读取 HTTPS_PROXY、HTTP_PROXY 等代理配置，FETCH_SLEEP_MIN 和 FETCH_SLEEP_MAX 控制请求间隔。日志按本机日期追加到 logs。
- [runtime.py](country-report/core/flow/runtime.py) 从 SKILL_DIR/scripts 加载 research、stages、render_report 和 check_report。refs 读取 references 下的 Markdown。正式目录只有 [skills/country-report/draft-country-vaping-policy](skills/country-report/draft-country-vaping-policy/)。报告技能的 stages.py 与负责 K0 的 core/flow/stages.py 职责不同。

## 实际调用关系

```text
run.py
  prepare → Api → ensure_k0
  run_stage(a1) → run_stage(landscape) → project_addresses → download_sources
  prepare_evidence(fresh=True)
  截止日早于运行日时，prepare 之后先 reuse_historical_snapshot；当前快照可用且底账截止日不晚于报告截止日则跳过下载，否则硬停。
  run_stage(policy-world) → run_stage(product-implications) → run_engine_with_repair
  produce

drivers/make_report.py → execute(fresh=True)  → run_pipeline → prepare_evidence → produce
drivers/draft.py       → execute(fresh=False) → run_pipeline → prepare_evidence → produce

produce
  compact_context → plan_research → research_all
  专题复审 → integrate → 生成章节包（均在 research_all 内）
  各章执行 draft_entries → plan_figures → 写作及复审
  assess → 按需重做指定章并复评 → 核对复审摘要
  整稿执行 render_report.render → publish
  指定章节直接 publish 已复审的片段
```

[run.py](country-report/run.py) 对第 5 步和第 9 步分别调用，便于在中间执行政策与引擎阶段。两个成稿驱动共用 [pipeline.run_pipeline](country-report/core/flow/pipeline.py)。整稿要求工作区已有 `06_policy-world/law_dossiers.json`、`07_implications/implications.json` 和 `08_engine/mi08_run/run.json`，缺则停止。指定 `--chapters` 的片段仍可只凭事实写作。缺少当前事实时，draft 不会自动切换为下载或全量取证。

### 分步驱动

| 命令尾部，均以 python country-report/drivers/ 开始 | 前置材料及行为 |
| --- | --- |
| `prepare.py ZX` | 准备或复用 K0 |
| `a1.py ZX` | 基于 K0 生成产品结构 |
| `landscape.py ZX` | 基于 K0 生成版图并投影地址 |
| `download.py ZX` | 读取已有 addresses.json，下载原文 |
| `evidence.py ZX` | 只执行第 5 步取证，写入 09_report 和 05_facts/current。fresh=True，可复用 extractions 缓存 |
| `make_report.py ZX` | 从快照取证并成稿，会同时写入当前批次。整稿缺第 6–8 步产物时停止 |
| `mi08a.py ZX` | 使用底稿、版图、产品包和已有事实，支持 --repair |
| `mi08b.py ZX` | 使用 K0、产品包及第 6 步产物 |
| `mi08run.py ZX` | 运行本地引擎，失败时打印处理建议 |
| `draft.py ZX --chapters baseline,duty` | 从当前或旧版事实生成所选章节片段。省略章节选项的整稿缺第 6–8 步产物时停止 |

只执行第 5 步时使用 `python country-report/drivers/evidence.py ZX`。需要按正式顺序跑全部阶段时使用 run.py。程序接口仍为 prepare_evidence(api, country, as_of, fresh=True)。

## 主持阶段与引擎

入口见 [host.py](country-report/core/flow/host.py) 的 STAGES。K0 由 [ensure_k0](country-report/core/flow/stages.py) 调用专家组 prepare。reuse 和 provisional_ready 且未超过 90 天可继续。`refresh_required` 为真时，先把现有 `industry_base.json` 归档为 `stale_baseline_<截止日>.json`，再以跳过美国种子的方式重新 prepare，走 needs_host_ai 生成候选。needs_host_ai 读取 bootstrap_prompt.md、提交候选再检查。候选先写入 `01_k0/bootstrap_candidate.json`。每条主张的 `owner` 必须是注册表 `active_order` 中的专家。其余主持阶段读取技能、协议和输入，要求模型返回含全部输出键的 JSON 对象。JSON 无法解析时带反馈重试，最多三次。落盘后依次执行配置的后处理、校验与注册。阶段状态含输出摘要，candidate_unapproved 表示候选状态。

| 阶段 | 产物位置和文件 | 后处理或校验 |
| --- | --- | --- |
| a1 | 02_a1/a1_bundle.json | compute_matches、validate_bundle。主持提示附带 tagging-v32 与 market-bridge 协议；本阶段交付结构包，不另跑 TAGS.jsonl 深打校验 |
| landscape | 03_landscape/inventory.json | inventory seal、validate。validate 执行合同 1.1：instrument_family、market_weight、family_scan、priority_reason 两项判断；声明 survey 时检查调查配额 |
| policy-world | 06_policy-world 下的 snapshot.json、constraints.json、archetypes.json、forecasts.json、law_families.yaml、law_dossiers.json | cover_law_families 后处理，再跑引擎六键阶段校验：P1 条款不少于 3 条、其余不少于 2 条，非 note 约束不少于政策数一半，逐法档案三段齐全且单部不少于 2000 字节 |
| product-implications | 07_implications 下的 b3_run.json、implications.json、research.json | product_needs validate、needs_v3，并校验 implications.json 的 design_space 与 market_structure |

run_engine 要求 inventory、snapshot，以及 _ENGINE_INPUTS 中的 constraints、archetypes、forecasts、implications、research、b3_run 共六份文件。它将六份输入复制到 08_engine/mi08_run，存在 law_families.yaml 时一并复制，投影 inventory_zh.json，调用 engine.py 并检查 run.json。若 run.json 未生成，或运行前后文件修改时间戳相同，拒绝将旧文件作为本轮结果。所有国家的正式 HTML 都在第 9 步生成。

引擎脚本失败或缺少 run.json 时抛出 EngineQaFailed。全链捕获第一次异常，把错误交给 policy-world 的 repair 参数，随后重新生成 product-implications 并再次运行引擎。缺少前置输入的 SystemExit 不会进入该回路。单独运行 mi08run.py 不调用模型修复。

## 来源与取证

### 档案和下载

[配置读取](country-report/core/config.py) 和 [地址投影](country-report/core/local/addresses.py) 采用简易逐行解析。标量写在顶层，列表使用缩进的短横线，extra_sources 使用块内 JSON 数组。不要依赖复杂 YAML 展开、行内列表或自动去除行尾注释。

- 默认角色为 statute、guidance、regulator、court。扩展角色有 parliament_record、local_gov、enforcement、statistics、survey。未声明 source_map 时默认允许全部扩展角色，有声明时取声明与扩展集合的交集。角色别名 legislature 和 code 对应 statute 和 guidance。
- families 未声明时不限制家族。已声明时保留清单内家族及 unclassified。额外来源与版图来源经过同一过滤，版图在前。
- 地址判重保留文书及版本查询参数，移除片段和常见跟踪参数，对特定法规站点合并视图路径。文件夹用安全化后的 source_id，忽略大小写处理重名。下载前检查清单国家、截止日、来源编号唯一性和目录边界。只有同编号、同 URL、已有正文且 manifest 状态为 extracted 的材料可复用。换编号时重新下载。
- [acquire.py](country-report/core/local/acquire.py) 写入该国当前快照目录的原件、extracted.txt 和 manifest.json。04_intake 包含 addresses.json、download_gaps.json、ledger_sources.json。底账记录顺序编号 s、稳定来源标识 source_id、URL、角色、家族、辖区、日期及 downloaded 或 gap。截止日写入底账，不写入目录名。04_intake 底账是带 sources 的对象；报告目录底账是数组，检查器只读数组。无任何可用下载时退出。下载结束后通过临时文件替换快照根目录的 ledger_sources.json。即使本轮全部失败，也会记录失败清单，防止旧正文重新入选。全链截止日等于运行日时必须下载；截止日早于运行日时由 [sources.reuse_historical_snapshot](country-report/core/local/sources.py) 决定复用或硬停。
- HTML 正文按页面 meta charset 解码，认不出时用 UTF-8。整页时限用尽后，HTML 改走浏览器指纹并轮换；PDF 超时或断连不换指纹。抽出正文为空、明显过短，或含脚本未启用提示且正文不足时，manifest 记 unreadable，下载记入缺口。人工补件只要同编号、同 URL、已有 extracted.txt、read_status 为 extracted 且正文可用，下载会跳过。
- discover 在去重前按快照底账的 downloaded 集合筛选，核对正文存在性、manifest 的 read_status 和 URL。ledger_for 优先读快照底账，原截止日记入 download_as_of，本轮按计划截止日重新判断版本。没有快照底账时回退到工作区底账或计划。

### 两种输入模式

[prepare_evidence](country-report/core/flow/evidence.py) 在 09_report 建立本次工作目录。下载目录用大写国家代码，工作区和发布目录用小写。截止日写入 production.json 和事实清单，不作为 09_report 的子目录名。

| 分支 | 读取顺序与约束 |
| --- | --- |
| fresh=True | discover 读取该国当前快照。底账截止日晚于报告截止日时停止。对 extracted.txt 按原始字节 SHA-256 去重，按文件大小降序装箱，计划写至 04_intake/sources.plan.json。开始时记录来源份数和分块数。同一来源内最多 4 块并行取证，块序号和缓存键不变。每块成功后在 extractions/index.jsonl 追加来源、块号和缓存文件名。每完成一份来源，写入 05_facts/partial。全部成功后写 05_facts/current/facts.01.json 与 manifest.json |
| fresh=False，存在 current | 读取 manifest 中的 plan、sources、not_searched，核对国家、日期和 facts_hash。当前批次损坏时拒绝回退到旧文件 |
| fresh=False，无 current | 读取 05_facts/facts.*.json，找不到批次时尝试 facts.json。优先读取保存的计划，缺计划时尝试发现可用快照。按来源补齐不符合新结构的事实，原文件不覆盖 |

底账可为包含 sources 的对象或来源数组。缺文件时从计划合成。事实可为数组或包含 Facts 的对象。重复 fact_id、找不到来源、计划与底账 URL 冲突、快照摘要改变都会阻止继续。旧记录按编号集合核对，保留原始记录到 legacy。迁移需要可解析的来源和定位，无法自动修复失去出处的事实。

### 事实和来源契约

每条事实含 fact_id、source_id、locator、quote、statement、jurisdiction、product、family、topics、chapters、kind。日期由取证提示要求，事件必须有日期。定位为 L12 或 L12-L15，按一开始计数。有快照时，合并空白后原句必须出现在指定行内。缺快照时只能做格式检查，版本标记为 uncertain。

| kind | 附加字段 |
| --- | --- |
| rule | actor、action、legal_status、conditions、exceptions |
| event | event_type、date、legal_status |
| stat | period、population、denominator、value、unit、method |
| definition | term |
| observation | method |

长原文按约 16000 字符分块，相邻块重叠约 800 字符，行号前缀保持 `L数字|`。新抽取的编号由来源摘要、块序号和块内位置构成。重新切块或改变输出顺序可改变编号。重叠区抽出的相同 locator 与 quote 只保留先出现的一条。每块记录原始出处 origin_id、版本判断 version_status、依据 version_basis、可选 dataset_id 及空批原因。空批次必须给出 gap。统计类事实的 value 须能在 quote 中回查：允许千分位与小数点写法差异、正负号、百分数与比例互换、区间端点、million/billion/thousand/k/m 量级换算，以及英文数词、分数和 one-in-N 写法。value 为数组时逐项回查。coverage.json 对零事实来源写入不采用理由。新提取时存在快照、可确定唯一已知出处、数据集不冲突且有事实的块均核定版本，才能标为 verified。无法辨认时记 unknown，来源审计把它列入缺口，并且不能标为 verified。可解析的来源日期晚于截止日时降为 uncertain。程序不能替代对原文法律效力的人工判断。

### 数据量与批次边界

下表是代码使用的分组条件，字符数不等同于模型 token 数。普通记录按完整对象分组，超大单项可能单独超出目标容量。

| 环节 | 当前行为 |
| --- | --- |
| 计划与取证 | 文件装箱目标 400 KiB。原文按行编号，约 16,000 字符一块，超长单行保留行号分段。旧事实补全每组最多 20 条 |
| 通用 batches | 默认每组约 48,000 个紧凑 JSON 字符、最多 80 条 |
| 第 6 步事实 | 紧凑 JSON 超过 100,000 字符时，去除写作路由字段并合并完全重复的政策记录，保留原文与编号映射。按 48,000 字符、最多 80 条分批，超长单条独立处理。policy_map.json 存摘要和去向，policy_findings.json 供主持阶段使用。其余输入文件按全文读取 |
| 前序线索 | 单文件达到 18,000 字符时按顶层元素归纳问题。统计资料超过 60,000 字符时分批提出候选计算 |
| 专题 | 事实超过 70,000 字符先筛选。保留事实超过 95,000 字符时省去迁移副本和章节路由。按来源交错组批，目标 85,000 字符、最多 100 条。每批独立研究与复审 |
| 章节 | 事实超过 70,000 字符时，请求只携带判断支持项、反证和计算输入。完整章节包仍保存在本机 |

筛选输出 keep 与 excluded 必须互斥且覆盖全部输入编号。长摘要按 30,000 字符分层归纳，每批设置输出预算，每轮检查实际长度及收缩进度。第 6 步目标为 55,000 字符以内，同轮有序并发，逐批校验后原子写入 04_intake/policy_cache。完整事实仍在工作区，归纳结果可能损失语义。跨批证据不能直接拼成未核验的判断，需检查遗漏的关联、继受关系和反证。

## 专题与跨来源判断

[studies.py](country-report/core/flow/studies.py) 读取可用的 core_brief、a1_bundle、law_dossiers、implications 和 run.json。对象中声明的 scope.country 和顶层 as_of 如存在须匹配。前序材料只用于规划，不自动成为事实。缺少范围元数据时仍需人工检查是否混用旧材料。

1. plan_research 生成 country_profile.json。workflow 固定为 staged。topics 包含 id、question、可选 related、leads 和 gap。header 包含 TITLE、COUNTRY_EN、H1_TITLE、HERO_LEAD、COVERAGE、EVIDENCE_BASE。metrics 可用 sum、difference、multiply、ratio、percent，按事实数值在本机计算。
2. research.run 的 packets 阶段审计来源、建立索引、写 packets/index.json 和按专题标识摘要命名的材料包。包包含本专题及 related 事实、来源、适用范围、可计算指标和 revision。
3. 独立研究返回 search、limitations、claims、excluded。判断含 id、topic、type、text、scope、reason、review、chapters、facts、counter。必须有本专题支持，支持和反证互斥。所有未用事实要有排除原因。没有判断的专题须披露 gap。
4. 复审返回 verdict、challenge、finding。通过后保存 studies 和 reviews，绑定 study_hash。分批时仅合并已通过的批次，保留各批复审意见。research.run 的 review 阶段复核版本与证据覆盖，写 claims.json、research_review.json 和 chapter_inputs。整个任务没有可用判断时禁止发布。

| 判断类型 | 特别要求 |
| --- | --- |
| direct | 直接陈述，支持来源须核定版本 |
| synthesis | 核定版本，有 comparison，显式联系独立出处，证据关系覆盖支持项 |
| estimate | 核定版本，引用指标且包含其全部输入事实 |
| disputed | 必须有反证与处理意见，可以使用待核版本 |
| scenario | 可以使用待核版本，明确假设和失效条件 |

非直接判断和分配至 summary 的判断均须有 mechanism、alternative、decision、reversal。有反证时需 resolution。links 每项包含 pair、relation、place、time、object、basis、effect。反证关系只接受 limits、changes 或 conflicts。独立性检查会拒绝未知出处、相同去片段 URL、相同原始出处、相同数据集或相同规范化快照。详见 [stages.py](skills/country-report/draft-country-vaping-policy/scripts/stages.py)。

第 9 步的专题工作副本保留完整引文。若陈述末尾的英文与后续专题词能在引文中连续匹配，且末词夹带解释文字并有已知专题，程序将错位词从路由中移除，原标签留在 original_topics。05_facts/current 仍保存原记录。

同一轮的筛选、归纳、分批研究、反查和综合复读按 REPORT_WORKERS 限流，输出按输入顺序合并。09_report/batch_cache 记录模型、国家、日期、提示和输入绑定的校验结果，研究分批仅在复审通过后复用。显式续跑还会核对章节依据、章审及内容哈希，重新渲染检查，最终执行总审。

大专题有交集时，按专题组合分批共享原句，每批目标上限为 60,000 字符、100 条事实、6 个专题、180 个事实与专题配对。每个专题分别输出摘要、保留编号和排除理由，逐题验证其完整性。综合规划优先采用已复审判断，按专题、问题和证据集合去重，保留依据相同而问题不同的复读任务。

### 跨来源综合与反查

[studies.integrate](country-report/core/flow/studies.py) 使用 packets/index.json 和各专题研究摘要绑定 revision。目录超过 80,000 字符时，已用事实通过判断及支持、反证编号提供，剩余目录仍超限才分组归纳。groups 每项含 question、已知 topic 和至少两个有效事实编号，其中至少一项属于该专题。规划缺口会触发对完整事实库的一轮分批反查，按编号集合去重新组合。research_gaps.json 保留需核实的问题，不自动宣称缺口已关闭。新增外部来源须走本地抓取入口。

每组用原始事实、出处和适用范围重新执行 reviewed_part，只允许 synthesis 或 disputed，无法形成判断时要求说明。integration.json 保存规划、独立研究、裁决与摘要。技能的 stages.collect 校验研究版本、任务数量、复审哈希、判断所属专题及依据边界，合并后由 research.review 统一检查。独立使用旧项目时没有该文件仍可复验已有研究。材料或规则变化后应从生产入口刷新。

## 分章写作与发布

章节顺序由 [模板](skills/country-report/draft-country-vaping-policy/assets/report_template.html) 的 section 标识提取。当前为 summary、industry-baseline、timeline、inventory、structure、duty、features、execution、outlook、needs、dossiers、important-laws、sources。baseline 是 industry-baseline 的命令别名和提示文件名。所选入口去重并保持顺序，空名称和未知标识报错。

- 写作载入 chapter-briefs 对应文件以及 writing-style、components、chart-types、charts。输出包含 title、finding、action、figures 和有实质文字的正文，可使用 body、blocks、pages。自动流程只接受结构化图表。引用使用 `[[claim:编号]]`、`[[fact:编号]]`、`[[metric:编号]]`。
- 本章有判断时必须在 finding 绑定判断，并呈现全部分配项。无判断的非来源章节须在 finding 写出 gap。程序检查 HTML 标签和属性、引用范围、章节 revision、图集和图注，再提交单章复审。通过后记录 chapter_hash，发布前重新比对。
- 整稿先在工作目录生成临时文件。[check_report.py](skills/country-report/draft-country-vaping-policy/scripts/check_report.py) 检查章节顺序、模板脚本和样式、占位、引用、底账、图表、分页和重复 ID。通过后替换候选稿，再逐文件临时写入并替换发布目标。指定章节仅发布片段，生产入口不跑整页校验。对已发布片段可执行 `python scripts/check_report.py --fragments 片段.html`，只检查模板内的章节子集。不提供跨文件事务。
- 发布目录只复制 HTML。独立复验完整报告应针对工作目录内同名 HTML，旁边须有 ledger_sources.json、facts.json 和引用的快照。对照评测和浏览器视觉检查须另行执行。

### 档案、图表与总审

[editorial.py](country-report/core/flow/editorial.py) 负责以下任务。

- draft_entries 对 dossiers 使用全部计划专题，对 important-laws 使用 instrument_id、规则事实和分配至本章的法规来源。优先按文书标识聚合，缺失时依次用有效 origin_id 和 source_id。每项独立写作、复审，至少两个不同标签面板，有事实时必须引用本项编号。单项材料超过 80,000 字符先筛选。结果存入 entries/topics 或 entries/laws。分组数量取决于本地材料。
- plan_figures 在每章写作前生成 figures 和 reason。候选目录超过 80,000 字符时按可比序列分批提图，跨批判断、反证和计算依据另行合组。逐图本地渲染并检查引文，合并相同候选后按编号选图。figure_plans 按章记录结果。程序将计划覆盖到章节 figures，加入独立档案，避免作者重复输出。
- assess 对本次全部片段进行独立评分。引用原句摘要超过 60,000 字符时，按条截取原句并保留全部引用编号，不整批丢弃。总审包超过 110,000 字符时，截取各章正文并保留标题、章审意见和截取后的正文。保存六维原始分、调整分、理由、critical、repair 和片段摘要。分值上限依次为 25、20、20、15、10、10。整稿缺综合或争议判断时比较分至多 4，缺失效条件时洞察分至多 4，无图时图表分为零。整稿判断文本去重后不足两种或缺少议题档案，直接拦截。
- 总分至少 85、无重大错误且 repair 为空时通过。重大错误停止，普通问题按指定章节重新执行 write_chapter 一次。程序限分后低于阈值且未指定章节时重做本次全部章节。复评仍失败不得发布。quality-0.json 和 quality-1.json 分别记录初评和复评，quality.json 记录最近裁决。以当次 production.json 的 quality_score 和 outputs 确认发布范围。单独调用 render_report.py 不会执行远程评分。

## 远程容器与本地职责

[配置示例](country-report/.env.example) 只列出参数，不含凭证。COUNTRY_REPORT_BACKEND 默认 container，显式设置 direct 才跳过容器。两个模式均使用 .env 的模型和服务地址。下载器、HTML 和 PDF 文本提取、证据对账、引擎计算、最终渲染和发布始终在本机执行。

1. Api 创建 [ContainerRunner](country-report/core/remote/container_runner.py)。首次执行任务时从正式技能目录打包 SKILL.md、references、assets 和 scripts，上传技能或追加版本，等待就绪。dist 和 state.json 位于 country-report 下，后者记录服务地址、技能标识和版本。不同进程共享这些路径，避免并发发布。
2. 每个模型任务创建独立容器。每个容器挂载同一明确版本。不同任务使用唯一输入和结果文件名。复审与写作分开，文件系统隔离粒度为单次任务。
3. 主持研究通过 research_text 使用 shell 和 web_search，其余模型任务通过 ask 使用 shell。输入文件包含当前任务的原文分块、结构化事实或提示。服务端须支持 /skills、/containers、容器文件接口及 /responses。只实现普通模型请求的代理无法执行容器流程。
4. 默认后台提交并轮询，服务明确拒绝 background 参数时同步重试，仍绑定容器。任务必须完成并写出唯一指定的 JSON 文件。只下载该结果，普通文本回复不能代替它。列举结果文件时校验分页游标，缺失或重复时中止该次读取。每个任务开始前复核本机技能摘要，运行期间技能变更会中止任务，需重新启动。创建容器遇到网络错误、429 或 5xx 时按 retry_network 重试。容器不可用时对 404、410 或 container_expired 重建并重传一次。其他失败不自动直连。驱动结束时删除本轮容器。
5. 容器缓存键包含服务地址、模型和技能内容摘要。成功时 production.json 的 execution 记录后端、模型及本次容器绑定的技能标识、版本和内容摘要。复用已有事实不会自动重新取证。

## 请求、复用与失败定位

[remote/respond.py](country-report/core/remote/respond.py) 负责联网检索和必要的轮询。轮询前 30 秒间隔 3 秒，之后 15 秒。直连模式的主持阶段传 background=False。主持阶段的 JSON 信封与 [report_model.ask](country-report/core/flow/report_model.py) 一样，格式失败时带反馈重新请求，最多三次。[report_model.ask](country-report/core/flow/report_model.py) 按后端分发独立任务，不串接上一任务的会话。任务校验要求 completed、可解析对象和本阶段契约。格式或校验失败时带反馈重新请求，最多三次。专题和章节的语义复审另允许一次修改。网络错误、429 和 5xx 由 retry_network 默认最多尝试四次，退避 5、10、20 秒。其他 4xx 直接上抛。

| 工作目录文件 | 复用和诊断 |
| --- | --- |
| snapshots、extractions | 原文按内容保存。取证缓存键含模型、规则和输入，复用时再次验证。fresh=True 仍可命中缓存 |
| country_profile.json | input_hash 覆盖规划规则、数据、模型和事实。已有上下文归纳可能在检查哈希前发生 |
| packets、studies、reviews | 研究签名包含材料版本、研究及复审规则和模型。已有研究摘要匹配、裁决通过才复用 |
| chapter_inputs、chapters、chapter_reviews | 所选章每次重新写作、复审。未选章节可能保留旧文件，以当次 outputs 为准 |
| production.json | 取证开始写 intake，成稿开始写 running。produce 捕获异常后写 failed 和 error，成功写 passed、chapters、outputs、facts、cited_facts、cited_sources、figures、html_hash |

取证、引擎或更早阶段的异常可能留下 intake 或上一次状态。先检查本次命令退出码和日志。html_hash 是对 HTML 字符串调用 stages.digest 的结果，片段模式先以换行连接，不是文件原始字节的 SHA-256。摘要用于一致性检查，不提供防篡改签名。

## 验证命令

```sh
python -m pytest -q tests/country-report tests/skills/country-report tests/skills/expert-group tests/skills/legacy
python country-report/run.py --help
python country-report/drivers/make_report.py --help
python country-report/drivers/evidence.py --help
python country-report/drivers/draft.py --help
```

这组测试覆盖临时快照、底账、事实批次、阶段注册、合成引擎输入、独立专题、复审失败、整稿和片段，并收集专家组与 legacy 回归。模型、容器端点和下载使用替身或本地文件。历史 AU 清单、Library 种子和 sqlite、plotly/jsonschema/Pillow/fitz 不在本检出时，对应测试跳过。联调用例 [test_remote_pipeline](tests/country-report/test_container_backend.py) 从地址投影和模拟 HTTP 响应开始，同日更新来源清单，实际解析网页和构造技能 ZIP，模拟技能发布、容器挂载、文件上传、轮询和 JSON 回传。整稿渲染后再跑 baseline，检查未重复研究且原整稿字节不变。另有独立测试覆盖跨批复读、缺口反查、逐法规成稿、低分返工、严重错误与单判断薄稿拦截，并运行合成政策引擎、拒绝旧结果、拒绝缺失的远程文件和重复分页游标。

### 部署环境复核

1. 确认目标服务支持技能版本、托管 shell、文件和搜索工具。使用获准发送的测试材料和独立国家工作区，核对当前下载快照、底账及原句行号。
2. 运行所需入口并检查本次退出码。核对 production.json 的 status、outputs 和 execution，确认容器版本与 state.json 一致。检查 studies、reviews 和 chapter_reviews 对应最新材料。
3. 用工作目录中的 HTML 和配套底账复验整页，再检查发布目录的完整报告。单章重写后核对片段内容和整稿是否保持不变。

离线测试不验证实际端点权限、真实模型效果、联网可用性或真实国家政策准确性。

## 扩展与变更

- 新国家优先增加 profiles 档案、核实来源分类和截止日。不要在通用提示中嵌入示例国家的数值或判断。
- 新专题在 references/research-briefs 添加 Markdown。运行时发现文件名并作为候选主题。规划结果决定实际研究清单，允许没有预设文件的本地主题。
- 新章节同步修改模板、导航、章节提示、章节索引和结构测试。修改图表时同时检查图表规范、渲染器和校验器。
- 修改上游输出时核对 STAGES、_ENGINE_INPUTS、context_files 和对应测试。研究规则或校验逻辑改变后确认旧缓存是否仍适用。样稿和历史问题记录不作为自动化测试输入。
