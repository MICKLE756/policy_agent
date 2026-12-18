# policy 开发契约（代码接口与实现口径）

> 本文件是 `method.md`（白话方法文档）的代码层附件：接口签名、阶段注册表、机检阈值、路径字符串与历史迁移对照。**改代码以本文件与代码 docstring 为准；改方法口径先改 method.md 再同步这里。** 2026-12-17 自 method.md 拆出（用户拍板 B 方案：方法文档白话化，代码细节另立）。

## 1. 主持层接口

代码在 `country-report/core/flow/host.py`（单一入口，不分散到各阶段）。

```text
host.run_stage(country, stage, as_of, api, repair=None) -> {信封键: 产物路径}
host.run_engine(country, as_of) -> run.json 路径
```

- 阶段注册表 `host.STAGES`：每阶段声明 `expert`（A1/MI08）、`skill`（技能包路径）、`dir`（阶段目录）、`refs`/`extra_refs`（喂给模型的协议）、`inputs`（工作区相对路径；K0 提要是 `01_k0/core_brief.json`，不在工作区根，P29）、`outputs`（信封键→文件名）、`post`（落盘后回填脚本）、`validators`（校验门禁）、`state`（登记的状态文件）、`brief`/`contract`（阶段提示与输出契约）。
- **模型阶段**（a1、landscape、policy-world、product-implications）：喂技能规则 → `search_only` 联网 → 解析 JSON 信封 → `_write_outputs` 落盘 → `_run_scripts` 先 post 后 validators → `group_entry.receipt`/`register_state` 登记。产物不过校验即失败，不进下一阶段。
- **脚本阶段**（`run_engine`，第 8 步）：不调模型。集齐第 6、7 步五份 JSON＋snapshot＋版图＋需求包进 `08_engine/mi08_run/`，版图英键经 `inventory_zh()` 投影，依次跑 `engine.py` → `render.py`。
- `repair` 参数：校验判出缺陷后的定向重跑，只修缺陷、保持其余 ID 稳定。
- 模型上下文必须有该包 `SKILL.md`＋stage 指定的一两份协议（按包内 SKILL.md 的「哪个阶段读哪份 reference」），不是只调脚本让模型读代码里写死的提示。

### 1.1 输入预算口径（P1 修复后）

`_read_inputs` 全量口径：单文件预算 400K、目录逐件全读（总预算 800K，超限按件比例截断并逐件标注，不再首件吃满、余件整件丢弃）；目录内 `<32hex>-X` 副本有同名干净件时跳过。「分批读取再合并」的多调用架构属厚化轮子步拆分（注释留痕）。**禁止固定小预算只读首文件前 N 字符、其余标「余下截断」**（2026-12-16 实测 12K/36K 预算使步 6 只见 facts 的 2.2%）。

### 1.2 门禁与缺口

`expert-group/group_entry.py` 只做工作区门禁：`prepare`、`commit`、`context`、`receipt`、`register-state`。主持层和 `run.py` 调用这些函数，不另写一套。`context` 返回「输入已备好」（`input_prepared_not_expert_run`），研究由主持层做。

- 不按 `active_order` 跑 MI04、MI06 等封存专家；需要它们的市场状态作输入时 `context` 显示 `unavailable`，主持 AI 写缺口，不用模型记忆补。
- 美国电子烟有底稿种子时 `prepare` 走 `reuse`（成稿标明历史底稿）；英法德无同范围底稿停 `needs_host_ai`，第 1 步生成候选再 `commit`。不把美国底稿拷进别的国家。
- **缺口落盘、链路不停**：输入未备时该阶段把缺口声明写进阶段产物（带缺口字段的结构化文件），链路继续；下游按缺口口径处理。只有校验器判失败或门禁拒绝才硬停。第 8 步 snapshot 缺位硬停（引擎无输入可跑）。

### 1.3 MI08 入口包（第 8 步）输入契约

