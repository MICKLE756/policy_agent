"""One local orchestrator for full and selected-chapter reports."""
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

from bs4 import BeautifulSoup

from ..config import report_dir, workspace_for
from . import prompts
from .editorial import assess, draft_entries, plan_figures
from .evidence import prepare_evidence
from .policy import policy_input
from .report_model import ask, cache_model, packed
from .runtime import (CHAPTERS, chapter_id, check_report, digest, read, refs,
                      render_report, require, save)
from .studies import challenge, compact_context, compact_sources, plan_research, report_runner, research_all


def load_chapter_brief(name):
    sid = chapter_id(name)
    file = "baseline" if sid == "industry-baseline" else sid
    return refs("chapter-briefs/" + file)


def validate_chapter(chapter, packet):
    for field in ("title", "finding", "action"):
        require(isinstance(chapter[field], str) and chapter[field].strip(), f"{field} 为空")
    require(isinstance(chapter["figures"], list) and all(isinstance(f, dict) for f in chapter["figures"]),
            "只接受结构化图表")
    allowed = {"p", "div", "span", "b", "strong", "em", "small", "br", "ul", "ol", "li",
               "table", "thead", "tbody", "th", "tr", "td", "h3", "h4", "caption", "sup", "sub"}
    snippets = [chapter["finding"], chapter["action"], chapter.get("body", "")]
    groups = [chapter.get("blocks", [])] + [p["blocks"] for p in chapter.get("pages", [])]
    snippets.extend(b["html"] for blocks in groups for b in blocks if b["type"] == "html")
    for snippet in snippets:
        for tag in BeautifulSoup(snippet, "html.parser").find_all(True):
            require(tag.name in allowed and set(tag.attrs) <= {"class", "colspan", "rowspan", "data-cat"},
                    f"正文含不允许的标签或属性 {tag.name}")
    body = render_report.chapter_body(chapter, packet["chapter"])
    require(BeautifulSoup(body, "html.parser").get_text(strip=True), "章节正文为空")
    if packet["claims"]:
        require("[[claim:" in chapter["finding"], "章首判断未引用结论")
    elif packet["chapter"] != "sources":
        require(chapter.get("gap") and chapter["gap"] in chapter["finding"], "未说明具体缺口")
    for kind, key in re.findall(r"\[\[(claim|fact|metric):([\w.-]+)\]\]", packed(chapter)):
        require(key in packet[kind + "s"], f"章外引用 {key}")


def write_chapter(api, folder, prepared, sid, feedback="", *, resume=False):
    packet = read(folder / "chapter_inputs" / f"{sid}.json")
    rules = (load_chapter_brief(sid) + refs("writing-style", "components", "chart-types", "charts")
             + prompts.CHAPTER)
    path = folder / "chapters" / f"{sid}.json"
    audit = folder / "chapter_reviews" / f"{sid}.json"
    audit.parent.mkdir(exist_ok=True)
    gaps = read(folder / "integration.json")["plan"]["gaps"]
    missing = read(folder / "coverage_gaps.json") if (folder / "coverage_gaps.json").exists() else []
    signature = digest([packet, rules, cache_model(api), getattr(api, "base", None), gaps, missing,
                        prompts.REVIEW, refs("quality-review", "figure-planning", "independent-entry"),
                        read(folder / "country_profile.json"), prepared[2] if sid == "dossiers" else None])

    def render_checked():
        html = render_report.assemble(folder, selected={sid}, prepared=prepared)
        section = BeautifulSoup(html, "html.parser").select_one("section.report-section")
        require(section and section["id"] == sid, "章片段缺失")
        check_report.check_figures(section, prepared[0])
        return html

    if resume and not feedback and path.exists() and audit.exists():
        try:
            old, review = read(path), read(audit)
            if (review.get("signature") == signature and review.get("verdict") == "pass"
                    and review.get("chapter_hash") == digest(old)):
                validate_chapter(old, packet)
                return render_checked()
        except (ValueError, KeyError, TypeError, AttributeError):
            pass
    entries = draft_entries(api, folder, packet, feedback)
    plan = plan_figures(api, folder, packet, feedback)
    rules += "\n只写章首、主体与比较分析。独立档案和图表由程序追加，勿重复写，figures 返回 []。"
    data = dict(packet, sources=compact_sources(packet["sources"]), chart_plan=plan,
                independent_entries=[dict(title=e["title"], answer=e["answer"]) for e in entries],
                editorial_feedback=feedback, research_gaps=gaps)
    if len(packed(packet["facts"])) > 70000:
        keys = {fid for c in packet["claims"].values() for fid in c["facts"] + c["counter"]}
        keys.update(fid for m in packet["metrics"].values() for fid in m["facts"])
        keys.update(re.findall(r"\[\[fact:([\w.-]+)\]\]", packed(entries)))
        chart_json = packed(plan)
        keys.update(k for k in packet["facts"] if '"' + k + '"' in chart_json)
        data["facts"] = {k: f for k, f in packet["facts"].items() if k in keys}
    if sid == "sources":
        data["not_searched"] = missing

    def validate(obj):
        obj["figures"] = plan["figures"]
        if entries:
            require(not any(b["type"] == "drawers" for blocks in [obj.get("blocks", [])] +
                            [p["blocks"] for p in obj.get("pages", [])] for b in blocks), "不要重复档案")
            obj.setdefault("blocks", []).append(dict(type="drawers", items=entries))
            if sid == "dossiers":
                obj["groups"] = {e["group"]: e["title"] for e in entries}
        validate_chapter(obj, packet)
        obj["revision"] = packet["revision"]
        save(path, obj)
        return obj, render_checked()

    for attempt in range(2):
        chapter, html = ask(api, f"chapter/{sid}", rules, data, validate)
        review = challenge(api, "chapter/" + sid, {"chapter": chapter, "evidence": packet_for_review(data)})
        if review["verdict"] == "pass":
            save(audit, dict(review, chapter_hash=digest(chapter), signature=signature))
            return html
        data["feedback"] = {"previous": chapter, "review": review}
    raise ValueError(f"{sid} 章节复审未通过 {review['finding']}")


