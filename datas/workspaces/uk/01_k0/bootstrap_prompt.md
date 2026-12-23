你是行业认知初始化主持AI。按下附JSON的scope/sections/owners/规则，阅读已召回资料，输出纯JSON：{"request_id":请求ID,"claims":[{"id":"K0-001","section":"boundary","kind":"ai_prior","statement":"...","source_refs":[],"verification":"后续如何核查","owner":"MI04"}]}。owner 只能取 owners 列表中的编号。database_observation 的 source_refs 为 [{"id":证据ID,"quote":原文逐字短摘录}]，其他类型可引用类比资料但不能当事实。请使用既有知识给出实用行业地图和术语，不给无证据数字、最新法规或竞争判断；空缺可写gap。

{
  "schema": "industry-bootstrap-request/1.0",
  "scope": {
    "industry_id": "e-cigarette",
    "region": "UK",
    "purpose": "国家电子烟政策基线与版图"
  },
  "as_of": "2026-12-21",
  "sections": {
    "boundary": "行业定义、产品及地域边界、替代品",
    "product": "主要产品类别、功能骨架、技术与结构术语",
    "market": "市场统计口径、价值链和规模/增长的待核事实",
    "users": "用户、任务、场景及体验问题",
    "competition": "企业类型、竞争格局与待核竞争事实",
    "channel": "渠道、供应链角色及交易口径",
    "regulation": "安全、法规、标准及适用地区的核查方向",
    "evolution": "历史演进、技术变化、候选趋势与争议"
  },
  "sources": [],
  "retrieval_log": [],
  "required_claim_keys": [
    "id",
    "section",
    "kind",
    "statement",
    "source_refs",
    "verification",
    "owner"
  ],
  "kinds": [
    "database_observation",
    "ai_prior",
    "hypothesis",
    "gap"
  ],
  "owners": [
    "A1",
    "MI04",
    "MI06",
    "MI01",
    "MI08",
    "MI11",
    "MI02",
    "MI03",
    "MI10",
    "LN",
    "SX"
  ],
  "rules": [
    "所有记录初始状态为候选，不得批准事实/市场测量。",
    "database_observation 必须引用本请求中同范围直接证据及原文短摘录；跨行业只能作类比假设。",
    "AI先验只作稳定知识/术语/框架，不提供无源市场数字、当前份额、现行法规或具名公司现状。",
    "每个区块至少一条，允许明确未知；每条都要列验证路径和主责专家。",
    "owner 只能取 owners 中的专家编号。"
  ],
  "request_id": "dd59c5d2c13c59fb4f98e877be841e1e31c94175367bea1d4e5063b274c788de"
}