`policy/scripts/engine.py` 输入：`--snapshot`（A 阶段冻结快照）、`--inventory`（第 3 步版图）、`--needs`（B 阶段需求包），外加运行目录下 `constraints`、`archetypes`、`forecasts`、`implications`、`research` 五个 JSON。`archetypes`/`forecasts` 由步 6 产出，`implications`/`research`/`b3_run.json` 由步 7 产出。缺哪份停在哪步报缺口。MI04 市场结构快照（`--mi04`）缺位时暴露度只给受禁人口占比，该维度写缺口。

- **辖区轴**：按美国州层实现（`state_tiles`、`render_map`）；英国无「州」层，辖区维度留空写缺口，不硬套。
- **法规族**：包内 `spec/law_families.yaml` 是美国族；步 6 按本国研究产出 `law_families.yaml`（含 `stages`/`families`，覆盖版图全部条目）落工作区；运行目录 `mi08_run/law_families.yaml` 存在时引擎优先于包内默认。归族覆盖是机械可算量：信封落盘后 post 钩子 `cover_law_families.py` 按版图 `policy_family_id`/`business_stages` 补漏项（只增不改，同 A1 `compute_matches`「模型不自证」口径）；未分类 ID 不猜，留给 Q-STAGE 门禁报出。
- **snapshot 来源**：新国家首次跑由步 6 冻结产出 `snapshot.json`（`policies[]` 各带 `clauses/events/forecasts/states/lead`）。`migrate_v15.py` 只用于「已有 v15 旧报告 HTML、迁移不重研」，新国家不走迁移。

### 1.4 引擎 QA 厚度门与 repair 回路（P3/P21/P22）

- QA 除结构/追溯/回归检查外含规模感知厚度门：`policies ≥5` 时每部 ≥2 clauses（Q-CLAUSES）；`policies ≥8` 时 constraints ≥法规数一半（Q-CONS）。小输入集（测试 fixture、法栈小的国家）不触发。
- **阶段契约必须写输出规模下限**（门负责拦截、契约负责告诉模型交多厚）：policy-world 每部 P1 法 clauses ≥3、其余 ≥2；constraints 按家族×辖区全覆盖且 ≥policies/2；dossiers 三段齐（hard_conditions/key_dates/penalties）、单部 ≥2KB。product-implications：design_space/market_structure/implications 结构化厚度。
- **repair 回路**：`run_engine` 抛带失败明细的 `EngineQaFailed`（与缺输入 SystemExit 区分）；`run.py:run_engine_with_repair` 捕获后以明细为 repair 指令重跑 policy-world 一次＋product-implications 随动，再进引擎；二次拦截上抛硬停。`drivers/mi08run.py` 单跑时打印 `mi08a.py --repair` 出口提示。

### 1.5 雏形轮与正式设计的三处偏差（厚化轮消除）

① 步 6 雏形轮由主持模型直产引擎格式 snapshot，不建 v1.0 世界模型、不跑 `policy_world.py` 门禁——质量由步 8 引擎 QA 总闸兜底；厚化轮建世界模型、快照改 A9 冻结投影。② 雏形轮每个模型阶段一次 `search_only` 交一个 JSON 信封；A0–A9/B1–B6 子步拆分与增量续跑厚化轮再接。③ `render.py` 报告视图美国专用（要点、州分组、MI04 叙述、原声占比按美国 fixture 写死），非美国写 `mi08_run/report_gap.md` 不落 report.html；`run.json` 仍是步 8 正式产物与成稿输入，厚化轮泛化 render 后补回（problems.md P11）。

## 2. 九步完成标志（机检口径）

