"""主持层：A1 与 MI08 各阶段的统一入口（method.md 1.1）。

两种阶段同层不同式：

- 模型阶段 :func:`run_stage`——读技能包规则（``SKILL.md`` + 阶段 references）与上阶段
  产物，用 research_text 让模型联网研究，交回一个 JSON
  信封；按阶段契约把信封各键落成 ``datas/workspaces/<国家>/<阶段目录>/`` 的产物文件
  （method.md 3.1），跑该包校验脚本，再经 ``group_entry.receipt`` / ``register_state`` 登记。
- 脚本阶段 :func:`run_engine`（第 8 步）——不调模型。集齐第 6、7 步产物进
  ``datas/workspaces/<国家>/08_engine/mi08_run/``，把版图 ``inventory.json`` 英键转中键，
  运行引擎，交第九步统一渲染。snapshot、inventory 或六份输入缺位硬停（method.md 1.3）。

第 6 步直接产生引擎格式的政策快照。大批事实先按记录分组归纳。状态登记按专家覆盖（``state_registry.json`` 一专家一条，后阶段覆盖前阶段，
各阶段清单仍落盘为 ``<stage>_state.json``）。
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import shutil
import subprocess
import sys
from pathlib import Path

from ..config import workspace_for  # noqa: F401  （stages/drivers 从这里转引）
from ..expert_group_loader import load as _load_group_entry

logger = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parents[3]
_EXPERT_GROUP = _REPO_ROOT / "skills" / "expert-group"
_MI08_POLICY = _EXPERT_GROUP / "02_mi08-policy" / "policy"

_INDUSTRY = "e-cigarette"
_PURPOSE = "国家电子烟政策基线与版图"


# ---------------------------------------------------------------------------
# JSON 信封解析（K0 / 版图同源，全主持层只此一份）
# ---------------------------------------------------------------------------

def _fence(text: str) -> str:
    match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if match:
        return match.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start >= 0 and end > start:
        return text[start:end + 1]
    return text


def host_json(text: str, label: str) -> dict:
    """主持模型须只回一个 JSON 对象；非法时打印前 500 字并退出。"""
    try:
        data = json.loads(_fence(text))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"{label} 没有返回合法 JSON：{exc}\n{text[:500]}") from exc
    if not isinstance(data, dict):
        raise SystemExit(f"{label} 没有返回 JSON 对象：\n{text[:500]}")
    return data


def host_research_json(api, stage: str, prompt: str, label: str) -> dict:
    """主持研究返回 JSON 对象。解析失败时带反馈重试，最多三次。"""
    from ..remote.respond import research_text
    feedback = ""
    last = None
    for attempt in range(3):
        try:
            return host_json(research_text(api, stage, prompt + feedback), label)
        except SystemExit as exc:
            last = exc
            logger.warning("%s 第 %d 次未返回合法 JSON", label, attempt + 1)
            feedback = ("\n上一轮没有返回合法 JSON 对象。请只输出一个完整 JSON 对象，"
                        f"不要围栏或其他文字。错误：{exc}")
    raise last


# ---------------------------------------------------------------------------
# 阶段注册表：喂什么规则、交什么产物、过什么校验
# ---------------------------------------------------------------------------

# validators: (技能包相对路径, 脚本相对路径, argv 模板)。{file}=产物绝对路径，{ws}=工作区。
STAGES: dict[str, dict] = {
    "a1": {
        "expert": "A1",
        "skill": "01_a1-product-structure",
        "dir": "02_a1",
        "refs": ["references/contract.md", "references/methods.md",
                 "references/liquid-vaping.md", "references/v21-structure-contract.md",
                 "references/tagging-v32/protocol.md", "references/market-bridge/protocol.md",
                 "assets/vocab.liquid-vaping.json"],
        "inputs": ["01_k0/core_brief.json"],
        "outputs": {"bundle": "a1_bundle.json"},
        # 证据门是确定算法：信封落盘后先回填 computed，再交校验（method.md 第 2 步）
        "post": [("01_a1-product-structure", "scripts/compute_matches.py", ["{file}"])],
        "validators": [("01_a1-product-structure", "scripts/validate_bundle.py", ["{file}"])],
        "state": "a1_bundle.json",
        "brief": "按 B1—B6 给该国电子烟建结构平台库雏形：代表性公开样本（官方型号页/说明书/"
                 "拆解/专利）双向召回，归纳整机原型与关键子系统，如实记录覆盖缺口。",
        "contract": """输出一个 JSON 对象，唯一顶层键 "bundle"，即 A1 bundle（落盘后先经 compute_matches.py
回填 matches.computed 与 coverage.match_disagreements，再过 validate_bundle.py 校验）：
- schema_version 必须是字符串 "2.2"（勿加任何前后缀，否则 v2/v2.1/v2.2 门禁不生效）。
- 根键全部给键（可空集合给空值）：schema_version/title/scope/sources/dimensions/samples/entities/
  relations/structures/interfaces/interface_groups/combinations/comparisons/prototypes/matches/
  classification_decisions/platform_contracts/cards/coverage/runs/round/vocab_version/legacy_option_map/
  peer_inputs/writebacks。对象 ID 各自唯一，所有交叉引用必须存在。
- scope{industry,region,as_of,mode,text,geography,exclusions,classification_version}；mode="taxonomy"
  时 cards 可 []，"full"/"cards" 时至少一张卡。
