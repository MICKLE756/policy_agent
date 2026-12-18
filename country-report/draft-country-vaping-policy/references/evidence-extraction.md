# 从原文抽取可复查事实

## 三次阅读

1. 先扫目录、定义、交叉引用、适用范围、生效与附表。写下各部分可回答的问题和需要追到的文件。长文按条款或表格分批，保留同一组定义、前置条件、表头和脚注。标记已读的条款区间及未读附件。
2. 逐段抽取能单独判断真假的命题。一次抽取一个主体对一种行为的义务、一次生效事件、一个带口径的观测值。共同适用条件随每条事实保留。并列可选条件保留“或”的逻辑，不能拆成多项必备条件。授权制定规则、已制定规则、实际执行分别记录。
3. 反查限制范围的词、除外条款、附表、废止与过渡。核对小数点、计量单位、否定句、日期精度和翻译。原文无法直接证明的影响进入判断层。多段联合证明时逐段保存，再在 claims 中关联，不拼造连续引文。

## 格式

保留 [原始字段](citation.md)。额外写 statement（中文原子命题）、jurisdiction、product、topics（专题 ID 数组）、chapters（全部相关章节 ID 数组）、pinpoint（条款、页码、表行或网页小节）。定位 L1 为原文快照首行。不同语言的专有名词附原词，禁止用译文取代 quote。所有事实都给 kind、family、date，日期未知可为 null，事件必须有原文日期。

```json
{"fact_id":"F1","source_id":"doc1","locator":"L8-L9","pinpoint":"第3条第1款","quote":"示例原文，成稿须替换","statement":"地区甲的实体零售经营者须在开售产品甲前登记","family":"准入","kind":"rule","date":null,"jurisdiction":"地区甲","product":"产品甲","actor":"实体零售经营者","action":"开售前登记","conditions":"在当地实体店销售","exceptions":"本条未列，已核对相关定义","legal_status":"现行","topics":["retail"],"chapters":["summary","inventory","dossiers"]}
```

| kind | 追加字段 | 复查重点 |
|---|---|---|
| definition | term | 包含与排除，定义适用哪一部文书 |
| rule | actor、action、conditions、exceptions、legal_status | 禁止、义务、裁量、允许与例外，必要时加 value、unit |
| event | event_type、date、legal_status | 日期约束哪种行为，绝对日或相对起算条件 |
| stat | period、population、denominator、value、unit、method | 统计对象、样本、分母、地区、期间、加权、缺失与脚注 |
| observation | method | 个案、执法样本、访谈或渠道记录的来源与局限 |

缺项写清“原文未载”“未核附件”或“不适用及原因”，不把未知当零。统计表一行多期可拆多条，共用表头定位，另存表头事实。保留原始数值写法，供计算的 value 规范成十进制数，写明换算。重复出现同一条款时稳定复用 ID。相似命题若主体、版本或地区不同则保留各自记录。

## 批次回查

按来源核对已读部分、实际提取、明确排除、待追索四项。查看 no_facts，优先回查正文已取得的主要文书。抽查长文的末章、附表、豁免和处罚，检查是否只抽到了开头。再按章查看索引，识别集中于单一二手来源的议题，定向回原文。