def packet_for_review(data):
    return {k: v for k, v in data.items() if k != "feedback"}


def publish(path, html):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf8", dir=path.parent, delete=False) as tmp:
        tmp.write(html)
    candidate = Path(tmp.name)
    try:
        candidate.replace(path)
    finally:
        candidate.unlink(missing_ok=True)


def produce(api, country, as_of, folder, chapters=None, *, resume=False):
    try:
        return _produce(api, country, as_of, folder, chapters, resume)
    except (Exception, SystemExit) as exc:
        save(folder / "production.json", dict(status="failed", error=str(exc), chapters=chapters or CHAPTERS))
        raise


def _produce(api, country, as_of, folder, chapters, resume):
    selected = list(dict.fromkeys(chapter_id(k) for k in (chapters or CHAPTERS)))
    ws = workspace_for(country)
    state = folder / "production.json"
    save(state, dict(status="running", chapters=selected))
    context = compact_context(api, ws, country, as_of)
    plan_research(api, folder, country, as_of, context)
    prepared = research_all(api, folder)
    require(prepared[2], "全部专题缺少可用判断，不能发布")
    runner = report_runner(api, folder, dict(country=country, as_of=as_of))

    def write_selected(requests):
        def write(item):
            sid, feedback = item
            return sid, write_chapter(api, folder, prepared, sid, feedback, resume=resume and not feedback)

        # Give each large dossier chapter the full pool for its independent entries.
        regular = [(sid, note) for sid, note in requests.items() if sid not in ("dossiers", "important-laws")]
        results = dict(runner.dispatch(write, regular))
        for sid in requests:
            if sid not in results:
                results[sid] = write((sid, requests[sid]))[1]
        return {sid: results[sid] for sid in requests}

    fragments = write_selected(dict.fromkeys(selected, ""))
    for attempt in range(2):
        quality = assess(api, folder, prepared, fragments, attempt)
        if quality["critical"]:
            raise ValueError(f"总审严重事实错误 {quality['critical']}")
        if quality["passed"]:
            break
        if attempt:
            raise ValueError(f"总审返工后未通过 {quality['total']}")
        fragments.update(write_selected(quality["repair"]))
    out = report_dir(country)
    for sid in selected:
        audit = read(folder / "chapter_reviews" / f"{sid}.json")
        require(audit.get("verdict") == "pass" and
                audit.get("chapter_hash") == digest(read(folder / "chapters" / f"{sid}.json")),
                f"{sid} 复审后内容变化")
    if chapters:
        paths = [out / "chapters" / f"{sid}.html" for sid in selected]
        for path, html in zip(paths, fragments.values()):
            publish(path, html)
        html = "\n".join(fragments.values())
    else:
        candidate = folder / f"{country}.html"
        render_report.render(candidate)
        html = candidate.read_text(encoding="utf8")
        paths = [out / candidate.name]
        publish(paths[0], html)
    doc = BeautifulSoup(html, "html.parser")
    used = {fid for tag in doc.select("[data-facts]") for fid in tag["data-facts"].split()}
    runner = getattr(api, "container_runner", None)
    execution = {"backend": getattr(api, "report_backend", "direct"), "model": api.model}
    if runner and runner.version:
        execution.update(skill_id=runner.version[0], skill_version=runner.version[1],
                         skill_digest=runner.digest)
    save(state, dict(execution=execution, quality_score=quality["total"], status="passed", chapters=selected, outputs=list(map(str, paths)),
                     facts=len(prepared[1]), cited_facts=len(used), figures=len(doc.select("figure")),
                     cited_sources=len({prepared[1][k]["source_id"] for k in used}),
                     html_hash=digest(html)))
    print("已通过校验", *paths)
    return paths


def run_pipeline(api, country, as_of, fresh=True, chapters=None):
    selected = [chapter_id(k) for k in chapters] if chapters else None
    folder = prepare_evidence(api, country, as_of, fresh)
    return produce(api, country, as_of, folder, selected)
