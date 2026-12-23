# 国家报告运行说明

从仓库根目录运行。安装、档案与环境配置见 [方法文档](../method.md)，输入输出字段、批次和重试行为见 [开发契约](../method-dev.md)。ZX 是虚构国家代码。

| 任务 | 命令 |
| --- | --- |
| 全链研究 | `python country-report/run.py ZX` |
| 只做第 5 步取证 | `python country-report/drivers/evidence.py ZX` |
| 从已有下载快照取证并成稿 | `python country-report/drivers/make_report.py ZX` |
| 用已有事实重新成稿 | `python country-report/drivers/draft.py ZX` |
| 只发布指定片段 | `python country-report/drivers/draft.py ZX --chapters baseline,duty,execution` |

后两个入口共用 run_pipeline，都支持 --chapters。指定章节仍可能触发取证、规划和专题复审。完整报告会重新写作全部章节。模型调用会把相应原文、事实或研究材料发送给配置的服务。正式技能只维护在 [skills 目录](../skills/country-report/draft-country-vaping-policy/SKILL.md)。

## 执行位置

默认 COUNTRY_REPORT_BACKEND=container。沿用 .env 中的 OPENAI_API_KEY、OPENAI_MODEL 和 OPENAI_BASE_URL。原始网页与 PDF 在本机下载和解析。模型研究、取证、复审和章节写作使用挂载正式技能的远程容器。引擎计算、快照核对和 HTML 渲染由本机执行。容器失败时停止，不自动切换。仅在显式选择 direct 时才直接调用模型。

## 重跑前先确认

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
