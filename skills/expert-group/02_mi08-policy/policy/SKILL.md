---
name: mi08-policy-expert
description: 'MI08 法规政策专家入口：回答“某产品在某州从哪天起能不能卖、影响多大、政策往哪走”，输出变化与日历、可售矩阵、趋势、扩散、暴露度与产品含义报告；局部问题只跑最小子图。提到 MI08、电子烟法规、名录法、PMTA、口味禁令、一次性禁令、可售州、政策趋势时使用。'
version: 18.0.0
conforms_to: 专家 Skill 架构规范 v1.1；产品创新专家群通用架构 v1.4
---

# MI08 法规政策专家（入口）

MI08 由四个 Skill 组成：本入口负责路由、维度树、确定性政策层（T1／T2／T3／暴露度）、校验与报告；三个阶段 Skill 负责研究：
- `mi08-0-landscape`：国家目录、覆盖矩阵、工具家族、深研队列；
- `mi08-a-policy-world`：逐法证据、六状态、逐法研判、约束记录、扩散研判、综合趋势；
- `mi08-b-product-implications`：合规设计空间、市场结构变化、消费者需求与排序。

## 先判断模式
1. **局部问题**（最常见）：按“局部问答五步”回答，不跑全流程。
2. **增量更新**：有新事件或到了证伪检查日 → 只更新受影响的政策、约束与主题，再重跑代码层。
3. **全量报告**：首次建库或范围变化 → 0 → A → 约束 → 代码层 → B → 校验 → 报告。

## 局部问答五步
1. 问题 → 维度：查 `spec/routing.yaml` 的同类问题，选出 `spec/dimensions.yaml` 中的维度（P01—P15）。
2. 维度 → 最小子图：按 `spec/dag.yaml` 依赖机械回溯（`scripts/route_test.py` 中 `closure()`），不凭感觉跳过前置节点。
3. 先查库：读最近的 `run.json`（冻结快照、约束、矩阵、日历、扩散、暴露度、趋势）；只有缺的节点才运行。
4. 取数阶梯（`spec/sources.yaml`）：L1 快照与用户数据 → L2 文档库 → L3a 官方原文 → L3b 二手（标“待核”）→ L4 其他专家 → L5 AI 先验（只做排序与档位）。法律状态与日期只有 L3a 能定论。
5. 作答：事实（带来源与证据层级）→ 判断（方向、档位、证伪条件）→ 范围说明（跑了哪些节点、缺什么）。

## 共享背景：开跑前读、运行后记

- **开跑前**：读 `expert-group/shared/` 的行业底稿与 `core_brief`，对齐口径、作为先验、找该交给别人的问题；**不作为结论来源**——引用别人的数字回到 `workspaces/<国家>/` 里对方本轮的状态文件，写明版本与截点。
- **运行中**：发现与底稿或别的专家矛盾时，不改写别人的结论，记入 `group_entry.py` 的复审队列。修订顺序：口径与数据归负责专家（如规模归 MI06、法规状态归 MI08）；负责专家重跑后关闭。
- **运行后**：先写自己的状态到 `workspaces/<国家>/`，经 `group_entry.py` 的 `receipt` 与 `register-state` 登记。受影响主张由 SX 汇总复审后更新底稿；当前活专家里没有 MV，不调度它。

## 硬规则
1. 中央/超国家准入与辖区层规则分开说：“在审＋执法低优先”不是合法许可（US 联邦、EU TPD 都适用；无中央准入层的国家此条不涉及）。
2. 产品属性只用共享本体 `references/shared/product-ontology.yaml`；与 MI04 结构层同一词表。
3. 约束记录由 A4c 单一写者产出，必须回溯到条款或新增检索项（`references/mi08/constraints-contract.md`）。
4. 候选证据不进入可售矩阵；二手来源只能“交叉印证”，不能单独定法律状态。
5. 趋势用 outlook-v3：正面判断＋档位＋最早时间＋证伪条件与检查日＋业务含义；不用数字概率；两个窗口不得复用同一组条件。
6. 覆盖矩阵中“高影响×未检索”的格（关税、即将生效的下层辖区法）必须升为 P1 缺口或在本轮处理。
7. 排序看市场重要性（人口或销量暴露、节点临近），不看条目或新闻数量。
8. 暴露度只用 MI04、MI06 在 `workspaces/<国家>/` 登记过的数据与人口代理，写明假设，不编造辖区级销量。渠道类证据走 Library 已登记来源；当前没有 MI07 状态文件，不引用它。
9. 数据或证据不足时写“无法判断＋缺什么＋下一步”，不补造。
10. 每次踩坑写入 `evals/regression.yaml` 并在 `scripts/validate.py` 中实现。
11. 约束或政策有变化时，B-III 消费者需求必须按触发重跑（`mi08-b-product-implications` 的 B3a→N0—N5→B3c），不得把上一轮需求报告直接放进本轮报告；引擎缺本轮 `b3_run.json` 即校验失败。
12. 正式报告只写当前结论，不写版本对照（“上一版漏掉”“本版新纳入”等）；版本差异写入 `CHANGELOG.md`。渲染器遇到这类用语会拒绝输出。
13. 执行强度看市场结果，不只看执法行动：有可识别处理、可比趋势及合格对照时使用差中差；仅有辖区 × 月数据时先给同窗描述和反例（共享 FMCG 辖区级数据只读，见共享数据登记表）；没有分母不打强弱分。
14. 名录辖区等计数一律按“某日在执行”，并列出排期、成法未执行、候选的辖区数；不得出现无口径的“约 N 个”。
15. 地图版只能由 `render_map.py` 从 run.json 生成；页面判定函数必须与 `policy_layer.eval_state` 一致，`--check` 逐格比对不一致即拒绝输出。不得在页面里重写规则。

