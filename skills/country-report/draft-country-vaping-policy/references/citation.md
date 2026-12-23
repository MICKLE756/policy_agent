# 来源与事实

## 取得与版本

每个链接核实实际标题、机构、正文、附件及版本，目录页沿链接找到具体条款。记录抓取日和网页更新日，另记法规的公布、实施、过渡、失效等事件。以截点当时可适用的版本为准。截点后更新的页面需核实历史版本或同期官方佐证。无法确定时标记版本待核。下载失败记录原因，搜索摘要只作线索。

保存稳定的原文文本和行号，网页另记标题路径、条款或锚点，PDF 另记页码、表号或条款。扫描表格核对表头、注释与单位。读取原语言，注明译本地位。为需复核的网页版本保留本地快照。已有底账沿用编号，不覆盖旧版本。

## 文件与引用

报告目录的 ledger_sources.json 为数组，每个版本独立编号，检查器只读这个数组。04_intake 的同名文件是带 sources 的对象，不要原样放到报告目录。status 只写 downloaded 或 gap，法规效力另记。无公开地址时 url 留空，正文用纯文本标明本地材料。

```json
[{"s":"S01","source_id":"doc1","title":"文书原题","url":"https://example.org/doc","role":"发布机构及文种","family":"准入","date":"版本日期","retrieved_at":"获取日期","jurisdiction":"适用地区","status":"downloaded","origin_id":"work1","version_status":"verified"}]
```

facts.json 使用 {"Facts":[...]} 或数组。每条保留 fact_id、source_id、locator、quote、date、kind、family。locator 如 L15-L17，指向同一版本的原文，quote 为连续原句或保留表头对应关系的原始表格摘录。若提供文本快照，在底账加 text_path（相对报告目录的 UTF-8 文本路径，从 1 计行），检查器会比对原句。缺少快照时按条款或页码人工复查。多批 facts.NN.json 合并时保持 ID 唯一。

- 规则事实补 jurisdiction、product、actor、action、conditions、exceptions、legal_status、event_type，未知项按 [抽取规范](evidence-extraction.md) 写具体缺口。把草案、咨询、授权、已通过待生效、分条启动、现行、暂停、废止分别记录。徽章用 b-ok、b-dead、b-pend、b-warn，另用文字说明状态。
- 统计事实补 period、population、denominator、value、unit、method。推算写在正文或图下，保留公式、假设与各输入事实编号。
- 逐句、逐行或按同一口径的一组数据挂引用。使用 [工作流](workflow.md) 中的引用标记，由脚本生成下列结构。每个公开引文用 data-facts 列出本来源支持该判断的事实编号，空格分隔。不同来源各挂一枚。正文和属性对原文进行 HTML 转义。

```html
<a class="sref" data-facts="F01 F02" href="https://example.org/doc" target="_blank" rel="noopener" title="S01｜文书原题｜条款位置">S01</a>
<span class="local-ref" data-facts="F03">本地材料 S02</span>
<table class="sources-filter-table"><thead><tr><th>编号</th><th>文书</th><th>机构</th><th>版本与状态</th></tr></thead>
<tbody><tr><td class="b">S01</td><td><a href="https://example.org/doc">文书原题</a></td><td>机构</td><td>日期与状态</td></tr></tbody></table>
```

本地底账行第二格直接写标题。来源章汇总图用 data-ledger="S01 S02" 标明参与统计的全部来源编号，图下注明去重口径。未引用的材料在底账注明原因。证据冲突先对齐时间、法域、产品、行为和例外，再依据本地法源效力处理，仍冲突时并列与标明待核项。
