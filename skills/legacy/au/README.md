# AU v1.0 全局认知审核专家候选包

先读 SKILL.md。本仓库只保留审核脚本和 review_policy.json。`snapshot_manifest.json`、29 份历史报告、text_index 和 pilot 截图不在检出里，不能按旧清单做全量审核。scripts/au.py 是前置记录核验，不替代模型与授权。

## 启动
```bash
python scripts/au.py inventory
python scripts/au.py prepare --expert MI02 --level L2 --units P47-01 P47-02
python scripts/au.py lookup --query 未匹配包装 --expert MI07
python -m unittest discover -s scripts -p 'test_*.py'
```
`--units`须由作者登记全部实际发布单元并独立核对，不用示例两项冒充完整。group_entry接入见integration/README.md；本轮未修改主群生产入口。浏览器截图脚本需要 playwright 和可用 Chromium，可按本机路径修改。
