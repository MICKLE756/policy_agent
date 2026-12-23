---
name: discover-latent-needs
description: 潜在需求发现：用六条路（A 行为、B 流动、C 极端、D 时间、E 结构、F 重组）找用户没说出口的需求和新细分，交叉印证后写成潜在需求卡并自动定去向，验证通过的交给需求发现 skill。用于“找潜在需求”“新细分”“变通行为、DIY”“按卡补证”“跑某一路”。
---

**MI02 v3.7 联动约束：** 优先读主 Skill 的 `references/v37-restored-ln.md`。六路用于候选研究；自动grade仅机械复核，不能自动批准，旧卡未复验不重新分级；原历史卡和流程保留。

# 潜在需求发现（discover-latent-needs）

本包是封存的历史技能，不在国家报告热路径上。本仓库未安装 MV 调度和独立 SX 引擎。

需求发现 skill 处理**说出口的需求**；本 skill 找**没说出口的**：做了没说（L1）、条件未到（L2）、想不到（L3）、新细分（SEG）。两者共用需求账本：卡片验证通过后，作为新需求交给需求发现。

社媒语料由 **collect-social-corpus** 提供（A、B、C 三路的主要输入）。先确认那个 skill 可用。

## 0 先读

- `shared/boundary.md`：边界，每轮都执行
- `shared/evidence.md`：卡片怎么写、证据怎么分类、去向规则
- `ledger/cards.json`：现有卡片账本（美国已跑三轮，13 张卡）

## 1 选运行方式

| 方式 | 什么时候用 | 怎么开始 |
|---|---|---|
| 全量 | 每季度一次，或换市场 | `python3 scripts/cards.py plan` |
| 单路 | 只想看某一个镜头（例如新政策出台只跑 E） | `python3 scripts/cards.py plan --lane E`，再读 `lanes/E_structure.md` |
| 按卡补证 | 某张卡要补证据或升级（最常用） | `python3 scripts/cards.py plan --card L-12`：列出缺哪类证据、该跑哪几路、去哪些社区 |

用户没说方式时：账本里已有“待验证”的卡，默认**按卡补证**；没有账本或换市场，默认全量。

## 2 全量流程

1. **评论表统一格式**
   ```bash
   python3 scripts/records.py from-dn --dn <discover-needs 技能目录> --voc <评论表.xlsx> --mi06 <品牌结果 run.json> --run <需求发现 run.json> --out run/records.jsonl
   # 或者：python3 scripts/records.py from-csv 表.csv --id 行号 --date 日期 --text 内容 --segment 细分 --needs 需求 --out run/records.jsonl
   ```
2. **剔除模板化评论**（必须先做）：`scripts/tpl_filter.py`。近似重复规则会多标一些，人工抽看 10 条。
3. **D 时间线**、**F 重组线**：`scripts/lane_time.py`、`scripts/lane_recombine.py`，读法见 `lanes/D_time.md`、`lanes/F_recombine.md`。
4. **采集社媒**：调用 collect-social-corpus，按 A、B、C 需要的社区整批抽样并编码，至少包含一个可能给出反面证据的社区。得到 `summary.json`。
5. **A 行为、B 流动、C 极端**：`scripts/lane_social.py --summary … --ledger ledger/cards.json` 给出各路计数和每张卡的信号草稿；按 `lanes/A_behavior.md`、`B_flow.md`、`C_extreme.md` 读原文、写信号。
6. **E 结构线**：复用政策、竞争者、趋势专家的结果，只补最新事实（`lanes/E_structure.md`）。
7. **交叉印证、写卡**：把信号写进 `ledger/cards.json`。新需求开新卡（L-编号递增，不复用），按 `shared/evidence.md` 的字段顺序写全；**need 必须是用户自己的话**。
8. **定去向与检查**
   ```bash
   python3 scripts/cards.py grade      # 自动计算去向；与账本记录不一致的会标出
   python3 scripts/cards.py check      # 缺字段、宣称、隐藏类、反面证据未处理 → 必须为 0 错误
   python3 scripts/cards.py diff 上一轮.json ledger/cards.json
   python3 scripts/cards.py render --out run/潜在需求卡.html
   ```
   把 grade 的结果写进每张卡的 history。

## 3 交付

- 卡片页（render 生成）＋本轮报告：各路做了什么、样本量、关键发现、卡片变化、局限。
- **注册表建议**：哪些卡建议进入需求发现（开新需求、升级候选、补证），给出关联的需求编号。
- **验证设计草案**：对“待验证（强）”的卡，给问卷或概念测试的变量与抽样人群。
- 交接：渠道问题交渠道专家，合规问题交政策专家（卡片 override 写“交渠道”“受限”）。