- sources 每项：id/title/url/kind/locator/scope/root_evidence_id/read_status(original_read|
  inherited_summary)/access_date。证据门只认 original_read 来源支撑的事实。
- dimensions 每项：id/name/definition/required(布尔)/applies_to/seed_or_discovered/source_ids；
  required=true 的维度每个样本 facets 都必须有对应条。
- samples 每项：id/name/unit_type(product_model|patent_embodiment|supplier_platform)/status/signature{}/
  facets{}/evidence_unit/role(seed|holdout|boundary)/market_scope/source_ids/confidence(高|中|低|未知)/
  reason；holdout 样本 ≥20%（否则给 coverage.holdout_note）。facets 以维度 id 为键：
  {value,state(known|unknown|conflict|not_applicable),kind,source_ids,locator,confidence,reason}；
  state=unknown 时 value=null、known 时 value 非 null；kind=product_fact/manufacturer_disclosure/
  patent_disclosure 必须有 source_ids 与 locator。
- entities 每项：id/sample_id/name/role/attributes/source_ids；role 只许用词表 roles 的键
  （R-SYSTEM/R-RES/R-WICK/R-HEATER/R-BATT/R-MOUTH…以词表 JSON 为准），原文名称写 name，不许自造角色词。
- relations 每项：id/sample_id/from_id/to_id（两端必须是同样本的 entities）/predicate/source_label/
  condition/kind/source_ids/locator/confidence/reason/support；predicate 只许用词表 predicates 的键
  （contains/houses/feeds_liquid_to/gates_liquid/conducts_air_to/vents_to/couples_to/seals/actuates/
  resets/controls/electrically_connects/charges/corresponds_to/adjusts_output/made_of/co_assembled），
  原文措辞写 source_label；support 取 source_stated（原文直述，证据门只认它）|label_inferred|ai_inferred。
- prototypes 每项：id/name/definition/required_relations[](字符串)/required_patterns[]/level(system|
  subsystem|variant)/parent_ids(不许循环)/subsystem/assessments{existence,independence,typicality,
  adoption}/origin(a1_samples)/variants[]/exclusions[]/sample_ids[]/source_ids[]/confidence/reason/status。
  required_patterns 是证据门原子数组（见 v21-structure-contract.md）：{type:"entity",role,attrs?,
  min_count?,label?}、{type:"facet",dimension,value_in:[...],negate?}、{type:"relation",predicate,
  from:{role},to:{role},condition?,label?}。level="system" 另给三键（字典数组，不是字符串数组）：
  user_tasks[]={task(词表 tasks 键 UT-*),applies(yes|no|conditional),basis}；
  product_states[]={state(词表 states 键 PS-*),applies,basis}；
  flow_templates[]={flow(liquid|air|pressure_balance|power|heat|information),chain[词表 roles 键],
  interfaces[],supported_by[样本ID],status(sample_supported|partially_supported|generic_assumption|unknown)}。
- matches 每项：id/sample_id/prototype_id/status/reason/source_ids/missing_relations[]；status 取
  confirmed|conditional|evidence_missing|rejected|combination，confirmed 时 missing_relations 必须空。
  status 宁低勿高：只有该样本对 required_patterns 每个原子都有 original_read 直接事实支撑（facets/
  entities 为三类事实 kind+locator，relations 另需 support="source_stated"）才可写 confirmed，部分满足
  写 conditional，否则 evidence_missing——computed 由 compute_matches.py 复算，自报 confirmed 而复算
  不过会直接判校验失败。computed 字段不要写，由脚本回填。
- platform_contracts 每项（12 键全给）：id/name/version/system_id(prototypes 中 system 级 id)/
  subsystem_rules{required[],allowed[],excluded[]（每项 {id(原型id),reason}）}/axis_values/tasks/states/
  flow_templates/anchor_samples/unknowns/downstream_refs。
- classification_decisions 每项：id/sample_ids/decision(existing_instance|variant|new_subplatform|
  new_system|combination|insufficient_evidence|revise_taxonomy)/level/reason/evidence_ids/next_action。
- cards 若给：id/prototype_id/title/summary/claims[]/images[]/modules[]/paths[]/variants[]/gaps[]；
  claims 每项 id/text/kind(七枚举)/confidence/reason/source_ids；images 必须含 appearance 与 internal
  两个槽位，无图写 {role,status:"missing",relation(corresponding_product|manufacturer_system|
  analogous_patent|analyst_schematic),caption,reason}；status="available" 必须 path 文件存在或给
  embedded_data_url。
- coverage{}：summary/gaps/unmatched_sample_ids/dimension_counts/cross_checks/not_searched/
  match_disagreements/ctq_focus/holdout_note。dimension_counts{维度id:{known,unknown,conflict,
  not_applicable}} 必须按 samples.facets 实际逐条统计（校验器会真算，不一致判失败）；
  match_disagreements 写 []（compute_matches.py 回填）。
- runs 六条 id 为 B1—B6：inputs/queries/evidence_ids/decisions/outputs/gaps/status。
- round 用整数（首轮 1）；vocab_version 用词表文件的 vocab_version；legacy_option_map/peer_inputs/
  writebacks 无则 {}/[]/[]，writebacks 每项 status 取 proposed|applied|rejected。