## 命令
```bash
SK=<本 Skill 目录>
# 全量：读冻结快照 + 目录 + 需求报告数据 + 本轮输入（constraints/archetypes/forecasts/implications/research.json 位于 RUN_DIR）
python3 $SK/scripts/engine.py --run $RUN_DIR --snapshot snapshot.json --inventory inventory.json --needs needs.json --mi04 <MI04 run.json> --today YYYY-MM-DD
# --needs 必须是本轮 B-III 需求包。引擎读取该文件，不再改读运行目录里的另一份 b3_run.json。
# 国家报告 HTML 由第 9 步成稿。下面的 render.py / render_map.py 是美国州视图，不用于国家报告。
python3 $SK/scripts/render.py --run $RUN_DIR --snapshot snapshot.json --out $RUN_DIR/report.html
# 地图版（按州读的第二视图；--check 用 node 逐格比对引擎）
python3 $SK/scripts/render_map.py --run $RUN_DIR --tiles $SK/references/shared/state_tiles.json --out $RUN_DIR/map.html --check
# 兼容历史增量数据（非必需模块）：$RUN_DIR/acquired/recursion.yaml（events／enforcement／exposure／social／predictions／counts／state_layer）→ 报告“近期更新与执行强度”与地图版
python3 $SK/scripts/route_test.py --run $RUN_DIR --out $RUN_DIR/route_test.html
# 从 v15 报告 HTML 迁移冻结快照（迁移不等于重新研究）
python3 $SK/scripts/migrate_v15.py --html <v15 A 报告.html> --out snapshot.json
```
输入样例见 `assets/*.example.json`。依赖：python3、pyyaml、beautifulsoup4（仅迁移）。

## 参考文件
- 共享规范：`references/shared/`（判断协议、时间口径、报告契约、AI 先验、文档召回、产品本体）
- MI08 规范：`references/mi08/`（约束合同、可售矩阵、扩散、暴露度、outlook-v3、报告契约 v16）
- 规格：`spec/`；评测：`evals/`；修订记录：`CHANGELOG.md`


## 共享行业认知前置协议（专家群集成候选）
- 主持智能体必须先运行包根 `python group_entry.py prepare --workspace <行业工作区> --industry-id <行业ID> --region <地区> --purpose <研究目标>`。新行业缺底稿时按生成的 `bootstrap_request.json` 与 `bootstrap_prompt.md` 完成AI初始概要，再执行 `commit`；现有行业直接复用。
- 本专家开跑前执行 `python group_entry.py context --workspace <行业工作区> --expert MI08`，实际读取共同 `core_brief.json/md` 和 `MI08_context.json`，按需读取主责证据；仅读取不等于使用。缺失、跨行业、过期或未审批的证据不得充当确认事实。
- 输出主张必须有业务意义、证据/先验区分及证伪条件，报告证伪默认折叠，完整结构化字段保留。以 `receipt` 登记实际引用。MV 调度未安装。SX 只保留主持协议，不自动改写 industry_base。国家报告不跑 group_publication 批准流。
- K0 通用前置工具与本专家原执行器分离；旧脚本直接调用不代表已执行K0，当前包只完成主持层接入规范与本地预检，未安装线上调度。原研究方法、版本及历史证据保留。


## 共享业务输出原则（接入候选）
阅读仓库 `expert-group/shared/专家洞察与业务输出通用协议.md`。按照本专家自身的核心问题及读者已有行业认知提炼新增洞察；不把方法规则、常识或研究缺口作为业务结论；必须对主图表组与重要交叉分析给出真实解释或参考/缺口判定。证伪和详细出处默认折叠，必要的统计范围保留。本条为主持AI执行要求，非本专家内部代码已升级的证明。


