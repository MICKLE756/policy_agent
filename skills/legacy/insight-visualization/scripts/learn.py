#!/usr/bin/env python3
"""Persistent VIS learning orchestration. Semantic research/review is a separate, authorized agent task.
No web/model credentials are implied; no self-approval or automatic production mutation.
"""
import argparse, copy, datetime as dt, hashlib, json, os, re, subprocess, sys
from pathlib import Path
from urllib.parse import urlsplit
BASE=Path(__file__).resolve().parents[1]
POLICY=json.loads((BASE/'references/learning_policy.json').read_text(encoding='utf-8'))
REG={x['id'] for x in json.loads((BASE/'references/component_registry.json').read_text(encoding='utf-8'))}
CRITERIA=tuple(POLICY['case_review_criteria'])

def need(ok,msg):
    if not ok: raise ValueError(msg)
def read(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def canonical(o): return json.dumps(o,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def digest(o): return hashlib.sha256(canonical(o)).hexdigest()
def file_hash(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def nonempty(v): return isinstance(v,str) and bool(v.strip())
def valid_id(v): return isinstance(v,str) and bool(re.fullmatch(r'[A-Za-z0-9_-]{1,90}',v))
def valid_sha(v): return isinstance(v,str) and bool(re.fullmatch('[a-f0-9]{64}',v))
def date(v): return dt.date.fromisoformat(v)
def source_key(c):
    return (c.get('source_url') or c.get('artifact_sha256',''),c['locator'].strip())
def validate_case(c):
    required=('case_id','revision','kind','title','origin','publisher','locator','access_date','inspection','source_observation','design_pattern','limitations','components','tags','rights','author','qualification','proposed_action')
    need(isinstance(c,dict) and all(k in c for k in required),'case fields missing')
    need(valid_id(c['case_id']) and type(c['revision']) is int and c['revision']>0,'case id/revision')
    need(c['kind'] in ('method','publication','internal','failure') and c['origin'] in ('external','internal'),'case kind/origin')
    need(all(nonempty(c[k]) for k in required if k not in ('revision','components','tags')),'case text fields')
    date(c['access_date']);need(c['inspection'] in ('text','visual','reproduced','internal_artifact'),'inspection level')
    need(isinstance(c['components'],list) and c['components'] and set(c['components'])<=REG,'unknown components')
    need(isinstance(c['tags'],list) and c['tags'] and all(nonempty(x) for x in c['tags']),'tags required')
    if c['origin']=='external':
        u=urlsplit(c.get('source_url',''));need(u.scheme in ('http','https') and u.hostname and not u.username and not u.password,'original source URL required')
    else: need(valid_sha(c.get('artifact_sha256')) and nonempty(c.get('artifact_name')),'internal artifact fingerprint/name required')
    need(c.get('status','candidate')=='candidate','new cases must be candidates')
    return copy.deepcopy(c)
class Store:
    def __init__(self,folder):
        self.folder=Path(folder);self.folder.mkdir(parents=True,exist_ok=True);self.path=self.folder/'events.jsonl';self.events=[]
        prev='0'*64
        if self.path.exists():
            for raw in self.path.read_text(encoding='utf-8').splitlines():
                if not raw.strip():continue
                e=json.loads(raw);h=e.pop('event_hash');need(e.get('prev_hash')==prev and e.get('sequence')==len(self.events)+1 and h==digest(e),'event log hash/sequence mismatch')
                prev=h;self.events.append(dict(e,event_hash=h))
    def append(self,kind,payload):
        e=dict(sequence=len(self.events)+1,prev_hash=self.events[-1]['event_hash'] if self.events else '0'*64,kind=kind,payload=payload)
        e['event_hash']=digest(e)
        # Single-writer CLI; OS exclusive lock prevents concurrent append of a stale head.
        lock=self.folder/'.write.lock'; fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        try:
            latest=Store(self.folder)
            need(len(latest.events)==len(self.events) and (not self.events or latest.events[-1]['event_hash']==self.events[-1]['event_hash']),'concurrent update; reload store')
            with self.path.open('a',encoding='utf8') as f:f.write(json.dumps(e,ensure_ascii=False,allow_nan=False)+'\n');f.flush();os.fsync(f.fileno())
            self.events.append(e)
        finally:os.close(fd);lock.unlink()
        return e
    def state(self):
        s={'cases':{},'feedback':{},'proposals':{},'reviews':{},'research_runs':[]}
        for e in self.events:
            k,p=e['kind'],e['payload']
            if k=='case':
                s['cases'][p['case_id']]=dict(p,status='candidate');s['reviews'].pop(p['case_id'],None)
            elif k=='case_review':s['cases'][p['case_id']]['status']=p['disposition'];s['reviews'][p['case_id']]=p
            elif k=='feedback':s['feedback'][p['feedback_id']]=p
            elif k=='proposal':s['proposals'][p['proposal_id']]=dict(p,status='candidate')
            elif k=='proposal_review':s['proposals'][p['proposal_id']]['status']=p['disposition']
            elif k=='research_run':s['research_runs'].append(p)
            else:raise ValueError('unknown event kind')
        return s
    def ingest(self,c):
        c=validate_case(c);s=self.state();old=s['cases'].get(c['case_id'])
        need(c['revision']==(old['revision']+1 if old else 1),'case revision must increase by one')
        need(not any(source_key(x)==source_key(c) and x['case_id']!=c['case_id'] for x in s['cases'].values()),'duplicate source/locator; update existing case')
        return self.append('case',c)
    def review(self,r):
        s=self.state();c=s['cases'].get(r.get('case_id'));need(c is not None,'case missing');need(r.get('case_digest')==digest({k:v for k,v in c.items() if k!='status'}),'review stale case')
        need(nonempty(r.get('reviewer')) and r['reviewer'].strip().casefold()!=c['author'].strip().casefold() and nonempty(r.get('independence')),'separate reviewer and independence basis required')
        scores=r.get('criteria',{});need(set(scores)==set(CRITERIA),'review every criterion')
        need(all(type(z.get('score')) is int and 0<=z['score']<=4 and nonempty(z.get('basis')) for z in scores.values()),'scores require evidence')
        disp=r.get('disposition');need(disp in ('reference_approved','classic_approved','revise','reject'),'invalid disposition')
        if disp.endswith('_approved'):
            need(min(x['score'] for x in scores.values())>=POLICY['minimum_score'] and r.get('open_blockers')==[] and nonempty(r.get('source_check')),'unresolved quality or source blocker')
        if disp=='classic_approved':
            need(c['kind']!='failure' and c['inspection'] in ('visual','reproduced','internal_artifact') and nonempty(r.get('reuse_test_locator')) and nonempty(r.get('reader_check')),'classic requires artifact/replication, independent reader and reuse evidence')
        return self.append('case_review',r)
    def feedback(self,f):
        need(valid_id(f.get('feedback_id')) and f['feedback_id'] not in self.state()['feedback'],'new feedback id required')
        need(all(nonempty(f.get(k)) for k in ('expert','report_locator','problem','desired','source_kind','classification','submitted_by')),'feedback fields required')
        need(f['classification'] in POLICY['feedback_classes'] and f.get('priority') in ('P0','P1','P2'),'invalid category/priority')
        need(isinstance(f.get('components'),list) and set(f['components'])<=REG,'component list required')
        # No raw user identifiers or sensitive evidence copied into learning store.
        need(nonempty(f.get('data_handling')),'privacy/data minimization statement required')
        return self.append('feedback',dict(f,status='open'))
    def plan(self,asof):
        now=date(asof);s=self.state();catalog=read(BASE/'references/case_source_catalog.json');jobs=[]
        for src in catalog:
            c=s['cases'].get(src['id']);last=date(c['access_date']) if c else None
            if last is None or (now-last).days>=src['cadence_days']:
                jobs.append({'trigger':'source_recheck','source_id':src['id'],'url':src['url'],'purpose':src['purpose'],'instruction':'检查是否有新的原始图例、方法变化或失效链接；保留原版。'})
        for f in s['feedback'].values():
            # A release cannot be marked completed by existence of a proposal.
            linked=[p for p in s['proposals'].values() if f['feedback_id'] in p.get('feedback_ids',[]) and p['status']=='candidate_verified']
            if f['status']=='open' and not linked:jobs.append({'trigger':'feedback','id':f['feedback_id'],'priority':f['priority'],'problem':f['problem'],'expected':f['desired'],'classification':f['classification'],'components':f['components'],'instruction':'主动寻找有原始出处的成功与失败案例；区分选型、组件、布局、数据问题；输出可检验改进。'})
        # Search beyond fixed catalog, including new patterns; only real completed research runs satisfy cadence.
        last=[date(r['as_of']) for r in s['research_runs'] if r.get('open_scan')]
        if not last or (now-max(last)).days>=POLICY['open_scan_days']:
            jobs.append({'trigger':'open_discovery','priority':'P1','queries':POLICY['open_discovery_queries'],'instruction':'在已有组件之外主动发现知识表达方法，收集原始网页或有授权的原图/数据；至少寻找一个反例，不要求每次新增组件。'})
        for j in jobs:
            j['job_id']=j['trigger']+'-'+str(j.get('source_id',j.get('id','periodic')))
        return {'schema':'vis-research-request/1.1','as_of':asof,'jobs':jobs,'required_output':'案例记录数组；每条标明实际取得的来源、定位、阅读/视觉方式、原始事实与设计归纳、局限；未取得来源不能声称已研究。','status':'requires_research_runner'}
    def propose(self,p):
        s=self.state();need(valid_id(p.get('proposal_id')) and p['proposal_id'] not in s['proposals'],'new proposal id')
        need(all(nonempty(p.get(k)) for k in ('title','author','change','compatibility','rollback','version','reader_evaluation')),'proposal fields')
        need(p.get('case_ids') and set(p['case_ids'])<=set(s['cases']),'link researched cases')
        need(isinstance(p.get('feedback_ids'),list) and set(p['feedback_ids'])<=set(s['feedback']),'link feedback')
        need(isinstance(p.get('files'),dict) and p['files'] and all(valid_sha(v) for v in p['files'].values()),'candidate file hashes required')
        for n,h in p['files'].items():
            path=(BASE/n).resolve();need(BASE.resolve() in path.parents and path.is_file() and file_hash(path)==h,'candidate artifact mismatch: '+n)
        need(nonempty(p.get('test_receipt')),'test receipt locator required')
        p=copy.deepcopy(p);p['case_digests']={i:digest({k:v for k,v in s['cases'][i].items() if k!='status'}) for i in p['case_ids']}
        return self.append('proposal',p)
    def verify_proposal(self,r):
        s=self.state();p=s['proposals'].get(r.get('proposal_id'));need(p is not None,'proposal missing')
        need(r.get('proposal_digest')==digest({k:v for k,v in p.items() if k!='status'}),'proposal review stale')
        need(nonempty(r.get('reviewer')) and r['reviewer'].strip().casefold()!=p['author'].strip().casefold() and nonempty(r.get('independence')),'separate release reviewer required')
        need(r.get('disposition') in ('candidate_verified','revise','reject'),'proposal disposition')
        if r['disposition']=='candidate_verified':
            need(r.get('open_blockers')==[] and all(nonempty(r.get(k)) for k in ('semantic_check','compatibility_check','visual_check','test_receipt_check')),'explicit verification checks required')
            for n,h in p['files'].items():need(file_hash(BASE/n)==h,'candidate bytes changed')
            for i,h in p.get('case_digests',{}).items():need(i in s['cases'] and digest({k:v for k,v in s['cases'][i].items() if k!='status'})==h,'source case changed; new proposal required')
        return self.append('proposal_review',r)
    def recommend(self,terms,include_candidates=False):
        words=[w.strip().casefold() for w in terms if w.strip()];out=[]
        for c in self.state()['cases'].values():
            if c['status'] not in ('classic_approved','reference_approved') and not (include_candidates and c['status']=='candidate'):continue
            hay=' '.join([c['title'],c['design_pattern'],c['limitations'],*c['tags'],*c['components']]).casefold();n=sum(w in hay for w in words)
            if n:out.append((n,c))
        return [c for n,c in sorted(out,key=lambda x:(-x[0],x[1]['case_id']))]

def run_research(store,asof,runner):
    plan=store.plan(asof)
    if not plan['jobs']:return {'status':'nothing_due'}
    # Explicit trusted runner supplied by operator; never evaluate web text as commands.
    need(runner,'configure authorized runner argv; no implicit browsing/model invocation')
    proc=subprocess.run(runner,input=json.dumps(plan,ensure_ascii=False),encoding='utf8',capture_output=True,timeout=600,check=True)
    result=json.loads(proc.stdout);need(isinstance(result,dict) and isinstance(result.get('cases'),list) and nonempty(result.get('runner')) and isinstance(result.get('source_receipts'),list) and result['source_receipts'],'research receipts required')
    # Validate provenance contract; completion is an external runner assertion, not independently authenticated.
    requested={j['job_id'] for j in plan['jobs']};receipts=result['source_receipts'];retrieved=set();completed=set()
    for r in receipts:
        need(isinstance(r,dict) and r.get('job_id') in requested and r.get('status') in ('retrieved','unavailable','no_relevant_result') and nonempty(r.get('detail')),'invalid receipt or unrequested job')
        if r['status']=='retrieved':
            u=urlsplit(r.get('url',''));need(u.scheme in ('http','https') and u.hostname and nonempty(r.get('locator')) and nonempty(r.get('access_date')) and r.get('inspection') in ('text','visual','reproduced'),'retrieved source requires provenance');date(r['access_date']);retrieved.add((r['url'],r['locator'].strip()));completed.add(r['job_id'])
    # An empty or failed search cannot satisfy the open discovery cadence.
    open_done=bool(result.get('open_scan_completed')) and 'open_discovery-periodic' in completed
    known=store.state()['cases'].copy();keys={source_key(c):i for i,c in known.items()}
    for c in result['cases']:
        validate_case(c);need(c['origin']=='external' and source_key(c) in retrieved,'runner case must match retrieved source receipt');old=known.get(c['case_id']);need(c['revision']==(old['revision']+1 if old else 1),'revision conflict');need(keys.get(source_key(c),c['case_id'])==c['case_id'],'duplicate source');keys[source_key(c)]=c['case_id'];known[c['case_id']]=c
    for c in result['cases']:store.ingest(c)
    store.append('research_run',{'as_of':asof,'runner':result['runner'],'source_receipts':result['source_receipts'],'case_ids':[c['case_id'] for c in result['cases']],'open_scan':open_done,'plan_hash':digest(plan),'approval':'candidate_only'})
    return {'status':'research_results_registered_not_approved','cases':len(result['cases'])}

def main():
    p=argparse.ArgumentParser();p.add_argument('--store',default=str(BASE/'learning/store'));s=p.add_subparsers(dest='cmd',required=True)
    for cmd in ('ingest','review-case','feedback','propose','verify-proposal'):
        a=s.add_parser(cmd);a.add_argument('json_file')
    a=s.add_parser('plan');a.add_argument('--as-of',required=True)
    a=s.add_parser('run-research');a.add_argument('--as-of',required=True);a.add_argument('--runner',nargs=argparse.REMAINDER,required=True)
    a=s.add_parser('recommend');a.add_argument('terms',nargs='+');a.add_argument('--include-candidates',action='store_true')
    s.add_parser('status');a=s.add_parser('init');a.add_argument('--seed',default=str(BASE/'learning/seed/cases.json'))
    a=p.parse_args();st=Store(a.store)
    if a.cmd=='init':
        for c in read(a.seed):
            if c['case_id'] not in st.state()['cases']:st.ingest(c)
        out=st.state()
    elif a.cmd=='status':out=st.state()
    elif a.cmd=='plan':out=st.plan(a.as_of)
    elif a.cmd=='run-research':out=run_research(st,a.as_of,a.runner)
    elif a.cmd=='recommend':out=st.recommend(a.terms,a.include_candidates)
    else:out={'ingest':st.ingest,'review-case':st.review,'feedback':st.feedback,'propose':st.propose,'verify-proposal':st.verify_proposal}[a.cmd](read(a.json_file))
    print(json.dumps(out,ensure_ascii=False,indent=2))
if __name__=='__main__':
    try:main()
    except (ValueError,OSError,KeyError,TypeError,subprocess.SubprocessError) as ex:print('ERROR:',str(ex),file=sys.stderr);sys.exit(2)