| 步 | 完成标志 |
|---|---|
| 1 K0 | `01_k0/preflight.json` 为 `reuse` 或 `provisional_ready`；`needs_host_ai` 时按 `bootstrap_prompt.md` 交 JSON 再 `commit` |
| 2 A1 | 信封先经包内 `compute_matches.py` 回填 `matches.computed` 与 `coverage.match_disagreements`（证据门是确定算法，不让模型自报），再过 `validate_bundle.py`，`receipt("A1")` 已登记 |
| 3 版图 | `03_landscape/inventory.json` 过 `policy-landscape/scripts/inventory.py seal`（冻结 content_hash）＋ `validate` |
| 4 下载 | 原文进 `datas/raw-data/<国>/<运行日>/`；地址清单由版图投影＋档案 extra_sources 合并；底账 `04_intake/ledger_sources.json` 预生成 |
| 5 取证 | `facts.NN.json` 带行号原句；`coverage.json` 记每源产出条数 |
| 6 MI08-A | snapshot/constraints/archetypes/forecasts/law_families/law_dossiers 六键信封落盘；`cover_law_families.py` post 钩子补归族；雏形轮阶段 validators 为空，质量由步 8 引擎 QA 总闸兜底（method.md 1.3 偏差①） |
| 7 MI08-B | implications/research/b3_run.json 过阶段校验（needs_v3.py argv 用 `{ws}/06_policy-world/constraints.json`——P24 教训：argv 模板硬编码路径不参与配置函数统管，重构时全文搜 `{ws}/`） |
| 8 引擎 | `08_engine/mi08_run/run.json` 过 `validate.py` QA（14 检查含厚度门）；非美国 report_gap.md |
| 9 成稿 | 13 板块 HTML 过 `check_report.py` 全门＋行号回查＋URL 抽查；`finalize` 落 coverage |

## 3. 数据层实现口径

### 3.1 地址投影与角色门（`core/local/addresses.py`）

- `DEFAULT_ROLES = {statute, guidance, regulator, court}`；`EXTENDED_ROLES = {parliament_record, local_gov, enforcement, statistics, survey}`（档案 `source_map` 声明才开门）；`ROLE_ALIAS = {legislature→statute, code→guidance}`。
- `norm_url()`：URL 归一化唯一实现——去尾斜杠与 `/data.xht|xml` 尾；查询参数全丢（view 变体不影响正文归属）；`/contents`、`/body` 入口归到法案根路径；日期版本段（/2026-10-29）保留（不同修订版是不同来源）。地址投影判重与下载幂等共用。
- `extra_sources_for()`：读档案 `extra_sources: |` 块（`_profile_block()` 缩进续行拼回→JSON 数组）；JSON 损坏硬停。投影时补充源放版图之后（归一化判重时版图优先）。
- 映射后仍不在门里的地址记 warning（含 URL 和原 role/family）后丢弃；版图结果不是合法 JSON 时打印原文前 500 字退出。

### 3.2 下载幂等（`core/local/acquire.py`）

- 快照目录＝**运行日**（方案 A）：`download_sources` 用 `date.today()` 建目录，as_of 只进底账。
- `_existing_hash()` 按目录 manifest 跳过；`_url_index()` 全目录归一化扫描——同 URL 不同代号不重复下载。
- `_write_ledger()`：S 编号按地址清单顺序稳定分配（容器不能联网，模型自己编号会幻觉）；status 记 downloaded/gap；not_searched 原样带入。

### 3.3 快照解析与切批（`core/local/sources.py`）

- `resolve_snapshot(country, as_of)`：精确同名优先；否则取 ≤ as_of 的最新 ISO 日期快照（未来快照/非日期目录不参与）；无可用硬停。改 default_as_of、跨天分步、补下载不需要改名或 junction。
- `discover()`：扫快照 `*/extracted.txt` → `dedupe()` 内容 sha256 去重（同内容留体积大、目录名字典序靠前）→ `plan_batches()` 按 `BATCH_BYTES = 400KB` 装箱（大文件先摘要独占批）；plan 记 `snapshot` 字段。
- `DIGEST_OVER = 600KB`：超阈值做条款结构摘要——条款号行（§/Section/Article/Chapter/(a)/(1)）＋义务关键词行（shall/must/prohibit/…）＋含数字行（后两类要求长度 >20 避页码噪声）＋上一行上下文；行号前缀 `2497| …` 让 locator 对应交付行号。`prepare_text()` 是「原文→上传内容」唯一实现（切批算字节与真正上传共用，曾分开实现导致字节数对不上）。
- `ledger_for()`：优先读 `04_intake/ledger_sources.json`；缺失时从计划合成等量行（S 编号按首次出现顺序）。

