# 国家报告运行说明

从仓库根目录运行。安装、档案与环境配置见 [方法文档](../method.md)，输入输出字段、批次和重试行为见 [开发契约](../method-dev.md)。ZX 是虚构国家代码。

| 任务 | 命令 |
| --- | --- |
| 全链研究 | `python country-report/run.py ZX` |
| 从当前事实批次续跑第 6–9 步 | `python country-report/run.py ZX --resume-policy` |
| 只做第 5 步取证 | `python country-report/drivers/evidence.py ZX` |
| 从已有下载快照取证并成稿 | `python country-report/drivers/make_report.py ZX` |
| 用已有事实重新成稿 | `python country-report/drivers/draft.py ZX` |
| 只发布指定片段 | `python country-report/drivers/draft.py ZX --chapters baseline,duty,execution` |

后两个入口共用 run_pipeline，都支持 --chapters。指定章节仍可能触发取证、规划和专题复审。完整报告会重新写作全部章节。模型调用会把相应原文、事实或研究材料发送给配置的服务。正式技能只维护在 [skills 目录](../skills/country-report/draft-country-vaping-policy/SKILL.md)。

## 执行位置

默认 COUNTRY_REPORT_BACKEND=container。沿用 .env 中的 OPENAI_API_KEY、OPENAI_MODEL 和 OPENAI_BASE_URL。原始网页与 PDF 在本机下载和解析。模型研究、取证、复审和章节写作使用挂载正式技能的远程容器。引擎计算、快照核对和 HTML 渲染由本机执行。容器失败时停止，不自动切换。仅在显式选择 direct 时才直接调用模型。

## 重跑前先确认

`--resume-policy` 沿用 05_facts/current/manifest.json 的国家和截止日，核验现有事实和快照。旧版 policy_map.json 缺少模型与提示版本，仅在显式续跑且事实哈希、编号和批数校验通过时使用。旧版未落盘的归纳批次需要重新计算。新批次自动按输入和模型签名复用。环境变量 POLICY_WORKERS 控制第 6 步并发，默认 4，可设为 1–8。

续跑时，第 6、7 步核对主持提示、模型和产物哈希，命中后重新校验。第 8 步重新执行本地引擎。第 9 步按批次复用筛选、归纳、研究和复审结果，复用通过校验的章节后仍执行总审。环境变量 REPORT_WORKERS 控制第 9 步同轮并发，默认 4，可设为 1–8。专题研究和政策分析各有独立的证据要求，第一次成稿仍会处理全部专题，存在综合缺口时会反查完整事实库。

第 9 步在重叠专题间共享事实输入，按专题分别核验编号和排除理由。普通章节并发写作，两类档案章分别在章内并发写作和复审。嵌套分批共用同一并发上限。大章节按可比序列、判断及反证组合提图，候选图先用原事实渲染校验，再逐章选图。

独立档案每批最多 8 项，并按材料体积拆批。模型逐项输出档案及复审裁决，引用仍按各档案自己的事实范围校验。通过项立即保存，返工只提交退回项。综合规划复用同版本专题摘要，并可针对缺口回查包括已排除项在内的完整事实。取证跨短文书并发，长文书按块并发。同一句原文可以支撑多条不同事实，只有实质字段相同的记录才合并，并保留其全部专题和章节归属。

新增取证在落盘前检查专题标识格式，拒绝含句子和括号残片的标识，由模型重试修复。旧事实的已知错位标签在报告工作副本中清理，保留 original_topics。取证提示变动会使对应取证缓存失效，全流程重新取证会生成新结果。已有批次继续使用 --resume-policy。

1. 核对截止日。下载写入该国当前快照目录，取证读取这份快照。底账截止日晚于报告截止日时停止。档案不写 default_as_of 时截止日取运行日。全链在截止日早于运行日时复用当前快照，没有可用快照则在下载前停止。
2. 核对工作区。05_facts/current 存在时，draft 使用清单指定的当前批次。旧根目录批次仅在 current 不存在时被读取。批次损坏或日期不符时先排查来源，不能靠修改摘要绕过校验。
3. 核对前序材料。成稿驱动会读取同一工作区可用的底稿、产品包、法规档案、产品影响和引擎结果。需要更新这些研究时运行全链。
4. 不要同时运行同一国家的多个任务。发布目录的同名文件和工作目录中的阶段记录会复用或替换。

## 检查本次结果

先看命令退出码与 logs 下的当日日志，再打开 `datas/workspaces/zx/09_report/production.json`。查看 execution.backend、execution.model 和容器模式下的 skill_version，确认 status 为 passed 且 outputs 列出本次目标。intake 或 running 可能表示尚未完成或中途退出。failed 时查看 error。上一次成功的 HTML 可能仍在。第 5 步进行中时，09_report 只是工作目录；进度看来源序号、分块日志和 05_facts/partial，不要把装箱批次数当成取证进度。

- 来源缺口看 04_intake 的 ledger_sources.json、download_gaps.json 和报告工作目录的 coverage.json、source_audit.json。
- 证据遗漏看 evidence_index.json、research_review.json、studies 和 reviews。日期、法域、单位和相反证据需逐项检查。
- 章节问题看 chapter_inputs、chapters 和 chapter_reviews。片段依赖模板样式，复验整页须使用工作目录里带有配套事实、底账和快照的 HTML。
- 完整 HTML 发布到 `reports/zx/ZX.html`，片段发布到 `reports/zx/chapters/`。截止日写在报告正文和 production.json 中。
