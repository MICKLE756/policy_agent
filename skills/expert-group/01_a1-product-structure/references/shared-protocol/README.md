# 工程世界模型共享层 v2.0.0

A1产品结构平台、A2 VOC→CTQ、技术树、成熟度、机理库、失效库、A4组件材料工艺库是七个**同级专家**：各自只对自己的判断负责，但都读取彼此冻结后的输出。本包是它们共用的三样东西：

| 文件 | 作用 | 谁写 | 谁读 |
|---|---|---|---|
| `physics-skeleton.md` | 通用物理骨架“驱动力—保持力—通路—容量—时间”，以及如何为某个CTQ建立量级台账 | 机理库维护 | 七方 |
| `variable-dictionary.schema.json` + `<ctq>.variables.json` | 共享变量ID（V-*）。分支参数、机理参数、失效基本事件、试验测量项都引用同一ID。变量实例是数据，放仓库根 `data/a1/instances/` | 机理库提议，四方评审 | 七方 |
| `<ctq>.lifecycle-conditions.json` | 产品状态（PS-*）与工况（C-*）代码，绑定共享变量；A2 CTQ卡测试条件、失效库覆盖矩阵、A1平台状态、机理库场景共用。实例同放 `data/a1/instances/` | 优先由 research-operating-conditions 生成（`oc_tool.py codes`，有取证、证据身份与查全）；无工况研究时由编排者按 A1/A2/失效库/机理库提议手写，并标明未经工况取证 | 七方 |
| `collaboration-protocol.md` | 分层与运行顺序、依赖强弱、对象归属、快照与登记、依赖触发、证据独立性、联合验证矩阵（v2.0） | 编排者 | 全体 |
| `dependencies.json` | 机器可读的依赖表（skill-dependencies/2.0）：每个技能的层、顺序、负责对象、必读、有就读、回写。**只管工程世界模型七方**；政策研究专家群（K0/A1/MI01–MI11）的依赖登记在 `expert-group/shared/tools/dependencies.yaml`，两个作用域各为单一来源，不互相复制 | 编排者 | 全体；check_release.py、render_deps.py |
| `scripts/render_deps.py` | 从依赖表生成各技能 SKILL.md 的“上下游依赖”段，并检查是否一致 | — | 编排者 |
| `release-manifest.template.json` | 一次发布包含哪些快照、哪个快照读了哪个快照 | 编排者 | 七方 |
| `scripts/check_release.py` | 检查快照引用、ID悬空、单轮顺序、必读是否齐全、未声明依赖、回写只在刷新轮吸收 | — | 编排者 |
| `scripts/driver_ledger.py` | 按骨架计算驱动力/保持力量级台账（漏液实例内置压力项） | — | 机理库、失效库 |

原则：
1. **一个事实一处登记**。来源与原子主张进入共享证据库，四方用ID引用；引用次数不增加证据强度（按root_evidence_id去重）。
2. **分层单轮**。按运行顺序自上而下执行；同一轮只读排序在前的快照，读排序在后的只能用上一轮快照；回写提案只在刷新轮吸收。详见 collaboration-protocol.md。
3. **变量先于结论**。新增因果边、失效基本事件或验证项，先在变量字典中找到或新建变量ID，再写结论。
4. **CTQ实例不是模板**。`data/a1/instances/leak.*` 只是漏液的一个实例（已移出本包，见 docs/method.md P1）；新CTQ按骨架重新定义驱动项与保持项。

5. **状态与工况同码**。测试条件、覆盖矩阵和场景都写 PS-* × C-*，不各自命名生命周期。
6. **CTQ定义归A2**。各库引用A2的CTQ定义卡（ID＋版本），不自行重写判据；失效库原CTQ-LEAK-EXTERNAL由A2卡Q02.1接管。