### 3.4 分析层（`core/flow/pipeline.py`）

- 取证：逐批上传（`b{NN}-{source_id}.txt`），提示逐条给容器内路径与 family（底账缺失填 null 不猜）；每批回复一行「本批写入 N 条事实」供本机续号。
- **上传清单必须等于只读清单**：`collect_draft_uploads()`＝facts 批次＋`08_engine/mi08_run/run.json`＋`06_policy-world/law_dossiers.json`＋`02_a1/a1_bundle.json`（存在即传）；run.py 尾段与 draft.py 共用此清单，只留一条路径。只读清单里有、上传清单里没有的项即断链缺陷（P7/P20）。
- 成稿只读 facts、底账、core_brief、A1 摘录、constraints 摘录、law_dossiers（档案板块唯一数据源）＋5.5 允许的统计/调查/原声引文，不碰原文。
- `_stage_facts()`：容器 facts 拷进 `05_facts/` 前清掉不在本批次的旧 `*.json`（P13 防 hash 前缀副本混入）；`draft.py` glob 收紧 `facts.*.json`。

### 3.5 核对与修正（`core/local/locators.py`、`verify.py`、`core/flow/urlcheck.py`）

- URL 核对：成稿下载后另发一次调用只开 web_search；只抽查 quote 与 sref 附近三类硬事实（法定日期、税额/费率、生效状态）；只写 `url_check.json` 不改稿不改底账（同请求会让模型拿搜索数字改台账，FR_CLI 实测 12 字段 6 个被改错）。value 不一致回送修正后再查一次，仍不一致退出码非零；口径类降级警告。
- 行号回查：quote 在原文找不到计不符；过短 quote、页码 locator、来源缺失只留痕。修正提示只带失败项，回查清单最多 20 条。
- 修正回路：失败项送回同一容器最多再修 2 次（`MAX_FIX_ATTEMPTS = 3`）；就地覆盖 `/mnt/data` 原路径，禁模型自建子目录交付（FR_CLI 实测 114 条修改因子目录交付全丢）。仍失败退出码非零转人工。
- 容器 20 分钟空闲过期；中断用 `previous_response_id` 同容器续跑。

## 4. 成稿机检阈值（`skills/country-report/draft-country-vaping-policy/scripts/check_report.py`）

facts ≥200（`DENSITY_FACTS_FLOOR`）时触发密度/配图/结构门：

