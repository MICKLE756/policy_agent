# 共享参考（全体专家运行前读）

这里放的是全体专家共用的背景材料：

- 美国电子烟行业综合报告.html —— 人读版，各专家结论的合并
- 美国电子烟行业基础情况.html —— 分模块事实底稿，含本版修订、待裁决冲突、数据新鲜度
- industry_base.json —— 机读版（schema industry_base/1.1）

使用规则（通用架构 v1.4 §13.5）：
1. **开跑前**：`python3 tools/industry_sync.py --brief MI07` 生成自己的背景卡，用来对齐口径、作为先验、发现该交给别人的问题。
2. **不是结论来源**：正文引用数字时回到负责专家的最新状态文件（如 MI06 market_state、MI08 policy_state），写明版本与截点。
3. **发现矛盾**：不自行改写；运行后用 `--after-run MI07 --order 负责专家 "主题" "内容"` 开修订单，负责专家重跑后 `--close-order RO-xxx` 关闭。未关闭前两种说法并列、标明口径。
4. **运行后**：先写自己的状态文件，再 `python3 tools/industry_sync.py --after-run MI07 --note "本次改了什么"`。
5. **何时重建**：`sources.yaml` 的 `update_mode`。默认 `batch`：只记录变化，本轮成员（`round.members`）全部收尾或你说“更新综合报告”时统一重建；`on_change`：任一专家更新即重建。MV 每月检查一次，结果在月度简报第 6 块。
6. **重建后**：`python3 tools/industry_sync.py --record` 记录指纹，开始新一轮累积。

记录文件：`change_log.json`（每次运行收尾）、`revision_orders.json`（修订单）、`sync_status.json`（最近一次检查）。

## 新行业入口（集成候选）
包根 `group_entry.py` 和 `group_registry.json` 提供K0前置入口。已有行业复用、新行业初始化、共同提要、专属上下文、实际引用回执及复审队列均由此准备；原industry_sync保留供历史与生产适配。详见 `K0/SKILL.md` 和包根升级说明。