- 反模板：samples.facets、relations、prototypes 的 reason 各不得雷同（同一文案超 30% 判模板失败）；
  所有 source_ids 必须能回溯到 sources。""",
    },
    "landscape": {
        "expert": "MI08",
        "skill": "02_mi08-policy/policy-landscape",
        "dir": "03_landscape",
        "refs": ["references/contract.md", "references/discovery.md"],
        "inputs": ["01_k0/core_brief.json"],
        "outputs": {"inventory": "inventory.json"},
        # seal 冻结 content_hash 后再 validate（合同：哈希覆盖除 snapshot 外全部内容）
        "post": [("02_mi08-policy/policy-landscape", "scripts/inventory.py", ["seal", "{file}"])],
        "validators": [("02_mi08-policy/policy-landscape", "scripts/inventory.py",
                        ["validate", "{file}", "--require-survey"])],
        "state": "inventory.json",
        "brief": "为该国电子烟政策建轻量版图：只确定研究哪些官方来源（制度权限图/业务价值链/"
                 "政策生命周期三条线索查漏），不交条款解释、不做逐法深研；缺口允许存在但必须可见可交接。",
        "contract": """输出一个 JSON 对象，唯一顶层键 "inventory"，即政策版图（scripts/inventory.py 先
seal 冻结 content_hash 再 validate 校验）：
- schema_version 必须是 "mi08-policy-inventory/1.0"。
- snapshot{inventory_id,version,as_of,mode("baseline"),scope{country,product,included_jurisdictions,
  excluded_jurisdictions,limitations},content_hash}；content_hash 写空字符串（seal 回填）。
- policies/sources/coverage 三个数组都非空、ID 各自唯一；所有 source_ids 与 related_policy_ids
  引用必须存在。
- policies 每项字段全部给非空值（空字符串/None 判缺失；无编号填「未编号」，无会期填「不适用+原因」）：
  policy_id(辖区+本国立法体例标识+编号，无编号用稳定名称键)/policy_family_id/name/official_title/
  instrument_number/session(会期或法典编目，按本国体例)/instrument_type/jurisdiction/authority/status/
  status_as_of/product_scope/business_stages/relevance/priority(P1|P2|P3)/priority_reason(必须同时含
  市场暴露与节点临近两项判断)/source_ids(至少一个)/related_policy_ids[](只引用本数组内 policy_id)/
  discovery_status(verified 核过正文|candidate 仅搜索摘要)/deep_research_status(not_started|in_progress|
  complete|deferred；deferred 必须给 defer_reason)/key_dates(日期+性质)/instrument_family(directory|
  flavor|disposable|origin|presentation|tariff|other)/market_weight(辖区人口或销量占比，来源入 sources)。
- research_queue[]：P1 且 deep_research_status 不是 complete/deferred 的政策必须有条目：
  {policy_id,questions[],priority,reason}；关联政策不在本轮目录时建 candidate 条目，不留悬空关联。
- coverage 每项：coverage_id/jurisdiction/topic/product_scope/business_stage/status(found|
  searched_no_match|not_searched|inaccessible|not_applicable)/source_ids/query(实际检索词)/
  checked_at(ISO 日期)/gap/next_action；status=not_searched|inaccessible 必须给 next_action；
  高影响主题（关税/HTS、即将生效的下层辖区法、准入门槛）not_searched 时 research_queue 要有 P1 条目。
  最低覆盖门：每个管辖层的立法/公报/主管机构/司法执行入口各一行，每个价值链主题各一行；
  searched_no_match 不是「无法规」，访问失败/已查未发现/不适用不可互换。
- family_scan[]（合同 1.1）：每个工具家族一行{family,scan_scope,scanned_at,found_jurisdictions[],
  candidate_jurisdictions[],unscanned_jurisdictions[]}；单一辖区国家给全国一行，不虚构下层辖区。
- changes[] 本轮新建可 []（若给：policy_id/field/old_value/new_value/reason/source_ids）。
- sources 以官方来源为主（source_type: legislation|regulator|guidance|court|statistics|survey），
  每项 source_id/title/url/publisher/source_type/accessed_at/read_status/permitted_use；
  官方入口不可读时记镜像性质，不伪装已核官方；新闻与行业评论不进 sources。
- 调查与行业监测（source_type=survey：行业调查、高校预印本、NGO 统计、渠道监测）在
  method.md 5.5 与该国 source_map 声明 survey 时为准入必配——非官方性质不构成拒绝理由，
  只喂行业基线与执法效果对照，不支撑「现行规定」。**配额**：survey 源 ≥6 项，逐主题
  至少一项——用户规模与使用率／设备与一次性占比／青少年使用／非法市场与查获／渠道与价格；
  确不可得的主题在 coverage 写 searched_no_match＋实际检索词，不得静默缺项。