- **密度门** `DENSITY_MIN`：01≥15｜基线≥8｜02≥12｜03≥20｜04≥15｜05≥10｜06≥8｜07≥10｜08≥15｜09≥15｜10≥max(30, 卡数×3)｜档案≥max(30, 卡数×2)。
- **配图门**：全文 `<svg` ≥6（`SVG_MIN_TOTAL`）；02 章必有时间轴 SVG；`</svg>` 后 400 字符无 sref 报警。
- **结构门** `STRUCTURE_MIN`：13 章 insight-bar（ib-row≥2）＋sec-pager/sec-page≥2；逐章特色组件下限（01 kpi-card≥4/pillar-box≥4/表≥1；基线 chart-box≥2/表≥1；02 tl-card≥5；03 filter-bar≥1/表≥2；04 mini-card≥3/drawer≥1/表≥1；05 chart-box≥1/drawer≥1/表≥1；06 mini-card≥3；07 chart-box≥1/drawer≥1；08 mini-card≥3/表≥1；10 filter-bar≥1）。
- **厚度纪律**：10 章卡 ≥15（`DOSSIER_CARDS_MIN`）、面板 ≥卡数×4、纯文本 ≥20,000 字；档案章 ≤10,000 字（`LAW_WORDS_MAX`）；09 章 need-grid 靶心形态 ≥2,000 字／降级形态 ≥1,200 字＋「缺口」。字数口径＝章内去标签去空白（`plain_len()`）。
- **主题词门** `CHAPTER_TOPICS`：01–09 章必答问题点关键词组，章内全不中判失败（防整章空覆盖，不逼字数注水；P25 用户拍板②）。
- **徽章白名单**：b-ok/b-dead/b-warn/b-pend/b-navy/b-teal（五态对齐模板类名，P18）。
- **零引用门**：底账 ≥10 时非缺口源零引用判失败（「未能取得正文」缺口行豁免，P16）。
- 中英混杂报警（不判失败，P17）；禁语以 `country-report/CONTEXT.md` 术语表为准。
- 测试：`tests/skills/country-report/draft-country-vaping-policy/selftest.py` 15 用例（样稿反验全绿、旧薄稿 43 违项全拦）。

## 5. 目录与阶段文件清单

```text
datas/workspaces/<国家>/
├── 01_k0/            # scope/preflight/industry_base/core_brief.*/bootstrap_*、
│                     # state_registry/claim_review_queue/*_context/*_receipt
├── 02_a1/            # a1_bundle.json + a1_state.json
├── 03_landscape/     # inventory.json + landscape_state.json
├── 04_intake/        # addresses.json/sources.plan.json/download_gaps.json/
│                     # ledger_sources.json/coverage.json/dedupe_plan.json
├── 05_facts/         # facts.*.json（步6/7 读取面）
├── 06_policy-world/  # snapshot/constraints/archetypes/forecasts/law_families.yaml/law_dossiers
├── 07_implications/  # b3_run/implications/research
└── 08_engine/mi08_run/  # run.json/report.html 或 report_gap.md
```

跨阶段引用按「阶段目录/文件名」写全；同阶段产物进同目录不另开平行目录；`reports/<国家>/` 只放成品（HTML/facts.json/summary.txt/url_check.json/run.json），过程痕不进 reports。

运行目录 `datas/raw-data/`、`datas/workspaces/`、`country-report/dist/`、`logs/` 运行时生成。顶层用 `datas/`、`reports/` 命名避开 `data/`、`out/` 同名两物（policyAgent 病根之一）。

### 5.1 注册表活键（`expert-group/group_registry.json`）

只留 20 个活键：`schema`、`bundle_status`、`preflight`、`preflight_sequence`、`scope_rule`、`integration_status`、`active_order`、`primary_skills`、`SX`、`base_seed`、`legacy_dependencies`、`state_paths`、`additional_inputs`、`editorial_protocol`、`publication_review`、`context_documents`、`shared_services`、`mi01_current`、`mi02_current`、`mi06_current`。22 个零引用历史键不带（判据是代码是否读取，已 grep 验证；完整历史留 policyAgent）。`MI05/MI07/MI09/MV` 四代号摘除（实体缺失），留 `inactive_experts` 注释键；`state_paths` 等里的四代号条目保留（代码按 active_order 过滤或判 unavailable）。

### 5.2 legacy 名单（`skills/legacy/` 平铺 8 包，封存不演进）

| 包 | 职责（历史） |
|---|---|
| `au` | AU 全局认知与成果质量审核 |
| `insight-visualization` | 洞察可视化与报告生成 |
| `library-expert` | 共享数据与知识工程 |
| `discover-needs` | 需求发现（VOC/社媒→需求注册表） |
| `discover-latent-needs` | 潜在需求发现（六条路） |
| `mi04-product-supply` | MI04 产品平台与竞争特征 |
| `mi06-market-structure` | MI06 市场规模与格局测算 |
| `mi08-b-legacy` | MI08-B 历史版（无 SKILL.md，源物如此封存不修） |

