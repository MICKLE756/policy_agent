#!/usr/bin/env python3
"""Validate country-report engine-format policy-world outputs. Not the v1.0 world model."""
import json
import sys
from pathlib import Path

import yaml

FAMILIES = ("directory", "flavor", "disposable", "origin")
ONTOLOGY = Path(__file__).resolve().parents[2] / "policy" / "references" / "shared" / "product-ontology.yaml"


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def dossier_text(row):
    return json.dumps(row, ensure_ascii=False)


def validate(ws: Path):
    errors = []
    folder = ws / "06_policy-world"
    needed = ("snapshot.json", "constraints.json", "archetypes.json", "forecasts.json",
              "law_families.yaml", "law_dossiers.json")
    missing = [name for name in needed if not (folder / name).is_file()]
    if missing:
        return ["missing " + ", ".join(missing)]
    inv_path = ws / "03_landscape" / "inventory.json"
    if not inv_path.is_file():
        return ["missing inventory"]
    inv = load(inv_path)
    snap = load(folder / "snapshot.json")
    cons = load(folder / "constraints.json")
    arcs = load(folder / "archetypes.json")
    forecasts = load(folder / "forecasts.json")
    families = yaml.safe_load((folder / "law_families.yaml").read_text(encoding="utf-8"))
    dossiers = load(folder / "law_dossiers.json")
    onto = yaml.safe_load(ONTOLOGY.read_text(encoding="utf-8"))["attributes"]

    policies = snap.get("policies") or []
    if not policies:
        errors.append("snapshot policies empty")
    snap_ids = {p.get("policy_id") for p in policies}
    inv_ids = {p.get("policy_id") for p in inv.get("policies") or []}
    p1 = {p.get("policy_id") for p in inv.get("policies") or [] if p.get("priority") == "P1"}
    for pid in sorted(p1 - snap_ids):
        errors.append("P1 missing from snapshot " + str(pid))
    for policy in policies:
        pid = policy.get("policy_id")
        n = len(policy.get("clauses") or [])
        need = 3 if pid in p1 else 2
        if n < need:
            errors.append(f"{pid} clauses {n} < {need}")
        for key in ("name", "lead", "states", "events", "forecasts"):
            if not policy.get(key) and policy.get(key) != []:
                errors.append(f"{pid} missing {key}")

    constraints = cons.get("constraints") or []
    active = [c for c in constraints if c.get("kind") != "note"]
    if policies and len(active) < max(1, len(policies) // 2):
        errors.append(f"active constraints {len(active)} < half of {len(policies)} policies")
    for family in FAMILIES:
        if family not in (cons.get("families") or {}):
            errors.append("families missing " + family)
    if not isinstance(cons.get("population"), dict) or not cons.get("population"):
        errors.append("population")
    for row in constraints:
        for cond in ("when", "unless", "ambiguous_if"):
            block = row.get(cond) or {}
            if not isinstance(block, dict):
                errors.append(f"{row.get('id')} {cond} not object")
                continue
            for key, values in block.items():
                allowed = (onto.get(key) or {}).get("values") or {}
                seq = values if isinstance(values, list) else [values]
                if key not in onto or any(v not in allowed for v in seq):
                    errors.append(f"{row.get('id')} illegal {cond}.{key}")

    archetypes = arcs.get("archetypes") or []
    if not archetypes:
        errors.append("archetypes empty")
    for arch in archetypes:
        if not arch.get("market_access") and not arch.get("fda_status"):
            errors.append(f"{arch.get('id')} missing market_access")
        for key, spec in onto.items():
            if key in ("market_access", "fda_status"):
                continue
            value = arch.get(key)
            if value is not None and value not in spec["values"]:
                errors.append(f"{arch.get('id')} illegal {key}")

    if forecasts.get("format") != "outlook-v3" or not forecasts.get("themes"):
        errors.append("forecasts outlook-v3")

    fam_list = families["families"] if isinstance(families, dict) and "families" in families else families
    members = {m.get("id") for f in fam_list or [] for m in f.get("members") or []}
    for pid in sorted((inv_ids | snap_ids) - members):
        errors.append("uncovered family member " + str(pid))

    if not isinstance(dossiers, list) or not dossiers:
        errors.append("law_dossiers empty")
        return errors
    by_id = {row.get("policy_id"): row for row in dossiers if isinstance(row, dict)}
    for pid in sorted(inv_ids | snap_ids):
        row = by_id.get(pid)
        if not row:
            errors.append("dossier missing " + str(pid))
            continue
        for key in ("hard_conditions", "key_dates", "penalties"):
            if key not in row or row[key] in (None, "", []):
                errors.append(f"{pid} dossier missing {key}")
        if len(dossier_text(row).encode("utf-8")) < 2000:
            errors.append(f"{pid} dossier under 2000 bytes")
    return errors


def main():
    if len(sys.argv) != 2:
        raise SystemExit("用法：python validate_engine_stage.py <工作区目录>")
    errors = validate(Path(sys.argv[1]))
    print(json.dumps({"ok": not errors, "errors": errors}, ensure_ascii=False))
    raise SystemExit(bool(errors))


if __name__ == "__main__":
    main()