- 时间窗：以截止日前 2–3 年材料为主，不足支撑报告各章时回溯至 5 年；窗口外仍在适用的
  基础法作锚点收录；窗口内重大修法/征求意见/执法转向不得留无解释空窗（method.md 5.2）。""",
    },
    "policy-world": {
        "expert": "MI08",
        "skill": "02_mi08-policy/policy-world",
        "dir": "06_policy-world",
        "refs": ["references/contract.md", "references/case-contract.md",
                 "references/dated-enforcement.md"],
        "extra_refs": [("02_mi08-policy/policy", "references/mi08/constraints-contract.md"),
                       ("02_mi08-policy/policy", "references/mi08/outlook-v3.md"),
                       ("02_mi08-policy/policy", "references/mi08/sellability.md"),
                       ("02_mi08-policy/policy", "references/mi08/diffusion.md"),
                       ("02_mi08-policy/policy", "references/shared/product-ontology.yaml")],
        "inputs": ["01_k0/core_brief.json", "03_landscape/inventory.json",
                   "02_a1/a1_bundle.json", "05_facts"],
        "outputs": {"snapshot": "snapshot.json", "constraints": "constraints.json",
                    "archetypes": "archetypes.json", "forecasts": "forecasts.json",
                    "law_families": "law_families.yaml", "law_dossiers": "law_dossiers.json"},
        # 归族覆盖是机械可算量：模型可能遗漏条目，落盘后按版图 policy_family_id
        # 补全（同 compute_matches「模型不自证」口径，method.md 第 6 步）
        "post": [("02_mi08-policy/policy", "scripts/cover_law_families.py", ["{ws}"])],
        "validators": [("02_mi08-policy/policy-world", "scripts/validate_engine_stage.py", ["{ws}"])],
        "state": "snapshot.json",
        "brief": "对版图内该国电子烟核心法规逐法采集（条款/六状态/日期/执行），写成引擎可直接"
                 "消费的 A 阶段产物：冻结快照、约束记录、产品原型、双窗口趋势、法规族与逐法档案。",
        "contract": """输出一个 JSON 对象，顶层六键（雏形轮直产引擎格式，不建 v1.0 世界模型）：
1. "snapshot"：{source_report, as_of(=本阶段输入的截止日期参数，逐字照抄), policies[]}；policies 每项：
   policy_id(沿用本国版图编号)/name/lead(一句话 current_summary)/states{法律适用,实施准备,司法限制,过渡/例外}
   （值含 ISO 日期，引擎按日期提日历）/clauses[](每项 id,text,locator)/events[](每项 date,title)/
   forecasts[](每项 judgment,window)。至少覆盖版图 policies 里 priority=P1 的全部法规。
2. "constraints"：{as_of, scope:{country}, constraints[], families, population, names, central}。
   - constraints 按 constraints-contract：id(C-<家族>-<辖区>[-行为])/jurisdiction(单一辖区国家用国家码)/
     family(directory|flavor|disposable|origin|presentation|tariff|tax…)/kind(prohibit|gate|condition|note)/
     actions[]/effective_from(ISO 或 current)/when|logic|unless|ambiguous_if/allow_access(gate 用 market_access 取值)/
     condition_label/certainty(deep|catalog|new；candidate 一律写 note)/refs(政策ID，用；分隔，只可引用
     snapshot.policies 的 policy_id 或版图 inventory 的条目；本轮新发现不在此引，转交第 7 步)。
     when/unless/ambiguous_if 的每个值必须是共享本体（references/shared/product-ontology.yaml，已附）
     该属性允许值的字符串数组（如 {"battery_rechargeable": ["contains_non_rechargeable"]}）；不写布尔、不写裸字符串、
     不写本体没有的取值（如「待核」——不确定写进 note 或 condition_label，不进条件键）。
   - families 四键齐全（directory/flavor/disposable/origin，无则空数组）：directory 行
     [辖区, 成法年, gate_from, eligibility, status, certainty, refs, note]；flavor 行
     [辖区, 成法年, from, flavors, mgo_exempt, certainty, refs, note]；disposable 行
     [辖区, 成法年, dates, logic, mgo_exempt, certainty, refs]；origin 行 [辖区, 成法年, from, certainty, refs]。
     成法年统一写四位年份字符串（如 "2016"，不写数字 2016）。
   - population：{辖区码: 官方人口数}（在 sources 给出来源）；names：{辖区码: 中文名}；
   - central：{market_access 取值: [状态, 标签]}，该国无中央准入层则 {}。
3. "archetypes"：{scope:{country}, checkpoints[](递增 ISO 日期，含 as_of 与全部约束生效日), archetypes[]}；
   每项 id/label/structure/refill/battery_rechargeable/flavor/market_access/presentation/access_control/note，
   属性取值只许用共享本体 references/shared/product-ontology.yaml 的值（已附），market_access 必填；
   archetypes 至少 1 项（按 A1 原型与该国在售结构归纳，是引擎可售矩阵的行，空数组即步 8 无米下锅）。
4. "forecasts"：{as_of, format:"outlook-v3", themes[]}；themes 每项 id/title/direction/
   basis[]（只引用 snapshot 的 policy_id 或 constraints 的约束 id，不许自造编号，引擎逐条核对）/
   business/windows[短期,中长期]；每窗口 judgment/likelihood{事项:档位，禁数字概率}/earliest/conditions/
   reverse/falsifier/check_by(YYYY-MM-DD)；两窗口 judgment/conditions/reverse/falsifier 不得逐字相同。
5. "law_families"：{stages:{"1":"准入",…,"8":"执法、税与废弃"}, families[]}（引擎按 yaml 读，JSON 即合法 yaml）；
   families 每项 id/name/summary/constraint_families[]/members[]，members 每项 id(政策ID)/stages[1-8]/phase。
   覆盖自查（交付前必做）：从输入版图 policies 逐行抄出全部 policy_id，与 snapshot.policies 的全部
   policy_id 合成清单 N；members 的 id 集合必须覆盖 N 的每一个（逐字相等，不得以自造 ID 替代——
   两套编号可能不同，需保留映射）；漏一个即步 8 Q-STAGE 硬停。