`discover-needs`/`discover-latent-needs`/`mi04`/`mi06` 四包源物自带嵌套（入口 `<包>/skills/<包名>/SKILL.md`），封存保留原样不拍平（嵌套禁令只对现役包）。包内指向 policyAgent 编号目录的路径字符串是历史原文不修；实际调用以注册表改写后的程序路径为准。AU 的 `snapshot_manifest.json` 是数据索引不带回；`references/review_policy.json` 是审核规则留包内。

### 5.3 methods 名单（`skills/expert-group/methods/` 平铺 7 包不占序号）

| 包 | 职责 |
|---|---|
| `discover-country-policy-landscape` | 政策版图发现 |
| `build-policy-world-model` | 单法规深研与世界模型 |
| `analyze-policy-market-evolution` | 政策驱动需求提炼（MI08-B） |
| `analyze-people-contexts-product-choice` | MI01 人群场景（纲版） |
| `analyze-value-tradeoffs-choice` | MI03 价值权衡（纲版） |
| `analyze-segment-market-opportunities` | MI11 细分市场（纲版） |
| `analyze-brand-perception-information` | MI10 品牌认知（纲版） |

**纲版**：MI01/MI03/MI10/MI11 只有 SKILL.md 方法纲（两个源仓库均无完整版实体）；纲内 references/scripts 是占位描述，本仓库无实体不可执行，补齐按扩展指南「加方法包」。MI08 三方法包是完整包。

## 6. 国家档案解析（`profiles/<国家>.yaml`）

简易行解析不引 yaml 依赖：标量键 `config.profile_value()`；列表键 `addresses._profile_list()`；`extra_sources` 块 `addresses._profile_block()`（JSON 数组）。

| 字段 | 消费方 |
|---|---|
| `country`/`region`/`industry_id` | 自描述，代码不读（以文件名与国家代码参数为准；行业由技能包锁定） |
| `purpose` | `group_entry.prepare` 的 scope |
| `product` | 发现与成稿提示词（`config.product_for()`，缺失回退「雾化产品」） |
| `default_as_of` | `sources.default_as_of()`：不写=运行日；显式写=钉住截点；未来日期直接报错（P19） |
| `source_map` | `addresses.roles_for()`（legislature→statute、code→guidance，扩展角色须声明） |
| `families` | `addresses.families_for()`（缺失回退默认四家 federal/directory/flavor/tax） |
| `extra_sources` | `addresses.project_addresses()`（JSON 数组：source_id/url/role/family/title/jurisdiction/date） |

## 7. 环境与密钥

`country-report/.env` 优先，无则仓库根 `.env`；已存在环境变量不覆盖。`OPENAI_BASE_URL` 默认 `https://api.openai.com/v1`；技能上传只接受这个域。密钥只进 `.env`——`build_zip()` 只打 `skills/country-report/`，天然不含 `.env`。

## 8. 验证命令

| 层 | 命令 |
|---|---|
| 日常回归 | `python -m compileall`；`python -m pytest tests -q --ignore=tests/skills/legacy`（legacy 缺 jsonschema/plotly 依赖历史排除）；A1 包自带测试 |
| 成稿内置 | `check_report.py`（`core/local/verify.py` 调用）＋行号回查＋URL 抽查；失败走修正回路 |
| 发布前 | `group_entry.py review-policy` → `freeze-publication` → `review-publication`（独立复核，作者不能自批） |

## 9. 扩展操作

- **加国家**：复制 `profiles/us.yaml` 改 country/region/default_as_of，按需调 product/source_map/families；命令直接收新国家代码不改代码。survey 进基线须写入 source_map。
- **加专家**：技能包放 `skills/expert-group/` 下一序号；注册表三处——active_order 加代号、primary_skills 加 SKILL.md 路径、`shared/tools/dependencies.yaml` 加上下游边。
- **加方法包**：`skills/expert-group/methods/` 下扁平不占序号。
- **改技能包**：跑该包测试＋compileall；上传技能不用手动重打 zip（make_report 自动重建）。

