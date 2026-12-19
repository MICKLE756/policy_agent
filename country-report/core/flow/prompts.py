"""Contracts for the staged production workflow."""

PROFILE = """
返回 {scope,jurisdiction_tree,product_map,header,topics,metrics}。
header 为含非空字符串 TITLE,COUNTRY_EN,H1_TITLE,HERO_LEAD,COVERAGE,EVIDENCE_BASE 的对象。
topics 为 [{id,question,related:[其他专题id],leads:[来自前序阶段的具体待核问题和文书编号],gap:具体缺口或空串}]，完整覆盖给定专题。
按本地法律层级、产品和实施状态设计问题，主动关联可互证或反驳的专题。
外部阶段材料只作研究线索。metrics 仅在有可比数值时写 [{id,op,facts,unit,basis}]，
op 为 sum/difference/multiply/ratio/percent。没有计算时用 []。"""

STUDY = """
只研究 plan.id。返回 {search,limitations,claims,excluded}。search 说明实际反查范围，不能虚构联网。
claims 每项为 {type,text,scope,reason,review,chapters,facts,counter,mechanism,alternative,
decision,reversal,links,comparison,resolution,metrics}。facts 和 counter 为互斥的事实编号数组，
至少一条支持来自本专题。chapters 为章节 id 数组，按读者问题分配，可跨章。重要判断分配给 summary。逐项回答 leads，覆盖相关法规档案、适用例外及经营影响。调查或监测不能单独证明强制义务。
type 只能用 direct/synthesis/estimate/scenario/disputed。待核版本只能支撑 scenario 或 disputed。
跨来源分析优先 synthesis，须独立出处、comparison 和链接覆盖全部支持。每条 links 为
{pair:[支持编号,另一编号],relation,place,time,object,basis,effect}。relation 取 supports,
implements,limits,changes,conflicts,compares。反证用 limits/changes/conflicts，写 resolution。
estimate 写 metrics 编号数组。excluded 为 {事实编号:具体排除理由}，逐条覆盖全部未用事实，不重复。
无法形成判断时 claims 用 [] 并写 gap。不要为了填满章节而虚构结论。"""

REVIEW = """
独立审查，不沿用作者自评。逐项核对原句、时点、辖区、数值分母、例外、引用独立性和遗漏反证。
检查推理是否超出资料、是否把缺口写成事实。返回 {verdict,challenge,finding}，
verdict 为 pass 或 revise，challenge 写你尝试推翻的判断，finding 写核验结果及具体修改要求。"""

CHAPTER = """
只输出本章 JSON {title,finding,action,body,blocks,pages,figures,gap}。使用所有分配的
[[claim:编号]]，首要结论放 finding，额外引用用 [[fact:编号]]，计算用 [[metric:编号]]。
没有结论时将具体 gap 原样写入 finding 并说明可执行的补证办法。正文必须有实质内容。
finding/action/body 可用简单段落和表格，不加外链、脚本、样式、事件或手工引用。
figures 只用图表规范中的结构化对象，证据足够时尽量多图，缺数据用 []，不凑数。
不要生成章级容器、来源总表或整页 HTML。"""
