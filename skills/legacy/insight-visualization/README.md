# VIS 洞察表达、可视化与持续学习专家 v1.1.0-candidate

基于 v1.0 的60种组件完整升级。新增优秀案例主动研究、失败反馈、持久化学习台账、独立案例审核及组件版本候选管理。保留旧报告模板、旧接口、原组件代码和历史回归证据。新增“小多图共同参考序列”可选参数，不增加组件种类。

## 快速查看
- `preview/VIS_案例研究库.html`：13项案例（10项外部原始来源案例/规范、3项内部经验/失败模式）；原始事实与自主归纳分离，原图链接或自绘示例，全部候选，未独立批准为经典。
- `preview/专家群_洞察可视化组件库_交互预览.html`：保留 v1.0 组件预览。
- `preview/MI09_共享可视化_迁移验证报告.html`：保留原实际迁移报告。
- `SKILL.md`、`references/learning_contract.md`：VIS0–VIS15 运行协议及学习/审批契约。
- `learning/seed/`、`learning/store/`、`learning/requests/`：种子案例、反馈、组件候选、追加日志、快照及待执行任务。
- `integration/VIS/`：群入口、AU 与 VIS 接线契约，尚未部署。

## 执行（Python 3.10+）
安装 `requirements.txt`；浏览器验收还需要 Playwright 和 Chromium。

```bash
python scripts/learn.py status
python scripts/learn.py recommend 共同基准 --include-candidates
python scripts/learn.py plan --as-of 2026-12-05
python scripts/build_casebook.py
python scripts/test_components.py
python scripts/test_learning.py
python scripts/check_browser.py preview/VIS_案例研究库.html --output evals/casebook_browser_checks.json
```

`run-research` 需要调用方明确配置受信任的真实研究 runner，禁止自动执行来源内容中的命令；本包未配置定时器、模型或浏览凭据。首批外部来源由本轮研究实际查阅网页文本，不是模拟搜索；测试 runner 则为明确隔离的合成 fixture。13项案例均处于候选状态，不冒充已独立验收。提案也未发布到生产。哈希链防止无意修改，不是签名。原图只在许可确认后保存；本轮保留原址、出处、原创摘要及自绘示例，不批量抓取第三方图像。

## 回归
`evals/regression.json`：60组件、37交互图，17项错误输入测试、MI09原14卡22个数据证据组件5个假设流程保全。`evals/learning_regression.json`：22项新学习/组件校验。`evals/casebook_browser_checks.json`：1440×900、390×844，六张交互图完成渲染、未发现页面横向溢出及外部网络请求。保留历史 v1.0 浏览器结果。未做独立读者理解实验及生产调度验证。
