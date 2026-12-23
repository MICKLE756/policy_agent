#!/usr/bin/env python3
"""Portable K0 host entry. Prepares inputs; does not impersonate expert execution.
No network or model credentials required. Optional model command is explicitly provided by host.
"""
from pathlib import Path
import argparse, json, hashlib, datetime as dt, re, subprocess, shlex, sqlite3, html, csv, sys
import yaml
import group_publication

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
REG=json.loads((HERE/'group_registry.json').read_text(encoding='utf-8'))
SECTIONS={
 'boundary':'行业定义、产品及地域边界、替代品',
 'product':'主要产品类别、功能骨架、技术与结构术语',
 'market':'市场统计口径、价值链和规模/增长的待核事实',
 'users':'用户、任务、场景及体验问题',
 'competition':'企业类型、竞争格局与待核竞争事实',
 'channel':'渠道、供应链角色及交易口径',
 'regulation':'安全、法规、标准及适用地区的核查方向',
 'evolution':'历史演进、技术变化、候选趋势与争议'}
ROLES={'A1':['boundary','product','evolution'],'MI04':['product','evolution','users'],'MI06':['boundary','market','channel'],'MI01':['users','boundary'],'MI02':['users','product'],'MI03':['users','market'],'MI05':['competition','evolution'],'MI07':['channel','market'],'MI08':['regulation','boundary'],'MI09':['evolution','market'],'MI10':['competition','users'],'MI11':['market','users','product'],'LN':['users','evolution'],'MV':list(SECTIONS),'SX':list(SECTIONS)}

def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def put(p,v):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');tmp.replace(p)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def digest(v):return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def valid_date(s):return dt.date.fromisoformat(s)
def scope(ind,reg,purpose):
 if not ind.strip() or not reg.strip() or not purpose.strip():raise ValueError('scope fields required')
 return {'industry_id':ind.strip(),'region':reg.strip(),'purpose':purpose.strip()}
def same(a,b):return all(a.get(k)==b.get(k) for k in ('industry_id','region'))
def within(p,r):return p==r or r in p.parents
K0='01_k0'  # K0 群管文件目录（method.md 3.1）；登记包含性仍以传入的国家根为界
def _k0(w):return Path(w)/K0