6. "law_dossiers"：逐法档案数组（成稿『重点法规独立档案』数据源），每项
   policy_id/title/authority/jurisdiction/instrument_type/hard_conditions[]/key_dates[]/penalties/citations[]。
规模下限（2026-12-16，与步8 引擎厚度门配套——格式对但薄即判采集失败）：
- snapshot.policies：版图 priority=P1 的每部法规 clauses ≥3（覆盖该法核心义务/禁令/日期条款；
  证据确实不足时在 law_dossiers 对应条目写明缺口与检索口径，不得静默减产）；其余政策每部 ≥2。
- constraints：按「工具家族 × 有该家族立法的辖区」逐格扫描产出，kind≠note 的约束总数
  ≥ snapshot.policies 数的一半（步8 Q-CONS 门）；只交个位数约束清单视为采集失败。
- law_dossiers：版图与 snapshot 内每部政策一条不缺；hard_conditions/key_dates/penalties
  三段齐全（确实没有则写「未见＋检索口径」），单部正文不少于 2,000 字节——一句话骨架档案视为未完成。""",
    },
    "product-implications": {
        "expert": "MI08",
        "skill": "02_mi08-policy/product-implications",
        "dir": "07_implications",
        "refs": ["references/product-needs-contract.md", "references/needs-discovery.md",
                 "references/need-specificity.md", "references/policy-attribution.md",
                 "references/design-space.md", "references/market-structure.md"],
        "inputs": ["01_k0/core_brief.json", "06_policy-world/constraints.json",
                   "06_policy-world/archetypes.json", "06_policy-world/snapshot.json",
                   "02_a1/a1_bundle.json"],
        "outputs": {"b3_run": "b3_run.json", "implications": "implications.json",
                    "research": "research.json"},
        "validators": [("02_mi08-policy/product-implications", "scripts/product_needs.py",
                        ["validate", "{file}"]),
                       ("02_mi08-policy/product-implications", "scripts/needs_v3.py",
                        ["{file}", "{ws}/06_policy-world/constraints.json"]),
                       ("02_mi08-policy/product-implications", "scripts/validate_implications.py",
                        ["{implications}", "{file}", "{ws}/06_policy-world/constraints.json",
                         "{ws}/06_policy-world/archetypes.json"])],
        "state": "b3_run.json",
        "brief": "从本轮约束记录出发做政策驱动的产品含义：触发扫描覆盖全部约束家族，产 B-I 设计空间、"
                 "B-II 市场结构、B-III 需求（2.2 合同）与本轮新增检索项；核心需求允许为零，但每部政策必须有去向。",
        "contract": """输出一个 JSON 对象，顶层三键：
1. "b3_run"：B-III+B-I+B-II 需求包（product_needs.py validate 与 needs_v3.py 双校验）：
   - schema_version="policy-product-needs/2.2"、run_id、as_of(=本阶段输入的截止日期参数，逐字照抄)、
     scope{coverage_boundary,stop_at,future_horizon}、executed_nodes[]、policy_snapshot、plan_ref、
     public_goals[]、coverage{}、model_uses[]、validation{policy_attribution_review[],specificity_review[],completed[],gaps[]}。
   - input_policy_ids[]（=constraints refs 涉及的全部政策 ID）；policy_coverage[] 与其一一对应，
     每项 policy_id/title/status/change/disposition(mapped|conditional|baseline_only|no_product_need|
     evidence_gap)/reason/source_ids[]/held_signal_ids[]（有暂存主题回指时必填；disposition=conditional
     时 need_ids 与 held_signal_ids 至少居一）；baseline_only 须有 baseline_ids 指向 baseline_requirements。
   - needs[]（核心需求允许为零；有则每项满足 2.2 全字段：policy_ids/time_basis/product_relevance{object,
     outcome,path,gate:"pass"}/stakeholders[]/priority(优先验证|条件储备|基本要求|暂存关闭)/value_reason/
     evidence_boundary/policy_contribution(creates|amplifies|removes_solution|transfers_cost|changes_access)/
     policy_delta{trigger,before,after,affected_task,incremental_effect,counterfactual,route(rule_direct|
     response_mediated|prospective),source_ids[],conditions[]}/product_mismatch{current_product,
     feature_or_constraint,task,barrier,consequence,basis(observed|conditional),source_ids[],conditions[]}/
     facts[](每项 text,locator,source_ids[])/trace{mode(forward|retrospective_reconstruction),initial_question,
     initial_explanation,rivals[](≥2),evidence_updates[](每项 source_ids[] 含 MI08-CONS 或本轮来源),final_explanation}/
     methods[]/existing_solutions/remaining_gap/need_status/gap_status/policy_attribution_basis/next_validation/
     stop_condition/source_ids[]/solution:null，且两条 review 均须 verdict=pass；每条 need 的
     trace.evidence_updates 最后一条必须是本轮复核记录（source_ids 含 MI08-CONS 或 VOC-ECIG，
     或 trace 文本出现本轮 as_of，否则 needs_v3 判「not re-checked」）。
   - held_signals[]（暂存主题；每项 id/title/policy_ids[]/reason/missing_evidence/next_validation/
     source_ids[]；双向映射：被引用的每个政策必须在 policy_coverage 对应行的 held_signal_ids 里
     回指该暂存 id，缺一个回指即校验失败）/baseline_requirements[]/exclusions[]/future_scenarios[]
     （可空，字段见合同）。
   - sources[] 每项 id/title/type/url_or_locator/read_scope/as_of/limits。
   - design_space[]（B-I：每项 id/title/jurisdictions[]/constraints[](约束ID)/allowed/excluded/open/design_moves[]）、
     market_structure[]（B-II：每项 id/title/archetypes[](原型ID)/structure/read）、ranking[]。
   - v3：{trigger_sweep[](每个 kind≠note 的约束家族至少一条，每项 family/constraints[]/result；
     constraints[] 只引用 constraints.json 里 kind≠note 的约束 ID，kind=note 的候选约束不进数组、
     判断写进 result 文字), contradictions[]（每项 id/title/type(技术矛盾|物理矛盾|经营矛盾|法律边界)/
     constraints[](同上只引非 note)/needs[](至少一条，引用 needs 或 held_signals 的 id)/evidence；
     法律边界不写 separation，其余必写）, n1_scan{n_total(>0),说明}}。
