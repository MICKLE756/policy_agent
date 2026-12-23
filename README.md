# 国家政策研究报告

从仓库根目录运行。安装依赖用 `python -m pip install -r requirements.txt`。生产运行需要配置 `OPENAI_API_KEY`，会把原文或事实发送给配置的模型服务。下表用 ZX 代指国家代码。

默认使用远程容器。配置见 [环境示例](country-report/.env.example)。已有 .env 可沿用，未配置 COUNTRY_REPORT_BACKEND 时默认 container。请确认配置的服务支持 Skills、Containers、文件传输和 Responses 的托管 shell。程序在本地下载、提取文本和保存原件，远程执行模型分析与写作，结果回传后在本地校验并渲染 HTML。

| 用途 | 命令 |
| --- | --- |
| 从研究、下载到发布 | `python country-report/run.py ZX` |
| 从已下载原文开始 | `python country-report/drivers/make_report.py ZX` |
| 从已有事实开始 | `python country-report/drivers/draft.py ZX` |
| 只重写指定章节 | `python country-report/drivers/draft.py ZX --chapters baseline,duty,execution` |

## 目录与维护边界

| 目录 | 职责 |
| --- | --- |
| [country-report](country-report/CONTEXT.md) | Python 入口、流程编排、模型调用、国家配置 |
| [正式报告技能](skills/country-report/draft-country-vaping-policy/SKILL.md) | 唯一维护的报告技能。专题和章节提示在 references，模板在 assets，研究、渲染与校验脚本在 scripts |
| [expert-group](expert-group/) | 专家组入口、注册表、共享资料和工具 |
| [skills/expert-group](skills/expert-group/) | 专家研究规范和各阶段执行脚本 |
| [skills/legacy](skills/legacy/) | 仍有注册表引用的历史技能，删除前需核对依赖 |
| [tests](tests/) | 流程测试和技能测试 |
| datas、logs、reports | 原文与工作区、运行日志、发布的报告 |

报告技能路径由 [config.py](country-report/core/config.py) 定义。主程序通过 [runtime.py](country-report/core/flow/runtime.py) 加载同一份脚本和提示词。修改技能时无需复制到主程序目录。

## 离线检查

以下测试使用临时数据或检查项目文件，不需要 API 密钥。

```sh
python -m pytest -q tests/country-report tests/skills/country-report tests/skills/expert-group tests/skills/legacy
```

研究流程、证据口径和交付路径见 [方法文档](method.md)。开发接口、批次规则与诊断见 [开发契约](method-dev.md)。[运行说明](country-report/CONTEXT.md) 提供重跑建议。[历史问题记录](problems.md) 仅供追溯。
