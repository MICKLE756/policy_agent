# 共享参考（全体专家运行前读）

当前检出里，国家报告路径使用的共享材料是 `industry_base.json`（schema industry_base/1.1）。历史上的两份美国 HTML、`tools/industry_sync.py` 和 `04_Library_共享数据与知识工程` 不在本仓库，也不在国家报告九步里。

使用规则：
1. **开跑前**：读 `industry_base.json` 对齐口径。它是历史上下文，不是已批准的现行事实。
2. **不是结论来源**：正文引用数字时回到负责专家的最新状态文件，写明版本与截点。
3. **发现矛盾**：不自行改写共享底稿。国家报告由 `country-report/run.py` 编排。
4. **K0 入口**：`expert-group/group_entry.py`、`expert-group/group_registry.json` 和 `skills/expert-group/00_k0-industry-core/SKILL.md`。已有行业复用、新行业初始化、共同提要、专属上下文、实际引用回执及复审队列均由此准备。
5. **历史工具**：industry_sync 与 Library 流水线只用于旧仓库说明，不要按缺失路径运行。
