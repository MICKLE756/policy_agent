# CHANGELOG
## 2.2.0（2026-12-02，开发候选）
- 单一A1跨市场与技术群共享，新增前置快照检查、增量刷新、市场投影和反馈协议。
- 保留v3.2正式技术深打；引入产品字典v1.2与历史综合审阅资产，禁止历史数据直接确认。
- 修正推断关系、沉默否定和文本子串误判；证据门控与回归测试。
- 新增关系/组合/覆盖/桥接/发布五类小脑验收。

## 2.1.1（2026-11-17）
- 共享层 2.0：生命周期状态、用户任务场景与工况编码改由行业工况研究负责，A1 只在平台合约里列出结构构型状态；工况研究的平台包络引用 A1 合约 ID。SKILL.md 新增“上下游依赖”段。

## 2.1.0 (2026-10-31)
- 受控角色与谓词词表（assets/vocab.liquid-vaping.json）；关系保留原文谓词。
- 必要关系模式required_patterns与scripts/compute_matches.py：自动核算confirmed/conditional，分歧进入B5裁决；沉默否定封顶、label_inferred关系不计、优先实体/关系原子三条防误判规则；match_adjudications裁决记录。
- 整机平台增加用户任务、产品状态、流程路径模板（液路/气路/压力平衡/电路/热路）。
- 平台合约platform_contracts：下游引用的目标平台定义。
- 新增维度：容量档、油仓可视、用户调节与显示；CTQ导向补证。
- 同级协作：peer_inputs、writebacks、peer_candidate子系统；旧选项映射legacy_option_map。
- 校验器：反模板、留出集、合约与模板引用、词表合法性。
- 附带共享层 references/shared-protocol/。
## 2.0
- 原版本。