def read_source(p,entry):
 # Bounded read-only local adapter. SQL never executes model-authored queries.
 if p.suffix.lower() in ('.sqlite','.sqlite3','.db'):
  con=sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True)
  try:
   tables=[r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name") if not r[0].startswith('sqlite_')]
   chosen=entry.get('tables',tables[:5]);out=[]
   for name in chosen:
    if name not in tables:raise ValueError('unknown table')
    q='"'+name.replace('"','""')+'"';cur=con.execute('SELECT * FROM '+q+' LIMIT 30'); cols=[x[0] for x in cur.description]
    out.append(('table:'+name,json.dumps([dict(zip(cols,r)) for r in cur.fetchall()],ensure_ascii=False,default=str)[:12000]))
   return out
  finally:con.close()
 if p.suffix.lower() not in ('.json','.jsonl','.txt','.md','.csv','.tsv','.html','.htm','.yaml','.yml'):raise ValueError('unsupported source format; use connector export/manifest')
 if p.stat().st_size>12_000_000:raise ValueError('source too large; provide scoped excerpt export')
 t=p.read_text(encoding='utf-8');t=re.sub(r'<[^>]+>',' ',t) if p.suffix.lower() in ('.html','.htm') else t
 # Keep contiguous, traceable excerpts. Select relevant chunks via query terms and declared section tags.
 chunks=[(f'chars:{i}-{min(i+6000,len(t))}',t[i:i+6000]) for i in range(0,len(t),6000)]
 terms=entry.get('query_terms',[]);return sorted(chunks,key=lambda c:-sum(c[1].lower().count(str(w).lower()) for w in terms))[:3]

def retrieve(manifest,sc,as_of):
 if not manifest:return [],[]
 mp=Path(manifest).resolve();m=read(mp);items=[];log=[]
 for i,e in enumerate(m.get('sources',[])[:30]):
  sid=e.get('id',f'S{i+1:03}');relation=e.get('relationship','direct');sr=e.get('scope',{})
  if relation not in ('direct','analogy') or (relation=='direct' and not same(sr,sc)):
   log.append({'id':sid,'state':'scope_excluded'});continue
  try:
   if e.get('as_of') and valid_date(e['as_of'])>valid_date(as_of):raise ValueError('future source')
   p=(mp.parent/e['path']).resolve()
   if not within(p,mp.parent) or not p.is_file():raise ValueError('source outside manifest folder or absent')
   for loc,t in read_source(p,e):
    if t.strip():items.append({'id':f'{sid}:{len(items)+1}','source_id':sid,'path':str(p),'locator':loc,'sha256':sha(p),'excerpt':t,'relationship':relation,'scope':sr,'as_of':e.get('as_of'),'evidence_family':e.get('evidence_family',sid),'sections':e.get('sections',list(SECTIONS))})
   log.append({'id':sid,'state':'retrieved','relationship':relation})
  except Exception as ex:log.append({'id':sid,'state':'unavailable','reason':str(ex)})
 return items[:45],log

def core_from_base(base,sc,path):
 # Core is one shared projection. Historic claims are priors, not independent evidence.
 if base.get('bootstrap'):
  themes=[{**c,'state':'provisional_bootstrap'} for c in base['bootstrap']['claims']]
 else:
  themes=[{'id':f'IND:cross:{i+1:02}','statement':c['theme'],'prior_evidence':c.get('evidence'),'kind':'inherited_context','state':'owner_recheck_required'} for i,c in enumerate(base.get('cross',[]))]
  themes += [{'id':f'IND:snapshot:{i+1:02}','statement':c.get('text',''),'owner':c.get('owner'),'scope':c.get('scope'),'kind':'inherited_context','state':'owner_recheck_required'} for i,c in enumerate(base.get('snapshot',[])) if i<17]
 return {'schema':'industry-core-brief/1.1','scope':sc,'as_of':base.get('as_of'),'base_sha256':sha(path),'state':'provisional' if base.get('bootstrap') else 'historical_context','themes':themes,'gaps':base.get('gaps',[]),'conflicts':base.get('conflicts',[]),'freshness':base.get('freshness',{}),'rules':['仅作共同研究起点；不自动视为事实或独立证据。','数字、法规、当前竞争格局回到主责原始证据核验。','新证据可以修正/撤回先验；同源证据不重复计数。']}

def write_core(w,base,sc,p):
 c=core_from_base(base,sc,p);put(w/'core_brief.json',c)
 lines=['# 行业共同认知核心提要','',f"行业：{sc['industry_id']} ｜ 地区：{sc['region']} ｜ 截点：{c['as_of']}",'',f"状态：{c['state']}；所有专家共享同一份概要。",'']
 for s in c['themes']:lines.append(f"- **{s.get('section',s.get('owner','行业'))}** [{s['kind']}] {s['statement']} ({s['id']})")
 lines+=['','## 使用规则']+['- '+r for r in c['rules']]
 (w/'core_brief.md').write_text('\n'.join(lines)+'\n',encoding='utf-8');return c

def has_baseline_content(b):
 return bool(b.get('snapshot') or b.get('cross') or any(m.get('claims') for m in b.get('modules',[])) or b.get('bootstrap',{}).get('claims'))

def prepare(w,sc,as_of,manifest=None,base_path=None,model_command=None,skip_seed=False):
 valid_date(as_of);w=_k0(w);w.mkdir(parents=True,exist_ok=True);sfile=w/'scope.json';p=w/'industry_base.json'
 if sfile.exists() and not same(read(sfile),sc):raise ValueError('workspace belongs to another industry or region')
 put(sfile,sc)
 if p.exists():
  existing=read(p)
  if not isinstance(existing,dict):raise ValueError('invalid baseline; review manually')
  es=existing.get('scope') or ({'industry_id':'e-cigarette','region':'US'} if existing.get('market')=='US e-cigarette' else {})
  if es and not same(es,sc):raise ValueError('baseline scope mismatch')
  if not has_baseline_content(existing):
   p.rename(w/('empty_baseline_'+sha(p)[:12]+'.json'))
 if not p.exists():
  seed=REG['base_seed']
  if base_path:
   b=read(base_path); bs=b.get('scope')
   if not bs and b.get('market')=='US e-cigarette':bs={'industry_id':'e-cigarette','region':'US'}
   if not bs or not same(bs,sc):raise ValueError('supplied baseline scope mismatch')
   if valid_date(b['as_of'])>valid_date(as_of):raise ValueError('future baseline')
   if has_baseline_content(b):put(p,b)
   else:put(w/('empty_supplied_baseline_'+digest(b)[:12]+'.json'),b)
  elif same(seed,sc) and not skip_seed:put(p,read(ROOT/seed['path']))
 if p.exists():
  b=read(p);bs=b.get('scope') or ({'industry_id':'e-cigarette','region':'US'} if b.get('market')=='US e-cigarette' else {})
  if not same(bs,sc):raise ValueError('baseline scope mismatch')
  if valid_date(b['as_of'])>valid_date(as_of):raise ValueError('future baseline')
  core=write_core(w,b,sc,p);status={'status':'reuse','scope':sc,'base_sha256':sha(p),'core_sha256':sha(w/'core_brief.json'),'as_of':as_of,'age_days':(valid_date(as_of)-valid_date(b['as_of'])).days,'refresh_required':(valid_date(as_of)-valid_date(b['as_of'])).days>90,'source_status':core['state']};put(w/'preflight.json',status);return status
 ev,log=retrieve(manifest,sc,as_of)
 req={'schema':'industry-bootstrap-request/1.0','scope':sc,'as_of':as_of,'sections':SECTIONS,'sources':ev,'retrieval_log':log,'required_claim_keys':['id','section','kind','statement','source_refs','verification','owner'],'kinds':['database_observation','ai_prior','hypothesis','gap'],'owners':list(REG['active_order']),'rules':['所有记录初始状态为候选，不得批准事实/市场测量。','database_observation 必须引用本请求中同范围直接证据及原文短摘录；跨行业只能作类比假设。','AI先验只作稳定知识/术语/框架，不提供无源市场数字、当前份额、现行法规或具名公司现状。','每个区块至少一条，允许明确未知；每条都要列验证路径和主责专家。','owner 只能取 owners 中的专家编号。']}
 req['request_id']=digest(req);put(w/'bootstrap_request.json',req)
 prompt='你是行业认知初始化主持AI。按下附JSON的scope/sections/owners/规则，阅读已召回资料，输出纯JSON：{"request_id":请求ID,"claims":[{"id":"K0-001","section":"boundary","kind":"ai_prior","statement":"...","source_refs":[],"verification":"后续如何核查","owner":"MI04"}]}。owner 只能取 owners 列表中的编号。database_observation 的 source_refs 为 [{"id":证据ID,"quote":原文逐字短摘录}]，其他类型可引用类比资料但不能当事实。请使用既有知识给出实用行业地图和术语，不给无证据数字、最新法规或竞争判断；空缺可写gap。\n\n'+json.dumps(req,ensure_ascii=False,indent=2)
 (w/'bootstrap_prompt.md').write_text(prompt,encoding='utf-8');status={'status':'needs_host_ai','scope':sc,'request_id':req['request_id'],'as_of':as_of,'sources_retrieved':len(ev),'retrieval_log':log};put(w/'preflight.json',status)
 if model_command:
  # Trusted host-supplied command only. No shell. Command must accept prompt on stdin, JSON on stdout.
  r=subprocess.run(shlex.split(model_command),input=prompt,text=True,capture_output=True,check=True,timeout=180);c=json.loads(r.stdout);put(w/'bootstrap_candidate.json',c);return commit(w,c)
 return status

def validate_candidate(req,c):
 if c.get('request_id')!=req['request_id']:raise ValueError('request ID mismatch')
 claims=c.get('claims');assert isinstance(claims,list) and claims,'empty claims'
 ids=set();seen=set();evidence={e['id']:e for e in req['sources']};out=[]
 for x in claims:
  if not isinstance(x,dict) or any(k not in x for k in req['required_claim_keys']):raise ValueError('missing claim fields')
  i=x['id'];s=x['section'];k=x['kind'];t=x['statement']
  if i in ids:raise ValueError(f'invalid claim {i}: duplicate id')
  if s not in SECTIONS:raise ValueError(f'invalid claim {i}: section {s}')
  if k not in req['kinds']:raise ValueError(f'invalid claim {i}: kind {k}')
  if x['owner'] not in REG['active_order']:raise ValueError(f'invalid claim {i}: owner {x["owner"]}')
  if not str(t).strip() or not str(x['verification']).strip():raise ValueError(f'invalid claim {i}: empty statement or verification')
  if x.get('approved') or x.get('status') in ('approved','verified','published') or x.get('type')=='F':raise ValueError('bootstrap cannot assert approved facts')
  refs=x['source_refs'];assert isinstance(refs,list),'bad source refs'
  for r in refs:
   ev=evidence.get(r.get('id'));q=r.get('quote','')
   if not ev or not q or q not in ev['excerpt']:raise ValueError('untraceable excerpt')
   if not Path(ev['path']).is_file() or sha(ev['path'])!=ev['sha256']:raise ValueError('source changed since retrieval')
   if k=='database_observation' and ev['relationship']!='direct':raise ValueError('analogy cannot be direct observation')
  if k=='database_observation' and not refs:raise ValueError('database observation without evidence')
  # Conservative numeric filter for unsupported priors; semantic reviewer still necessary.
  if k in ('ai_prior','hypothesis') and re.search(r'\d+(?:\.\d+)?\s*(?:%|％|亿|万|美元|亿元|million|billion)|20\d{2}',str(t),re.I):raise ValueError('unverified quantitative/current prior')
  ids.add(i);seen.add(s);out.append({k0:x[k0] for k0 in req['required_claim_keys']}|{'status':'provisional','evidence_families':sorted({evidence[r['id']]['evidence_family'] for r in refs})})
 if seen!=set(SECTIONS):raise ValueError('missing sections: '+str(set(SECTIONS)-seen))
 return out

def commit(w,c):
 w=_k0(w);req=read(w/'bootstrap_request.json');st=read(w/'preflight.json')
 if st['status']!='needs_host_ai' or (w/'industry_base.json').exists():raise ValueError('cannot overwrite existing baseline via bootstrap')
 if not same(req['scope'],read(w/'scope.json')):raise ValueError('scope mismatch')
 cs=validate_candidate(req,c);sc=req['scope'];p=w/'industry_base.json'
 b={'schema':'industry_base/1.1','market':sc['industry_id']+' / '+sc['region'],'scope':sc,'as_of':req['as_of'],'version':'bootstrap-'+req['request_id'][:10],'status':'provisional_bootstrap','bootstrap':{'claims':cs,'request_id':req['request_id'],'retrieval_log':req['retrieval_log'],'evidence':req['sources'],'approval':'not_approved'},'snapshot':[],'modules':[],'cross':[],'freshness':{},'conflicts':[],'gaps':[{'owner':c['owner'],'gap':c['statement'],'impact':c['verification']} for c in cs if c['kind']=='gap'],'predictions':[],'revisions':[],'sources':{},'rules':['初始化候选，不是正式行业测量；原行业专用硬编码脚本不得用于本工作区。']}
 put(p,b);write_core(w,b,sc,p);status={'status':'provisional_ready','scope':sc,'as_of':req['as_of'],'base_sha256':sha(p),'core_sha256':sha(w/'core_brief.json'),'claims':len(cs),'approval':'not_approved'};put(w/'preflight.json',status);return status

def context(w,expert):
 w=_k0(w);st=read(w/'preflight.json');sc=read(w/'scope.json')
 if st['status'] not in ('reuse','provisional_ready'):raise ValueError('K0 not ready; host must generate and commit overview')
 if sha(w/'industry_base.json')!=st['base_sha256'] or sha(w/'core_brief.json')!=st['core_sha256']:raise ValueError('baseline/core changed; run prepare again')
 if expert not in REG['active_order']:raise ValueError('unknown expert')
 core=read(w/'core_brief.json');base=read(w/'industry_base.json');deps=yaml.safe_load((ROOT/REG['legacy_dependencies']).read_text(encoding='utf-8'));routes=[e for e in deps['edges'] if e[0]==expert];owners=set([e[1] for e in routes if e[1] in REG['active_order']]+REG['additional_inputs'].get(expert,[]));sources={}
 custom=w/'state_registry.json';reg=read(custom) if custom.exists() else {}
 for owner in sorted(owners):
  # Existing US archived states only used in matching scope. Custom states must be explicitly registered.
  e=reg.get(owner);path=None
  if e and same(e.get('scope',{}),sc):
   pp=(w.parent/e['path']).resolve()  # 登记路径以国家根（01_k0 的父级）为锚
   if within(pp,w.parent) and pp.is_file() and sha(pp)==e.get('sha256') and e.get('as_of') and valid_date(e['as_of'])<=valid_date(st['as_of']):path=pp
  elif same(REG['base_seed'],sc) and owner in REG['state_paths']:path=ROOT/REG['state_paths'][owner]
  if path and path.is_file():
   obj=read(path);src_date=(e or {}).get('as_of',obj.get('as_of'))
   if src_date:
    try:
     if valid_date(str(src_date)[:10])>valid_date(st['as_of']):sources[owner]={'state':'unavailable','reason':'future state'};continue
    except ValueError:pass # unresolved date stays historical context, not current evidence
   sources[owner]={'state':'available_not_consumed','path':str(path),'sha256':sha(path),'as_of':src_date,'approval':(e or {}).get('approval','historical_unverified'),'available_fields':sorted(obj) if isinstance(obj,dict) else [],'round':(e or {}).get('round','archived')}
  else:sources[owner]={'state':'unavailable'}
  if owner=='MI06' and sources[owner].get('state')=='available_not_consumed' and 'mi06_current' in REG and path==ROOT/REG['mi06_current']['state']:
   sources[owner].update(approval='host_reviewed_candidate_not_production_approved',schema=REG['mi06_current']['state_schema'],reader_note='Use explicit metric-specific fields; do not inherit legacy forms or combine amount and quantity.')
  if owner=='MI01' and sources[owner].get('state')=='available_not_consumed' and 'mi01_current' in REG and path==ROOT/REG['mi01_current']['state']:
   sources[owner].update(approval='scoped_host_reviewed_not_production_approved',schema=REG['mi01_current']['state_schema'],reader_note='Use scoped behavior and safety findings; no population extrapolation, old personas or marketing inference.')
  if owner=='MI02' and sources[owner].get('state')=='available_not_consumed' and 'mi02_current' in REG and path==ROOT/REG['mi02_current']['state']:
   sources[owner].update(approval='scoped_host_reviewed_not_production_approved',schema=REG['mi02_current']['state_schema'],reader_note='Use scoped event evidence and research disposition; do not inherit legacy queue/floors or infer population frequency.')
 focus=[theme for theme in core['themes']
        if theme.get('section') in ROLES[expert] or theme.get('owner') in owners|{expert}
        or (expert=='MI01' and theme.get('id','').startswith('IND:cross:'))]
 packet={'schema':'expert-context-packet/1.1','expert':expert,'scope':sc,'core_sha256':st['core_sha256'],'core_path':'core_brief.json','prior_focus':focus, 'selected_modules':[m for m in base.get('modules',[]) if m.get('code') in owners|{expert}],'sources':sources,'routes':routes,'status':'input_prepared_not_expert_run'}
 packet['publication_review']=group_publication.policy(ROOT,REG,expert)
 docset=REG.get('context_documents',{}).get(expert)
 if docset and same(docset['scope'],sc):
  documents={}
  for doc_id,doc in docset['documents'].items():
   if valid_date(doc['as_of'])>valid_date(st['as_of']):continue
   source=(ROOT/doc['path']).resolve()
   info={k:doc[k] for k in ('owner','label','as_of','role')}
   if within(source,ROOT) and source.is_file():
    info.update(state='available_not_consumed',path=str(source),sha256=sha(source))
   else:info.update(state='unavailable')
   documents[doc_id]=info
  packet['reference_documents']=documents
 lib=REG.get('shared_services',{}).get('Library',{})
 if lib and same(lib.get('scope',{}),sc) and (ROOT/lib['database']).is_file():
  # Availability is not consumption; only registered scoped query results count as evidence.
  db=ROOT/lib['database']; con=sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)
  try:
   heads=con.execute('SELECT id,head FROM assets WHERE industry=? ORDER BY id',(sc['industry_id'],)).fetchall()
   packet['library']={'state':'available_not_consumed','database':str(db),'entry':str(ROOT/lib['entry']),'asset_heads_digest':digest(heads),'scope':sc,'request_entry':str(ROOT/lib['request_entry']) if lib.get('request_entry') else None,'request_protocol':str(ROOT/lib['request_protocol']) if lib.get('request_protocol') else None,'source_pipeline_entry':str(ROOT/lib['source_pipeline_entry']) if lib.get('source_pipeline_entry') else None,'source_pipeline_protocol':str(ROOT/lib['source_pipeline_protocol']) if lib.get('source_pipeline_protocol') else None,'service_status':'host_dispatch_required','note':'通过Library query/measure调用，保留标签候选及范围限制；返回回执，不假定已读取'}
  finally:con.close()
 else:packet['library']={'state':'unavailable_for_this_scope','note':'为新行业登记独立数据及适用标签字典；禁止复用其他行业库作为事实'}
 put(w/f'{expert}_context.json',packet);return {'expert':expert,'available':sum(x['state']=='available_not_consumed' for x in sources.values()),'missing':sum(x['state']=='unavailable' for x in sources.values()),'core_sha256':st['core_sha256']}

