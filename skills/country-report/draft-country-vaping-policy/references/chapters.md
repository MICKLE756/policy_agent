# 章节与渲染

按下表顺序输出，写作阶段先专题后摘要。每次只加载当前章提示。模板中的 class 和 id 是现有交互接口。

- [核心结论](chapter-briefs/summary.md) · `summary`
- [行业与市场基线](chapter-briefs/baseline.md) · `industry-baseline`
- [监管时间表](chapter-briefs/timeline.md) · `timeline`
- [国家政策版图](chapter-briefs/inventory.md) · `inventory`
- [合规产品结构](chapter-briefs/structure.md) · `structure`
- [税收与流通监管](chapter-briefs/duty.md) · `duty`
- [外观、风味与营销](chapter-briefs/features.md) · `features`
- [执行效果与执法](chapter-briefs/execution.md) · `execution`
- [政策联动与趋势](chapter-briefs/outlook.md) · `outlook`
- [政策驱动产品需求](chapter-briefs/needs.md) · `needs`
- [政策议题索引](chapter-briefs/dossiers.md) · `dossiers`
- [重点法规独立档案](chapter-briefs/important-laws.md) · `important-laws`
- [来源与研究边界](chapter-briefs/sources.md) · `sources`

## 组装

按 [工作流](workflow.md) 组织章节 JSON，渲染器填充模板。保留章头、结论和应对两行，来源章可改为覆盖范围与研究限制。图集紧随洞察条，正文可用 table-wrap、grid-2、mini-card、details.drawer。证据薄弱时写清本章能确认的范围及具体缺项。保留章节锚点。筛选只给实际存在的分类，保留“全部”重置按钮。缺少可搜内容时去掉对应控件。

优先用 [结构化组件](components.md) 生成指标卡、面板和分页。以下仅供维护手写 HTML 时参考。长章按问题分页，把下例的 inventory 换成当前 section id，页签和页体一一对应。政策矩阵所在页加 inv-table-page，来源表由脚本独立追加且始终可搜索，议题卡放在 dossiers-deck。图集独立于分页。

```html
<div class="sec-pager" data-deck="inventory-deck">
  <div class="pager-tabs">
    <button class="pager-tab active" onclick="goSecPage('inventory-deck',0)">辖区</button>
    <button class="pager-tab" onclick="goSecPage('inventory-deck',1)">规则</button>
  </div>
</div>
<div class="sec-deck" id="inventory-deck">
  <div class="sec-page active">辖区说明</div>
  <div class="sec-page inv-table-page">政策矩阵</div>
</div>
```
