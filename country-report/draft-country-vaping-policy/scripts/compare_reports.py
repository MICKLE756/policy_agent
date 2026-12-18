"""Compare local HTML reports by section and prepare anonymized review sheets."""
import argparse
import json
import secrets
from pathlib import Path

from bs4 import BeautifulSoup

from check_report import require
from research import save


def inspect(path):
    doc = BeautifulSoup(path.read_text(encoding="utf-8-sig"), "html.parser")
    sections = {}
    total = set()
    count = 0
    for section in doc.select("section.report-section"):
        sid = section["id"]
        require(sid not in sections, f"章节重复 {sid}")
        refs = section.select(".sref, .local-ref")
        ids = {a.get_text(strip=True) for a in refs}
        if sid != "sources":
            count += len(refs)
            total.update(ids)
        sections[sid] = {
            "citations": len(refs), "source_ids": len(ids),
            "figures": len(section.select(".chart-box")),
            "svg": len(section.select("svg")), "tables": len(section.select("table")),
            "drawers": len(section.select("details.drawer")),
            "linked_facts": len({fid for ref in refs for fid in ref.get("data-facts", "").split()}),
        }
    require(sections, f"{path.name} 未找到报告章节")
    return {"body_citations": count, "body_source_ids": len(total), "sections": sections}


def blind_text(path):
    doc = BeautifulSoup(path.read_text(encoding="utf-8-sig"), "html.parser")
    for tag in doc.select("script, style, .sref, .local-ref, .filter-bar, .sec-pager, svg"):
        tag.decompose()
    return {section["id"]: section.get_text(" ", strip=True)
            for section in doc.select("section.report-section") if section["id"] != "sources"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidate", nargs="?", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = {"reference": inspect(args.reference)}
    if args.candidate:
        result["candidate"] = inspect(args.candidate)
        a, b = (report["sections"] for report in result.values())
        result["missing"] = sorted(a.keys() - b.keys())
        result["extra"] = sorted(b.keys() - a.keys())
        result["delta"] = {sid: {key: b[sid][key] - a[sid][key] for key in a[sid]}
                           for sid in a if sid in b}
    if not args.out:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    args.out.mkdir(parents=True, exist_ok=True)
    if args.candidate:
        texts = [blind_text(file) for file in (args.reference, args.candidate)]
        key = {}
        sheets = {}
        for sid in sorted(texts[0].keys() & texts[1].keys()):
            first = secrets.randbelow(2)
            key[sid] = "B" if first else "A"
            sheets[sid] = {"A": texts[first][sid], "B": texts[1-first][sid]}
        save(args.out / "blind.json", sheets)
        save(args.out / "reference_key.json", key)
    save(args.out / "comparison.json", result)


if __name__ == "__main__":
    main()
