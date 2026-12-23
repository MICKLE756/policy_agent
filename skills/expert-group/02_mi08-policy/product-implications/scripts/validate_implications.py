#!/usr/bin/env python3
"""Validate engine-facing implications against the same-round B-III package."""
import json
import sys
from pathlib import Path


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def validate(implications, b3, constraints, archetypes):
    errors = []
    if not implications.get("as_of"):
        errors.append("implications missing as_of")
    if implications.get("as_of") != b3.get("as_of"):
        errors.append("implications as_of mismatch")
    design = implications.get("design_space")
    market = implications.get("market_structure")
    if not isinstance(design, list) or not design:
        errors.append("design_space empty")
        design = []
    if not isinstance(market, list) or len(market) < 2:
        errors.append("market_structure needs at least 2 rows")
        market = market if isinstance(market, list) else []
    if design != (b3.get("design_space") or []):
        errors.append("design_space differs from b3_run")
    if market != (b3.get("market_structure") or []):
        errors.append("market_structure differs from b3_run")
    families = {c.get("family") for c in constraints.get("constraints") or [] if c.get("kind") != "note"}
    covered = set()
    constraint_ids = {c.get("id") for c in constraints.get("constraints") or []}
    for row in design:
        ids = row.get("constraints") or []
        covered.update(c.get("family") for c in constraints.get("constraints") or [] if c.get("id") in ids)
        for cid in ids:
            if cid not in constraint_ids:
                errors.append("design_space unknown constraint " + str(cid))
        for key in ("allowed", "excluded", "design_moves"):
            if not row.get(key):
                errors.append(f"{row.get('id')} missing {key}")
    for family in sorted(families - covered):
        errors.append("design_space missing family " + str(family))
    arch_ids = {a.get("id") for a in archetypes.get("archetypes") or []}
    for row in market:
        for aid in row.get("archetypes") or []:
            if aid not in arch_ids:
                errors.append("market_structure unknown archetype " + str(aid))
    if not implications.get("b3_carried"):
        errors.append("missing b3_carried")
    return errors


def main():
    if len(sys.argv) != 5:
        raise SystemExit("用法：python validate_implications.py implications.json b3_run.json constraints.json archetypes.json")
    errors = validate(load(sys.argv[1]), load(sys.argv[2]), load(sys.argv[3]), load(sys.argv[4]))
    print("\n".join(errors) or "ok")
    raise SystemExit(bool(errors))


if __name__ == "__main__":
    main()