def receipt(w,expert,r):
 w=_k0(w);p=read(w/f'{expert}_context.json');assert r.get('core_sha256')==p['core_sha256'] and r.get('expert')==expert,'receipt context mismatch'
 assert sha(w/'core_brief.json')==p['core_sha256'],'core changed'
 uses=r.get('uses',[]);seen=set()
 for u in uses:
  if u.get('document_id'):
   e=p.get('reference_documents',{}).get(u['document_id'],{})
   if e.get('owner')!=u['owner']:raise ValueError('document owner mismatch')
  else:e=p['sources'].get(u['owner'],{})
  if e.get('state')!='available_not_consumed' or u.get('sha256')!=e.get('sha256') or sha(e['path'])!=e['sha256'] or not u.get('claim_id') or not u.get('locator'):raise ValueError('invalid evidence usage')
  seen.add(u['owner'])
 out={'expert':expert,'core_sha256':p['core_sha256'],'uses':uses,'used_owners':sorted(seen),'state':'declared_usage_integrity_checked_not_semantic_approval'};put(w/f'{expert}_receipt.json',out);return out

def register_state(w,expert,path,as_of,round_id):
 if expert not in REG['active_order']:raise ValueError('unknown expert')
 k=_k0(w);sc=read(k/'scope.json'); st=read(k/'preflight.json');path=Path(path).resolve()
 if not within(path,Path(w).resolve()) or not path.is_file():raise ValueError('state must be inside workspace')
 if valid_date(as_of)>valid_date(st['as_of']):raise ValueError('future state')
 obj=read(path)
 if not isinstance(obj,dict) or not same(obj.get('scope',{}),sc):raise ValueError('state needs explicit matching scope')
 rp=k/'state_registry.json';reg=read(rp) if rp.exists() else {};old=reg.get(expert)
 item={'path':str(path.relative_to(Path(w).resolve())),'scope':sc,'sha256':sha(path),'as_of':as_of,'round':round_id,'approval':'candidate_unapproved'};reg[expert]=item;put(rp,reg)
 affected=[]
 for p in k.glob('*_receipt.json'):
  for u in read(p).get('uses',[]):
   if u.get('owner')==expert and u.get('sha256')!=item['sha256']:affected.append({'reader':read(p).get('expert'),'claim_id':u['claim_id'],'reason':'source snapshot changed','owner':expert,'old_sha256':u['sha256'],'new_sha256':item['sha256'],'state':'needs_review'})
 qp=k/'claim_review_queue.json';previous=read(qp).get('items',[]) if qp.exists() else [];merged={digest(x):x for x in previous+affected};put(qp,{'items':list(merged.values()),'note':'candidate change detection; semantic review and actual rerun not performed'})
 return {'registered':expert,'state':item,'affected_claims':len(affected)}

