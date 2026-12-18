# 专家群共用洞察可视化 Skill v1.0.0-candidate

## 交付与运行

本包提供60种实际实现的组件（37种 Plotly 交互图、23种原生结构/证据/规划组件），沿用 MI09 v2.7 的共享 CSS。演示数据均为合成样例，不代表电子烟行业或任何真实研究对象。MI09 迁移示范仅采用冻结的原研究快照，不是新研究结果。

1. 直接打开 `preview/专家群_洞察可视化组件库_交互预览.html`，搜索/按类别浏览，展开原始数据。HTML 内嵌 JS，无需 CDN；需启用 JavaScript。
2. 打开 `preview/MI09_共享可视化_迁移验证报告.html`，查看原14张趋势卡的27个组件（22个原证据组件+5个原假设流程）。保留原全维报告及全部研究底稿；此为组件迁移验证，并非完整生产报告替换。
3. 阅读 `SKILL.md`、`references/selection_playbook.md`、`references/component_registry.json` 和 `references/report.schema.json`。
4. 安装 Python >=3.10 及 `pip install -r requirements.txt`。
5. 运行示例：`python scripts/render.py --input examples/gallery.json --output gallery.html`；研究输入使用同一 JSON 合同。原 MI09：`python scripts/adapt_mi09.py --input examples/mi09_v27_frozen.json --output mi09.html`。
6. 回归：`python scripts/test_components.py`。浏览器检查另需 Chromium 和 Playwright。浏览器本地导航受容器策略限制，验收用 `page.set_content` 加载同一 HTML 字节；未验证用户本地浏览器配置。
7. `integration/MI09/` 附原 Skill 与追加共享组件调用规范的接入候选。Codex 合并前不得覆盖生产。其他专家尚未做接口适配，须逐一回归后再接线。

## 验收与边界

60种组件可生成；37种交互图在1440和390px真实 Chromium 中成功绘制；原MI09的7张统计图也完成双视口渲染。17项非法输入测试拒绝；MI09原22个组件的数据字段可逆对照、5条假设流程保持原状。未逐一进行所有图形内部元素的人工像素级审阅；浏览器检查仅覆盖两种视口、渲染错误、页面宽度、图片、筛选。区域图需提供真实边界坐标和适合的投影；合成区域示意不是真实地图。等高线的插值不等于真实测量。所有证据/图表都需要主责专家和发布审核者审核。未运行其他专家完整报告，未部署生产。Plotly 图表引擎自带开源许可证，内嵌于生成 HTML。
