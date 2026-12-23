#!/usr/bin/env python3
"""law_families 归族覆盖补全（policy-world 阶段的 post 钩子，method.md 第 6 步）。

主持阶段读取完整版图；政策输入只在事实打包超过 100000 字符时才筛选。归族覆盖是机械可算量——
版图 inventory.json 每条政策本有 policy_family_id 与 business_stages（第 3 步模型判断）。
本脚本把「版图 ∪ 快照」中漏归族的 ID 按版图既有判断补进对应族，不引入新判断。
只增不改：已在族内的成员保持原样；无法复用版图判断的 ID 留待 QA 门禁报出。
"""
import json
import sys
from pathlib import Path

import yaml

# inventory business_stages 自由文本 → law_families.yaml 环节编号（子串命中即收录）
# 1 准入；2 制造与灌装；3 进口；4 批发与分销；5 零售、线上与邮寄；
# 6 产品设计与营销；7 消费者与年龄；8 执法、税与废弃
STAGE_KEYWORDS = {
    1: ("准入", "通知", "注册", "上市", "admission", "authori", "registration"),
    2: ("制造", "灌装", "生产", "成分", "manufactur", "filling"),
    3: ("进口", "跨境", "关税", "import", "tariff"),
    4: ("批发", "库存", "分销", "wholesale", "distribut"),
    5: ("零售", "线上", "邮寄", "供应", "销售", "售卖", "retail", "online", "mail"),
    6: ("设计", "营销", "广告", "陈列", "促销", "展示", "包装", "标识", "标签", "说明书", "结构",
        "design", "marketing", "advertis", "packag", "label"),
    7: ("消费者", "年龄", "未成年", "使用", "consumer", "age", "youth"),
    8: ("执法", "税", "废弃", "处置", "回收", "扣留", "处罚", "enforce", "tax", "waste"),
}


def stages_of(labels, policy_id: str) -> list[int]:
    if isinstance(labels, str):
        labels = [labels]
    out = set()
    for text in labels or []:
        for n, words in STAGE_KEYWORDS.items():
            if any(w in str(text) for w in words):
                out.add(n)
    if not out:
        raise SystemExit(f"{policy_id} 的 business_stages={labels} 无法映射到环节 1—8，"
                         "请扩充 STAGE_KEYWORDS 或修正版图文本")
    return sorted(out)


def main(ws: Path) -> int:
    inv_path = ws / "03_landscape" / "inventory.json"
    snap_path = ws / "06_policy-world" / "snapshot.json"
    fam_path = ws / "06_policy-world" / "law_families.yaml"
    for p in (inv_path, snap_path, fam_path):
        if not p.exists():
            raise SystemExit(f"缺输入：{p}")
    inv = json.loads(inv_path.read_text(encoding="utf-8"))
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    fams = yaml.safe_load(fam_path.read_text(encoding="utf-8"))

    inv_by_id = {p["policy_id"]: p for p in inv.get("policies", [])}
    need = set(inv_by_id) | {p["policy_id"] for p in snap.get("policies", [])}
    fam_list = fams["families"] if isinstance(fams, dict) and "families" in fams else fams
    fam_index = {f["id"]: f for f in fam_list}
    have = {m["id"] for f in fam_list for m in f.get("members", [])}

    added, skipped = [], []
    for pid in sorted(need - have):
        src = inv_by_id.get(pid)
        fid = (src or {}).get("policy_family_id")
        if src is None or fid not in fam_index:
            skipped.append(pid)  # 版图未分类（或族 id 未知）：不猜，留给 Q-STAGE 报出
            continue
        fam_index[fid].setdefault("members", []).append({
            "id": pid,
            "stages": stages_of(src.get("business_stages"), pid),
            "phase": src.get("status") or "未标",
        })
        added.append(f"{pid}→{fid}")

    if added:
        if isinstance(fams, dict):
            fams["coverage_check"] = {
                "completed_by": "cover_law_families.py",
                "note": "版图∪快照漏归族 ID 已按版图 policy_family_id 机械补入；"
                        "skipped 项版图未分类，见日志",
                "added": added, "skipped": skipped,
            }
        fam_path.write_text(
            yaml.safe_dump(fams, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"cover_law_families: 需覆盖 {len(need)}，补 {len(added)} 条"
          f"（{'、'.join(added) or '无'}），跳过 {len(skipped)} 条（{'、'.join(skipped) or '无'}）")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("用法：python cover_law_families.py <工作区目录>")
    sys.exit(main(Path(sys.argv[1])))