def cli():
 p=argparse.ArgumentParser();s=p.add_subparsers(dest='cmd',required=True)
 a=s.add_parser('prepare');a.add_argument('--workspace',type=Path,required=True);a.add_argument('--industry-id',required=True);a.add_argument('--region',required=True);a.add_argument('--purpose',required=True);a.add_argument('--as-of',default=dt.date.today().isoformat());a.add_argument('--sources',type=Path);a.add_argument('--baseline',type=Path);a.add_argument('--model-command')
 for cmd in ('commit','context','receipt','register-state'):
  a=s.add_parser(cmd);a.add_argument('--workspace',type=Path,required=True)
  if cmd in ('context','receipt','register-state'):a.add_argument('--expert',required=True)
  if cmd=='register-state':a.add_argument('--state',required=True,type=Path);a.add_argument('--as-of',required=True);a.add_argument('--round-id',required=True)
  if cmd in ('commit','receipt'):a.add_argument('--candidate' if cmd=='commit' else '--input',type=Path,required=True)
 for cmd in ('review-policy','freeze-publication','review-publication'):
  a=s.add_parser(cmd);a.add_argument('--expert',required=True)
  if cmd!='review-policy':a.add_argument('--subject',type=Path,required=True)
  if cmd=='review-publication':a.add_argument('--review',type=Path,required=True)
 a=p.parse_args()
 if a.cmd in ('review-policy','freeze-publication','review-publication'):
  try:
   out=group_publication.policy(ROOT,REG,a.expert)
   if a.cmd!='review-policy':out=group_publication.freeze(a.subject,out)
   if a.cmd=='review-publication':out=group_publication.verify(out,a.review)
  except (ValueError,OSError,KeyError) as exc:p.error(str(exc))
  print(json.dumps(out,ensure_ascii=False,indent=2));return
 w=a.workspace.resolve()
 if a.cmd=='prepare':o=prepare(w,scope(a.industry_id,a.region,a.purpose),a.as_of,a.sources,a.baseline,a.model_command)
 elif a.cmd=='commit':o=commit(w,read(a.candidate))
 elif a.cmd=='context':o=context(w,a.expert)
 elif a.cmd=='register-state':o=register_state(w,a.expert,a.state,a.as_of,a.round_id)
 else:o=receipt(w,a.expert,read(a.input))
 print(json.dumps(o,ensure_ascii=False,indent=2))
if __name__=='__main__':
 try:cli()
 except (ValueError,OSError,KeyError) as exc:raise SystemExit(str(exc))