报告里写清：哪些路这一轮没跑、社媒覆盖了哪些社区和平台、编码复核不一致率。

## 4 判断原则

- 价值在交叉印证：一路的信号再多也只是一类证据。
- 反面证据一定要找、一定要写，并据此修正规模或方向（例如“想戒卷烟的人不首选电子烟” → L-01 的分母只能是已在用电子烟的人）。
- 极端用户的解法分布说明需求在哪：解法集中在“控制”而不是“设备性能”，需求就是控制。
- 下降的信号同样有用：常常说明已有供给满足了一半，应修正现有课题而不是开新卡。
- 不确定是新需求还是已有需求的一个面时，先挂到已有需求上（override 合并），不要为了数量开新卡。


## 共享行业认知前置协议（专家群集成候选）
- 主持智能体必须先运行包根 `python group_entry.py prepare --workspace <行业工作区> --industry-id <行业ID> --region <地区> --purpose <研究目标>`。新行业缺底稿时按生成的 `bootstrap_request.json` 与 `bootstrap_prompt.md` 完成AI初始概要，再执行 `commit`；现有行业直接复用。
- 本专家开跑前执行 `python group_entry.py context --workspace <行业工作区> --expert LN`，实际读取共同 `core_brief.json/md` 和 `LN_context.json`，按需读取主责证据；仅读取不等于使用。缺失、跨行业、过期或未审批的证据不得充当确认事实。
- 输出主张必须有业务意义、证据/先验区分及证伪条件，报告证伪默认折叠，完整结构化字段保留。以 `receipt` 登记实际引用；主责状态变化由MV提交受影响主张复审，SX审核后更新唯一 industry_base。
- K0 通用前置工具与本专家原执行器分离；旧脚本直接调用不代表已执行K0，当前包只完成主持层接入规范与本地预检，未安装线上调度。原研究方法、版本及历史证据保留。


## 共享业务输出原则（接入候选）
阅读根目录 `core/shared/专家洞察与业务输出通用协议.md`。按照本专家自身的核心问题及读者已有行业认知提炼新增洞察；不把方法规则、常识或研究缺口作为业务结论；必须对主图表组与重要交叉分析给出真实解释或参考/缺口判定。证伪和详细出处默认折叠，必要的统计范围保留。本条为主持AI执行要求，非本专家内部代码已升级的证明。


## 共享Library数据接口（集团集成候选）
优先使用 `group_entry.py context` 中适用的Library引用，按研究对象、标签、范围、日期和证据状态查询共享知识。新来源与抽取任务统一提交Library；不得重复获取、覆盖历史数据或将候选值当正式事实。本专家仍负责自身专业语义、统计方法、结论与审核；现有算法可继续运行，正式迁移及外部取数适配待完成。仅实际调用和使用回执计入共享执行；不能将接入文档视为已运行。


## Library按需补证（共享强制调用协议 v1.1）
任何研究节点发现产品或信息缺口，先查Library；不足时使用共享服务`submit`提交明确的对象、地区/配置、所需字段、证据要求、用途、优先级及时间窗口。已有候选值可按证据边界立即复用；阻断本研究的关键需求标P0，由主持者当前调度`dispatch`，而非等待下一轮。Library统一复用来源、合并相同字段任务，主持者实际补证后`complete`；用`result`或`notifications`读取部分/完整结果，`consume-response`登记实际主张引用。未知与候选不视为确认；审批/专业语义由主责专家负责。没有实际调度或数据时报告阻断，不声称已获取。接口以`group_registry.json → shared_services.Library.request_entry/request_protocol`为准。


## Library v1.2 公共来源处理与补证（当前接入契约）
先消费 group_entry.py context 中实际适用的 Library 候选库。需要新信息时，优先查库并按字段提交工单；主责专家将明确的 missing_information 及具体对象、字段交给 library_pipeline.py gaps。获得新来源时采用 intake/plan/process/commit，适用字段一次规划，明示值与语义候选分离；不得自我批准、跨行业或跨配置复用。专业研究与判断仍由本专家负责。参照 `core/shared/Library/信息处理与补证流水线_v1.2.md`。本协议为主持者调用约束，不等于本专家内部所有算法已自动接入。


## MI06新版共享状态读取契约
若读取 `mi06-market-state/2.2-candidate`，按渠道、指标及时间独立消费；`channels` 为原指标观测，`retail_summary` 为R8金额汇总，`form` 为条件形态，`attrs` 为条件属性，`tag_coverage` 为有值权重。禁止把旧 `forms`/旧7月状态视为当前已核平台份额；旧算法未适配时登记缺口，不进行静默填补。
