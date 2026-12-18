# 报告版式与章节组件

每章从读者要完成的比较出发选择内容结构。保留章头、关键洞察、应对重点。章节可加 status 和 tone，显示一句简短的适用状态。已有样式负责字体、字号、强调色和窄屏排列。勿将整章输出成无层级的连续段落，也不要逐段写内联颜色。

| 章节 | 优先展示方式 |
|---|---|
| summary | 用 kpis 列最影响决策的数字或短结论，建议同组 2–4 项。次页可用 cards 列适用条件，再用表格解释易混淆情形 |
| industry-baseline | figures 比较口径一致的序列，表格列分母与样本，cards 注明数据限制 |
| timeline | figures 展示窗口，timeline 按日期列节点和行为 |
| inventory | 权限 cards 与 inv-filter-table 矩阵，分类键用 data-cat |
| structure、features | cards 分列产品或渠道条件，表格逐行比较边界 |
| duty、execution | figures 配数据表，drawers 收纳计算细则或执法案例 |
| outlook、needs | cards 列触发与影响，drawers 用 act 标行动、trg 标待决条件 |
| dossiers、important-laws | 每题或每份文书一个 drawers 条目，分面板呈现规则、例外和动作 |
| sources | body 或 cards 写覆盖和局限，渲染器自动生成底账 |

## 字段

章节已有的 title、finding、action、figures 按 [运行格式](workflow.md) 填写。body 为可选 HTML，blocks 是常驻组件数组，pages 是按问题划分的页签数组，显示顺序为图集、筛选、body、blocks、pages。单页自动隐藏翻页条。每个区块可加 heading。只有需要自定义表格或复杂排版时用 html 区块。组件的文字字段自动转义，支持事实、结论和指标标记，整个章节图表只放在 figures。

tone 可用 navy（一般信息）、emerald（符合或已生效）、teal（观察）、amber（须核查）、crimson（限制或截止）、violet（待定或情景）。按实际含义选色，保留文字状态，避免仅靠颜色传达结论。长段保留给面板，卡片数值、标题和标签保持简短。对已知事实直接引用，推算数据用 metric 标记并注明口径。

以下为组件语法示意，使用时仅取本章需要的条目，替换为已核内容。示意编号不得直接沿用。

```json
{
  "status":"适用范围已核实",
  "tone":"teal",
  "blocks":[
    {"type":"kpis","items":[{"title":"样本规模","value":"100 家","tone":"teal","lines":["仅覆盖受检门店"],"status":"样本观察","refs":"[[fact:F1]]"}]},
    {"type":"timeline","items":[{"date":"实施日期","title":"受约束行为","tone":"violet","status":"待指定","text":"适用范围与触发条件 [[fact:F2]]"}]}
  ],
  "pages":[
    {"title":"适用条件","blocks":[{"type":"cards","items":[{"title":"主体资格","tone":"navy","lines":["适用条件 [[fact:F3]]","例外条件 [[fact:F4]]"]}]}]},
    {"title":"核对依据","blocks":[{"type":"html","html":"<p>条款解释 [[fact:F5]]</p>"}]}
  ]
}
```

议题卡的 group 使用短分类键，章节 groups 将键映射为读者可见的分类名。分类达到两组时自动生成筛选按钮。inventory 用相同的 groups 映射表格行 data-cat，勿重复手写按钮。抽屉 id 全文唯一，open 可选。panels 的 role 缺省为一般依据。

```json
{"groups":{"access":"准入","tax":"税费"},"blocks":[{"type":"drawers","items":[{"id":"topic-access","group":"access","title":"哪些主体承担义务？","answer":"[[claim:C1]]","open":true,"panels":[{"label":"适用范围","text":"依据 [[fact:F1]]"},{"label":"应对措施","role":"act","text":"具体动作"},{"label":"待核条件","role":"trg","text":"可能改变判断的文件"}]}]}]}
```