2. "implications"：{as_of, design_space[], market_structure[], b3_carried{from,note}}（引擎读这份；
   design_space/market_structure 与 b3_run 内同口径）。
3. "research"：{as_of, sources{Rxx:{title,url,level,accessed}}, new_items[]}；new_items 每项
   id/jurisdiction/family/name/enacted/effective/what/sources[]/certainty；A、B 两轮新发现统一记这里，
   无则空数组。   版图覆盖格若有 关税/HTS 类 not_searched 行，new_items 必须有一条 family="tariff"
   的处理记录（检索结论或待查安排），否则引擎 C-ESC 门（R04）判失败。
规模下限（2026-12-16，与 policy-world 同口径——格式对但薄即判分析失败）：
- design_space：constraints.json 里每个 kind≠note 的约束家族至少一条（与 trigger_sweep 对齐），
  allowed/excluded/design_moves 写具体形态边界（电池/ refill/口味/呈现），禁一句话概括。
- market_structure：≥2 条（被清退形态与受益形态至少各一），archetypes 引用必须存在。
- implications 的 design_space/market_structure 与 b3_run 内同口径全量，不得缩写占位。""",
    },
}

# 引擎五份输入 + b3（method.md 1.3 入口契约；阶段目录限定路径，见 3.1）
_ENGINE_INPUTS = ("06_policy-world/constraints.json", "06_policy-world/archetypes.json",
                  "06_policy-world/forecasts.json", "07_implications/implications.json",
                  "07_implications/research.json", "07_implications/b3_run.json")


# ---------------------------------------------------------------------------
# 模型阶段
# ---------------------------------------------------------------------------

_HASH_PREFIX_RE = re.compile(r"^[0-9a-f]{32}-(.+)$")


def _read_inputs(ws: Path, names: list[str]) -> str:
    """保留完整文件。大批事实在 run_stage 按记录分组。"""
    parts = []
    for name in names:
        folder = ws / name
        if name == "05_facts":
            from .evidence import fact_paths
            files = fact_paths(folder)
        elif folder.is_dir():
            files = sorted(folder.glob("*.json"))
            clean = {f.name for f in files if not _HASH_PREFIX_RE.match(f.name)}
            files = [f for f in files
                     if not (m := _HASH_PREFIX_RE.match(f.name)) or m.group(1) not in clean]
        else:
            files = [folder] if folder.is_file() else []
        if not files:
            parts.append(f"# 输入 {name}\n（缺位：按缺口处理，不编造）")
        for path in files:
            parts.append(f"# 输入 {path.relative_to(ws)}\n{path.read_text(encoding='utf-8-sig')}")
    return "\n\n".join(parts)


def _prompt(country: str, stage: str, spec: dict, ws: Path, as_of: str,
            repair: str | None = None) -> str:
    skill_dir = _EXPERT_GROUP / spec["skill"]
    parts = [
        f"你是专家群主持 AI，执行 {spec['expert']} 的「{stage}」阶段。",
        f"国家：{country} ｜ 行业：{_INDUSTRY}（电子烟）｜ 截止日期：{as_of}",
        f"任务：{spec['brief']}",
        "规则：联网核官方原文，不得只用记忆写法规状态、市场数字或产品事实；证据不足写"
        "「无法判断＋缺什么＋下一步」，不编造；候选与已核分开。先读技能规则与协议，再读输入，"
        "最后只输出一个 JSON 对象（不要 markdown 围栏、不要任何额外文字）。",
        "\n# 技能 SKILL.md\n" + (skill_dir / "SKILL.md").read_text(encoding="utf-8"),
    ]
    for ref in spec.get("refs", []):
        parts.append(f"\n# 协议 {ref}\n" + (skill_dir / ref).read_text(encoding="utf-8"))
    for pkg, ref in spec.get("extra_refs", []):
        parts.append(f"\n# 协议 {ref}\n" + (_EXPERT_GROUP / pkg / ref).read_text(encoding="utf-8"))
    parts.append("\n" + _read_inputs(ws, spec["inputs"]))
    parts.append(f"\n# 输出契约（严格遵守，产物将过包校验脚本）\n{spec['contract']}")
    if repair:
        parts.append(f"\n# 修复指令（上一轮产物被校验判出缺陷；只修缺陷处内容、其余内容与 ID 保持稳定，"
                     f"不得借机改写无关部分。**输出仍必须是完整信封：所有顶层键齐全**，"
                     f"不得只输出被修的键）\n{repair}")
    return "\n".join(parts)


def _write_outputs(ws: Path, spec: dict, envelope: dict, as_of: str) -> dict[str, Path]:
    missing = [key for key in spec["outputs"] if key not in envelope]
    if missing:
        raise SystemExit(f"产物信封缺键 {missing}；实际键：{sorted(envelope)}")
    out_dir = ws / spec["dir"]
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    for key, filename in spec["outputs"].items():
        payload = envelope[key]
        path = out_dir / filename
        if filename.endswith(".yaml"):
            # 引擎用 yaml.safe_load 读；JSON 是合法 YAML，统一 dump 不引依赖
            path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        else:
            if not isinstance(payload, (dict, list)):
                raise SystemExit(f"产物 {filename} 不是 JSON 对象/数组")
            path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        paths[key] = path
    return paths


def _run_scripts(spec: dict, ws: Path, paths: dict[str, Path], key: str) -> None:
    """按注册表跑包内脚本：post=信封落盘后回填，validators=校验门禁；失败硬停。"""
    label = {"post": "后处理", "validators": "校验"}[key]
    state_key = next((k for k, name in spec["outputs"].items() if name == spec["state"]), None)
    for pkg, script, argv in spec.get(key, []):
        target = paths.get(state_key) if state_key else None
        repl = {"{file}": str(target) if target else "", "{ws}": str(ws)}
        repl.update({"{%s}" % name: str(path) for name, path in paths.items()})
        args = []
        for item in argv:
            for token, value in repl.items():
                item = item.replace(token, value)
            args.append(item)
        result = subprocess.run(
            [sys.executable, str(_EXPERT_GROUP / pkg / script), *args],
            capture_output=True, text=True, encoding="utf-8", errors="replace")
        for line in (result.stdout or "").strip().splitlines():
            logger.info("%s %s：%s", label, script, line[:300])
        if result.returncode != 0:
            detail = ((result.stdout or "") + (result.stderr or "")).strip()[:800]
            raise SystemExit(f"{spec['state']} {label}未通过 {script}：{detail}")


def _register(ge, ws: Path, country: str, stage: str, spec: dict,
              paths: dict[str, Path], as_of: str, core_sha256: str, signature=None) -> None:
    ge.receipt(ws, spec["expert"], {
        "expert": spec["expert"], "core_sha256": core_sha256, "uses": []})
    manifest = {
        "schema": "host-stage-state/1.0", "stage": stage, "expert": spec["expert"],
        "scope": {"industry_id": _INDUSTRY, "region": country}, "as_of": as_of,
        "outputs": {key: {"path": path.name,
                          "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                    for key, path in paths.items()},
        "status": "candidate_unapproved"}
    if signature:
        manifest["input_hash"] = signature
    state_path = ws / spec["dir"] / f"{stage}_state.json"
    from .runtime import save
    save(state_path, manifest)
    ge.register_state(ws, spec["expert"], state_path, as_of, round_id=f"{stage}-{as_of}")


def run_stage(country: str, stage: str, as_of: str, api, repair: str | None = None,
              *, resume_policy: bool = False) -> dict[str, Path]:
    """跑一个模型阶段（method.md 1.1 ``host.run_stage``），返回 {信封键: 产物路径}。

    ``repair`` 非空时在提示尾部追加修复指令：校验判出缺陷后的定向重跑，
    只修缺陷、保持其余 ID 稳定，避免全量重跑时无关内容漂移。
    """
    if stage not in STAGES:
        raise SystemExit(f"未知阶段：{stage}（已注册：{sorted(STAGES)}）")
    spec = STAGES[stage]
    ws = workspace_for(country)
    ge = _load_group_entry()
    ctx = ge.context(ws, spec["expert"])  # K0 门禁；写 {expert}_context.json
    if "05_facts" in spec["inputs"]:
        from .pipeline import policy_input
        name = policy_input(api, ws, country, as_of, resume=resume_policy)
        spec = dict(spec, inputs=[name if k == "05_facts" else k for k in spec["inputs"]])
    prompt = _prompt(country, stage, spec, ws, as_of, repair=repair)
    signature = None
    reuse = False
    if stage in ("policy-world", "product-implications"):
        from .report_model import cache_model
        from .runtime import digest, read
        signature = digest([prompt, cache_model(api), getattr(api, "base", None), ctx["core_sha256"]])
        state = ws / spec["dir"] / f"{stage}_state.json"
        if resume_policy and not repair and state.is_file():
            paths = {key: state.parent / name for key, name in spec["outputs"].items()}
            try:
                old = read(state)
                reuse = old.get("input_hash") == signature and all(
                    path.is_file() and old["outputs"][key]["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
                    for key, path in paths.items())
            except (ValueError, KeyError, TypeError, AttributeError):
                logger.warning("%s 旧状态无效，重新生成", stage)
    if reuse:
        logger.info("续跑复用 %s，重新执行校验", stage)
    else:
        envelope = host_research_json(api, stage, prompt, f"{stage} 产物")
        paths = _write_outputs(ws, spec, envelope, as_of)
        _run_scripts(spec, ws, paths, "post")
    _run_scripts(spec, ws, paths, "validators")
    _register(ge, ws, country, stage, spec, paths, as_of, ctx["core_sha256"], signature)
    logger.info("主持阶段 %s 完成：%s", stage, "、".join(p.name for p in paths.values()))
    return paths


# ---------------------------------------------------------------------------
# 脚本阶段：第 8 步引擎 + 渲染
# ---------------------------------------------------------------------------

def _key_dates_text(value) -> str:
    """版图 key_dates 可能是结构化 [{date,type},…]：压成引擎日历可提的
    ``date：(ISO) event：…`` 片段；已是字符串则原样透传（自由文本不强行改写）。"""
    if isinstance(value, list):
        parts = []
        for item in value:
            if isinstance(item, dict) and item.get("date"):
                parts.append(f"date：{item['date']} event：{item.get('type') or item.get('nature') or ''}")
            elif isinstance(item, str):
                parts.append(item)
        return "；".join(parts)
    return value or ""


def inventory_zh(inventory: dict) -> dict:
    """版图英键 → 引擎中键的单向投影（见 method-dev.md 主持阶段与引擎）。

    引擎读取面：``政策目录[].政策ID/名称/类型/辖区/当前状态/关键日期``、
    ``覆盖与缺口[].状态/业务环节/主题``。``关键日期`` 保持 ``date：(ISO) event：…``
    片段才会进 T2 日历（列表形由 :func:`_key_dates_text` 压制）。
    """
    policies = [{
        "政策ID": p.get("policy_id", ""),
        "名称": p.get("name") or p.get("official_title") or p.get("policy_id", ""),
        "类型": p.get("instrument_type", ""),
        "辖区": p.get("jurisdiction", ""),
        "当前状态": p.get("status", ""),
        "主题": p.get("policy_family_id") or "",
        "业务环节": p.get("business_stages", ""),
        "关键日期": _key_dates_text(p.get("key_dates")),
    } for p in inventory.get("policies", [])]
    coverage = [{
        "状态": c.get("status", ""),
        "业务环节": c.get("business_stage", ""),
        "主题": c.get("topic", ""),
    } for c in inventory.get("coverage", [])]
    return {"政策目录": policies, "覆盖与缺口": coverage}


class EngineQaFailed(Exception):
    """步8 引擎 QA 未通过（method.md 1.3 ①：拦截自动回送 repair 一次）。

    ``detail`` 是校验器失败明细（含 FAIL 项），全链入口捕获后作为 repair 指令
    回送 policy-world 定向重跑；与缺输入硬停的 SystemExit 区分——后者无物可修。
    """


def _run_script(argv: list[str], label: str) -> None:
    result = subprocess.run(argv, capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    for line in (result.stdout or "").strip().splitlines():
        logger.info("%s：%s", label, line[:300])
    if result.returncode != 0:
        detail = (result.stdout or "") + (result.stderr or "")
        raise SystemExit(f"{label} 失败（退出码 {result.returncode}）：\n{detail.strip()[:1200]}")


def run_engine(country: str, as_of: str) -> Path:
    """第 8 步入口合成（method.md 1.1 ``host.run_engine``）。返回 ``run.json`` 路径。

    snapshot、inventory 或六份输入（含 b3_run）缺位硬停；``law_families.yaml`` 工作区有则
    进运行目录（引擎优先于包内美国族）；版图英键经 :func:`inventory_zh` 投影。
    """
    ws = workspace_for(country)
    snapshot = ws / "06_policy-world" / "snapshot.json"
    if not snapshot.is_file():
        raise SystemExit(f"第 8 步缺 A 阶段快照 {snapshot}（method.md 1.3：snapshot 缺位硬停，先跑第 6 步）")
    missing = [name for name in _ENGINE_INPUTS if not (ws / name).is_file()]
    if missing:
        raise SystemExit(f"第 8 步输入未备，缺：{'、'.join(missing)}（先跑第 6、7 步）")
    run_dir = ws / "08_engine" / "mi08_run"
    run_dir.mkdir(parents=True, exist_ok=True)
    for name in _ENGINE_INPUTS:
        shutil.copy2(ws / name, run_dir / Path(name).name)
    families = ws / "06_policy-world" / "law_families.yaml"
    if families.is_file():
        shutil.copy2(families, run_dir / "law_families.yaml")
    inventory_path = ws / "03_landscape" / "inventory.json"
    if not inventory_path.is_file():
        raise SystemExit(f"第 8 步缺版图 {inventory_path}（先跑第 3 步）")
    inv_zh = inventory_zh(json.loads(inventory_path.read_text(encoding="utf-8")))
    (run_dir / "inventory_zh.json").write_text(
        json.dumps(inv_zh, ensure_ascii=False, indent=2), encoding="utf-8")
    scripts = _MI08_POLICY / "scripts"
    result = run_dir / "run.json"
    previous = result.stat().st_mtime_ns if result.exists() else None
    try:
        _run_script([sys.executable, str(scripts / "engine.py"),
                     "--run", str(run_dir), "--snapshot", str(snapshot),
                     "--inventory", str(run_dir / "inventory_zh.json"),
                     "--needs", str(run_dir / "b3_run.json"), "--today", as_of],
                    "engine.py")
    except SystemExit as exc:
        raise EngineQaFailed(str(exc)) from exc
    if not result.is_file() or result.stat().st_mtime_ns == previous:
        raise EngineQaFailed("引擎未生成 run.json")
    # 所有国家均由第九步的统一渲染器发布 HTML。
    logger.info("第 8 步完成：%s", run_dir / "run.json")
    return run_dir / "run.json"