## 共享Library数据接口（集团集成候选）
优先使用 `group_entry.py context` 中适用的Library引用，按研究对象、标签、范围、日期和证据状态查询共享知识。新来源与抽取任务统一提交Library；不得重复获取、覆盖历史数据或将候选值当正式事实。本专家仍负责自身专业语义、统计方法、结论与审核；现有算法可继续运行，正式迁移及外部取数适配待完成。仅实际调用和使用回执计入共享执行；不能将接入文档视为已运行。


## Library按需补证（共享强制调用协议 v1.1）
任何研究节点发现产品或信息缺口，先查Library；不足时使用共享服务`submit`提交明确的对象、地区/配置、所需字段、证据要求、用途、优先级及时间窗口。已有候选值可按证据边界立即复用；阻断本研究的关键需求标P0，由主持者当前调度`dispatch`，而非等待下一轮。Library统一复用来源、合并相同字段任务，主持者实际补证后`complete`；用`result`或`notifications`读取部分/完整结果，`consume-response`登记实际主张引用。未知与候选不视为确认；审批/专业语义由主责专家负责。没有实际调度或数据时报告阻断，不声称已获取。接口以`group_registry.json → shared_services.Library.request_entry/request_protocol`为准。


## Library v1.2 公共来源处理与补证（当前接入契约）
先消费 group_entry.py context 中实际适用的 Library 候选库。需要新信息时，优先查库并按字段提交工单；主责专家将明确的 missing_information 及具体对象、字段交给 library_pipeline.py gaps。获得新来源时采用 intake/plan/process/commit，适用字段一次规划，明示值与语义候选分离；不得自我批准、跨行业或跨配置复用。专业研究与判断仍由本专家负责。参照 `expert-group/shared/Library/信息处理与补证流水线_v1.2.md`。本协议为主持者调用约束，不等于本专家内部所有算法已自动接入。


## MI06新版共享状态读取契约
若读取 `mi06-market-state/2.2-candidate`，按渠道、指标及时间独立消费；`channels` 为原指标观测，`retail_summary` 为R8金额汇总，`form` 为条件形态，`attrs` 为条件属性，`tag_coverage` 为有值权重。禁止把旧 `forms`/旧7月状态视为当前已核平台份额；旧算法未适配时登记缺口，不进行静默填补。

## 全维研究与精选发布
全量运行先建立国家与州政策版图，再生成适用对象、日期精度、司法或实施条件清楚的政策事件。A 阶段遵循 `policy-world/references/dated-enforcement.md`（同级阶段包）。B 阶段遵循 `product-implications/references/market-and-needs.md`（同级阶段包），从 A1/MI04 身份、MI06 零售、MI07 渠道及需求研究交叉验证，分别给出可见市场结果和剩余需求。对比广度与金额、纳入反例，保留历史维度的对应关系。按群入口执行独立的逐条发布复审，再交接全维报告、精选报告、底表和状态。国家或案例发生变化时重建受影响事实、市场观察、判断和图表；归因强度依实际证据确定。


## 正式报告的可执行检查

0 阶段确定目录边界；A 阶段按法条、执法、历史版本分别形成有条件的日期事件；B 阶段同步判断交易结果和剩余产品需求。除从预设问题研究，另从个案、跨州反向变化和商品供给中独立提炼候选判断。将 15 个研究维度和原有证据档案放入全维材料。高价值与必要行业基线由独立读者逐项决定是否进入深度版。

专家主动追问适用对象与交易环节、真正的管制起点、实施与处罚差距、司法对产品状态的影响、制度跨州扩散、临界产品结构、名录与具体商品身份、商品广度与销售量分化、合规选择与实际使用者行动、未来分岔与证伪条件。研究问题根据行业、产品、资料与决策调整。每条公开判断附其可核事实及业务含义。

国家报告 HTML 由第 9 步成稿，不走本技能的 `render.py`。引擎目录运行 `python scripts/verify_release.py 08_engine/mi08_run`，检查 `policy_state.json` 的 schema 为 `policy_state/1.0`，且 `as_of` 与 `run.json` 的截点一致。旧发布包仍对同一目录运行 `python scripts/verify_release.py RELEASE`，核 snapshot 指纹、主张和图。历史 `engine.py` 的单法快照与 `render_map.py --check` 可供复算旧情景；重算现行可售矩阵时先补齐商品和辖区输入、过渡与冲突，不将历史结果自动改成新日期。全国覆盖、当次定点复核、实际市场数据覆盖各留独立日期。


## 精简交接：专题综合为必做
全量雾化政策研究直接执行本入口、三个阶段 Skill 及 `references/mi08/专题综合合同.md`，以原生底表与研究合同验收。无需安装额外的学习或裁决模块。缺证时由研究者直接补查；保留证据范围和无法判断项。
