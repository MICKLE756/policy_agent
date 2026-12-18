# AU v1.0 全局认知审核专家候选包

先读 SKILL.md 与首轮审核HTML；snapshot 存放29份报告、原规则与状态证据，text_index用于定位，原始报告不被修改。pilot 为真实但范围限定的主持AI审核，非独立审核。scripts/au.py 是前置记录核验，不替代模型与授权。

## 启动
```bash
python scripts/au.py inventory
python scripts/au.py prepare --expert MI02 --level L2 --units P47-01 P47-02
python scripts/au.py lookup --query 未匹配包装 --expert MI07
python -m unittest discover -s scripts -p 'test_*.py'
```
`--units`须由作者登记全部实际发布单元并独立核对，不用示例两项冒充完整。group_entry接入见integration/README.md；本轮未修改主群生产入口。浏览器截图脚本需要 playwright 和可用 Chromium，可按本机路径修改。
