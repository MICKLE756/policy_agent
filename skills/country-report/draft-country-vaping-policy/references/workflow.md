# 运行与文件格式

Python 3.10+，依赖 beautifulsoup4。命令以技能目录为起点，OUT 代表本次工作目录，路径含空格时加引号。每个国家和截点独立建目录。脚本处理本地文件，原文阅读、翻译、判断和审稿由执行 skill 的模型完成。

## 新稿与旧稿

新稿按 [分阶段流程](independent-research.md) 在下例 country_profile.json 增加 workflow 字段，值为 staged。以下文件格式通用，步骤 3 的 claims.json 在新模式由脚本生成，步骤 4 另需带上当前章节 revision。

## 输入与中间结果

1. 写 ledger_sources.json，执行 `python scripts/research.py audit OUT`，查看 source_audit.json。
2. 单批写 facts.json。多批在干净目录放齐 facts.01.json 等，以 `python scripts/research.py merge OUT` 重建 facts.json。先核对批次列表，旧版独有记录需纳入批次。合并会替换事实文件。运行 `python scripts/research.py index OUT` 得 evidence_index.json。旧材料缺 topics、chapters 等时从原文补齐，保留编号和原文件备份。仅检查旧稿可直接运行 `python scripts/check_report.py OUT/报告.html`。已发布的单章片段用 `python scripts/check_report.py --fragments 片段.html`。
3. 建 country_profile.json 与 claims.json。执行 `python scripts/research.py review OUT`，自动重跑审计和索引，输出 research_review.json。topics 逐题汇总问题、事实、结论、反证和缺口，chapters 按章列出必须呈现的判断。仅使用当前成功运行的结果。
4. 写 OUT/chapters/ 下 13 份 JSON，文件名为 section id，例如 industry-baseline.json。执行 `python scripts/render_report.py OUT/国家_日期.html`，它重跑研究检查，填模板，检查临时稿后才替换目标。独立复验用 `python scripts/check_report.py OUT/国家_日期.html`。

## 最小字段示例

下列示例均为虚构，仅用于说明结构。所有编号仅用英数字、连字符、下划线或点，避免空格。目录名、地区、币种与日期依本次材料填写。

country_profile.json

```json
{"country":"示例地区","as_of":"2026-01-01","scope":"产品甲","header":{"TITLE":"政策研究","COUNTRY_EN":"Example","H1_TITLE":"产品甲的零售条件","HERO_LEAD":"仅覆盖已核实的销售环节","COVERAGE":"地区甲","EVIDENCE_BASE":"官方文书与指南"},"topics":[{"id":"retail","question":"零售前要办什么手续？"}],"metrics":[]}
```

claims.json 为数组。type 取 direct、synthesis、estimate、scenario、disputed。每个计划问题须有对应判断或在 topics 项中给 gap。每个判断至少有一条本专题事实。counter 即使为空也要记录。review 写实际查过的相反材料与结果。存在反证时加 resolution，跨来源综合加 comparison，测算加 metrics 数组。

```json
[{"id":"C1","topic":"retail","type":"direct","facts":["F1"],"counter":[],"scope":"地区甲实体店销售产品甲","text":"销售前需办理登记。","reason":"条款直接约束经营者开售行为","review":"核过豁免条款，目标情形未被列入","chapters":["inventory","summary"]}]
```

每章优先按 [版式组件](components.md) 用 blocks 或 pages 表达内容。兼容已有正文片段。每章 JSON，title 为纯文本，finding、action、body 为本地编写的安全 HTML 片段，figures 为完整 figure 字符串或条形图对象数组。外部文字先转义，勿复制网页脚本、事件属性或远程资源。正文不得嵌套 section。来源表由脚本追加，来源章在 body 写范围与缺口。无资料的章用 gap 填具体缺口，并在正文可见位置逐字显示。空图集用 []。

```json
{"title":"零售登记适用于实体店","finding":"[[claim:C1]]","action":"开售前核对登记回执。","figures":[],"body":"<p>办理主体与条文依据 [[fact:F1]]</p>"}
```

- [[claim:C1]] 插入已审判断、类别与全部依据和反证。每条判断在所分配章节内使用，摘要可复用。每章洞察条至少一条判断，来源章和明确披露缺口的章节除外。
- [[fact:F1]] 仅插入引文，适用于表格、图注和附加事实。[[metric:M1]] 插入复算结果和输入引文，另写单位与口径。标题用脚本复算结果人工核对。
- 章节局部更新后再次渲染全稿。来源更新时按 source_id → fact_id → claims、metrics → chapters 顺序重查，并检索正文中的直接事实引用及旧数字。禁用过期工作目录的输出。