## 10. 迁移来源对照表（历史，2026-12-15 执行完毕）

内容一律从 `policyAgent` 现行版复制，源目录不动；`policyAgent_old` 只作结构参照。

| `policy/` 新位置 | `policyAgent` 现位置 | 说明 |
|---|---|---|
| `skills/expert-group/00_k0-industry-core/` | `skills/k0/` | SX 协议归位 references/，注册表 SX.entry 同步 |
| `skills/expert-group/01_a1-product-structure/` | `skills/a1/build-product-structure-library/` | 实例数据不进包 |
| `skills/expert-group/02_mi08-policy/policy-landscape/` | `skills/mi08/mi08-0-landscape/` | discovery.md 在此 |
| `skills/expert-group/02_mi08-policy/policy-world/` | `skills/mi08/mi08-a-policy-world/` | |
| `skills/expert-group/02_mi08-policy/product-implications/` | `skills/mi08/mi08-b-product-implications/` | |
| `skills/expert-group/02_mi08-policy/policy/` | `skills/mi08/mi08-policy-expert/` | 入口包（spec/evals/CHANGELOG 豁免保留顶层） |
| `skills/expert-group/methods/` | `skills/methods/` | 7 包 |
| `skills/legacy/` | `skills/archive/` | 拍平 8 包 |
| `skills/country-report/draft-country-vaping-policy/` | `country_policy/skills/draft-us-vaping-policy/` | 改名去美国绑定；SKILL_NAME 是云端实体标识，改名首次运行新建实体 |
| `expert-group/` | group_entry/group_publication/group_registry/core/shared | 注册表只留 20 活键；requirements_group 并入顶层 requirements.txt |
| `country-report/` | `country_policy/` 其余 | 内部结构不动 |
| `reports/` | `out/` | out/a1/integration 随 research-data 撤销不带回 |
| `datas/` | `data/`＋`workspaces/` | research-data 三维分层空壳撤销；workspaces 迁入 datas 并按阶段分目录 |
| —（不迁移） | `docs/` 全部、根 CONTEXT.md、项目结构与步骤.html | 旧交接材料留 policyAgent |

迁移只复制文件夹并改路径字符串：group_registry.json（primary_skills/state_paths/base_seed/shared_services.Library）、core/config.py（SKILL_DIR）、core/local/addresses.py、README。包内脚本按自身相对路径找文件，整包搬走即可。`state_paths` 不存在的旧路径条目保留（代码判 unavailable）；Library 数据路径写源仓库原文，重产时按阶段目录登记新路径并同步注册表。

## 11. 风险与对策

| 风险 | 对策 |
|---|---|
| 迁移后路径断 | 先改注册表/config/addresses 路径再复制；us 工作区 prepare/context/review-policy 验收 |
| 上传技能改名云端实体不一致 | SKILL_NAME 与 SKILL.md frontmatter 同步改；首次运行确认新建实体 |
| 容器内改成稿时再开原文 | 成稿提示只带事实文件；修正提示只带自检与回查意见 |
| 版图缺失或非法 JSON | 打印原文前 500 字退出，不投影空清单 |
| 超大法规被摘成只剩数字行 | 条款结构＋义务关键词＋含数字行三类保留 |
| 长尾来源覆盖不足 | 候选固化进清单再下载；coverage.json 暴露零产出 |
| 模型自建子目录交付修正 | 强制就地覆盖 /mnt/data 原路径；下载后复核再自检 |
| sref 幻觉编号 | 底账本机预生成、容器只引用；机检无孤儿 |
| 模型用记忆补市场数字/原声 | 没有引文写缺口；数字必须回指已下载原文或已登记原声库 |