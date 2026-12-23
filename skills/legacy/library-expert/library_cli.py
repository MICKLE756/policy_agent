#!/usr/bin/env python3
"""Shared evidence registry: local historical-data pilot. No network or autonomous approval.
Only trusted host-supplied assets may be registered. Scope checks are not production RBAC.
"""
import argparse,collections,datetime as dt,hashlib,json,math,sqlite3,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
REGISTRY=ROOT/'expert-group'/'group_registry.json'
SCHEMA='library/1.0-candidate'
ASOF='2026-12-02'
INDUSTRY='e-cigarette'
MI=ROOT/'13_MI04_产品服务与供给演进/1_Skill'
LIB=ROOT/'04_Library_共享数据与知识工程'

def dumps(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def h(x):return hashlib.sha256(x).hexdigest()
def put(p,x):Path(p).parent.mkdir(parents=True,exist_ok=True);Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')
def objid(*a):return h(dumps(a).encode())[:28]
def date(s):return dt.date.fromisoformat(s)
SQL='''
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS blobs(hash TEXT PRIMARY KEY,content BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS assets(id TEXT PRIMARY KEY,industry TEXT NOT NULL,region TEXT NOT NULL,kind TEXT NOT NULL,owner TEXT NOT NULL,path TEXT NOT NULL,evidence_family TEXT NOT NULL,authorization TEXT NOT NULL,head TEXT NOT NULL REFERENCES blobs(hash),as_of TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS asset_versions(asset_id TEXT REFERENCES assets(id),hash TEXT REFERENCES blobs(hash),as_of TEXT NOT NULL,PRIMARY KEY(asset_id,hash));
CREATE TABLE IF NOT EXISTS field_definitions(id TEXT PRIMARY KEY,domain TEXT NOT NULL,grain TEXT NOT NULL,owner TEXT NOT NULL,definition TEXT NOT NULL,dict_version TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS source_refs(id TEXT PRIMARY KEY,asset_id TEXT NOT NULL,hash TEXT NOT NULL,locator TEXT NOT NULL,payload TEXT NOT NULL,FOREIGN KEY(asset_id,hash) REFERENCES asset_versions(asset_id,hash));
CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY,asset_id TEXT NOT NULL,hash TEXT NOT NULL,industry TEXT NOT NULL,region TEXT NOT NULL,kind TEXT NOT NULL,local_id TEXT NOT NULL,locator TEXT NOT NULL,payload TEXT NOT NULL,FOREIGN KEY(asset_id,hash) REFERENCES asset_versions(asset_id,hash),UNIQUE(asset_id,hash,kind,local_id));
CREATE TABLE IF NOT EXISTS assertions(id TEXT PRIMARY KEY,record_id TEXT NOT NULL REFERENCES records(id),field TEXT NOT NULL REFERENCES field_definitions(id),value_json TEXT,state TEXT NOT NULL,original_status TEXT NOT NULL,origin TEXT NOT NULL,evidence TEXT NOT NULL,dict_version TEXT NOT NULL,approval TEXT NOT NULL DEFAULT 'candidate_unapproved', UNIQUE(record_id,field,origin));
CREATE TABLE IF NOT EXISTS relation_objects(id TEXT PRIMARY KEY,record_id TEXT REFERENCES records(id),kind TEXT NOT NULL,payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS identity_candidates(id TEXT PRIMARY KEY,a TEXT REFERENCES records(id),b TEXT REFERENCES records(id),payload TEXT NOT NULL,state TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS measures(id TEXT PRIMARY KEY,record_id TEXT REFERENCES records(id),channel TEXT NOT NULL,period TEXT NOT NULL,metric TEXT NOT NULL,value REAL,state TEXT NOT NULL,source_cell TEXT NOT NULL,UNIQUE(record_id,period,metric));
CREATE TABLE IF NOT EXISTS requests(id TEXT PRIMARY KEY,asset_id TEXT NOT NULL,hash TEXT NOT NULL,scope TEXT NOT NULL,payload TEXT NOT NULL,status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS receipts(id TEXT PRIMARY KEY,expert TEXT NOT NULL,scope TEXT NOT NULL,query TEXT NOT NULL,result_hash TEXT NOT NULL,refs TEXT NOT NULL,used_state TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS changes(id TEXT PRIMARY KEY,asset_id TEXT NOT NULL,old_hash TEXT,new_hash TEXT NOT NULL,reason TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS review_queue(id TEXT PRIMARY KEY,receipt_id TEXT REFERENCES receipts(id),asset_id TEXT NOT NULL,old_hash TEXT NOT NULL,new_hash TEXT NOT NULL,state TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS records_scope ON records(industry,region,kind);
CREATE INDEX IF NOT EXISTS assertions_field ON assertions(field,state);
CREATE INDEX IF NOT EXISTS measures_channel_period ON measures(channel,period);
'''

def connect(db,create=False):
    db=Path(db)
    if not create and not db.is_file():raise ValueError('database not found')
    db.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(db);c.row_factory=sqlite3.Row;c.execute('PRAGMA foreign_keys=ON')
    if create:
        c.executescript(SQL);c.execute('INSERT OR IGNORE INTO meta VALUES (?,?)',('schema',SCHEMA));c.commit()
    return c

def register(c,aid,path,industry,region,kind,owner,as_of,family=None,authorization='provided_local_bundle',root=ROOT,run_as_of=ASOF):
    # No arbitrary URL requests. Path is constrained to the explicit trusted local root.
    p=Path(path).resolve();root=Path(root).resolve()
    if not p.is_file() or not p.is_relative_to(root):raise ValueError('asset outside authorized root')
    if not all(str(v).strip() for v in (aid,industry,region,kind,owner,authorization)):raise ValueError('missing asset metadata')
    if date(as_of)>date(run_as_of):raise ValueError('source date after run cutoff')
    b=p.read_bytes();hash_=h(b);family=family or aid
    old=c.execute('SELECT * FROM assets WHERE id=?',(aid,)).fetchone()
    if old and (old['industry'],old['region'],old['kind'],old['evidence_family'],old['authorization'])!=(industry,region,kind,family,authorization):raise ValueError('asset identity/scope cannot silently change')
    if old and old['head']==hash_:return {'id':aid,'hash':hash_,'state':'reused_identical','parsed':False}
    c.execute('INSERT OR IGNORE INTO blobs VALUES (?,?)',(hash_,b))
    if old:
        if date(as_of)<date(old['as_of']):raise ValueError('out of order version')
        c.execute('UPDATE assets SET head=?,path=?,as_of=? WHERE id=?',(hash_,str(p.relative_to(root)),as_of,aid))
    else:c.execute('INSERT INTO assets VALUES (?,?,?,?,?,?,?,?,?,?)',(aid,industry,region,kind,owner,str(p.relative_to(root)),family,authorization,hash_,as_of))
    c.execute('INSERT OR IGNORE INTO asset_versions VALUES (?,?,?)',(aid,hash_,as_of))
    if old:
        c.execute('INSERT OR IGNORE INTO changes VALUES (?,?,?,?,?)',(objid(aid,old['head'],hash_),aid,old['head'],hash_,'source hash changed'))
        for r in c.execute('SELECT * FROM receipts').fetchall():
            if {'asset_id':aid,'hash':old['head']} in json.loads(r['refs']):
                c.execute('INSERT OR IGNORE INTO review_queue VALUES (?,?,?,?,?,?)',(objid(r['id'],aid,hash_),r['id'],aid,old['head'],hash_,'needs_review'))
    return {'id':aid,'hash':hash_,'state':'new_version' if old else 'registered','parsed':False}

def add_record(c,a,kind,local_id,locator,payload,region=None):
    asset=c.execute('SELECT * FROM assets WHERE id=?',(a['id'],)).fetchone()
    if not asset or asset['head']!=a['hash']:raise ValueError('stale input asset')
    rid=objid(a['id'],a['hash'],kind,str(local_id))
    c.execute('INSERT OR IGNORE INTO records VALUES (?,?,?,?,?,?,?,?,?)',(rid,a['id'],a['hash'],asset['industry'],region or asset['region'],kind,str(local_id),locator,dumps(payload)))
    return rid

def add_assertion(c,rid,field,value,state,raw_status,origin,evidence):
    fd=c.execute('SELECT * FROM field_definitions WHERE id=?',(field,)).fetchone()
    if not fd:raise ValueError('unknown label '+field)
    if state not in {'unknown','explicit_no','conditional','observed_archive','conflict','not_applicable','derived_candidate','extracted_candidate'}:raise ValueError('unknown state')
    if state=='unknown' and value not in (None,''):raise ValueError('unknown with asserted value')
    if not evidence.get('locator'):raise ValueError('no evidence location')
    if state not in {'unknown','not_applicable'} and value is None:raise ValueError('missing candidate value')
    # Preserve evidence but never self-approve historical, inferred or AI-extracted values.
    aid=objid(rid,field,origin)
    row=(aid,rid,field,dumps(value),state,raw_status,origin,dumps(evidence),fd['dict_version'],'candidate_unapproved')
    prior=c.execute('SELECT * FROM assertions WHERE id=?',(aid,)).fetchone()
    if prior and tuple(prior)!=row:raise ValueError('existing assertion differs; explicit new evidence/version required')
    c.execute('INSERT OR IGNORE INTO assertions VALUES (?,?,?,?,?,?,?,?,?,?)',row)
    return aid

def normalize_status(s):
    return {'unknown':'unknown','未知':'unknown','explicit_no':'explicit_no','not_applicable':'not_applicable','conflict':'conflict','supported':'observed_archive','来源支持':'observed_archive','confirmed':'observed_archive','规则归纳':'derived_candidate','derived':'derived_candidate','conditional':'conditional','条件性':'conditional','partial':'conditional','历史迁移_局部':'conditional'}[s]

def seed(c,root=ROOT):
    root=Path(root); mi=root/'13_MI04_产品服务与供给演进/1_Skill'; registry=root/'expert-group'/'group_registry.json'
    if not registry.is_file():
        registry=REGISTRY
    if not (mi/'input/review_db.json').is_file() or not registry.is_file():
        raise FileNotFoundError('历史 Library 种子不在本仓库：缺 MI04 输入或 expert-group/group_registry.json')
    reg=read(registry); logs=[]
    def asset(aid,p,region,kind,owner,as_of,family=None):
        a=register(c,aid,p,INDUSTRY,region,kind,owner,as_of,family,root=root);logs.append(a);return a
    a=asset('HIST-STRUCT',mi/'input/review_db.json','GLOBAL_REVIEW','structure_review','A1/MI04',ASOF)
    d=read(mi/'input/review_db.json');di=d['dictionary']
    for f in di['field_definitions']:
        row=(f['id'],f['domain'],f['grain'],f['owner'],dumps(f),di['version'])
        existing=c.execute('SELECT definition,dict_version FROM field_definitions WHERE id=?',(f['id'],)).fetchone()
        if existing and (existing[0],existing[1])!=(row[4],row[5]):raise ValueError('dictionary migration required')
        c.execute('INSERT OR IGNORE INTO field_definitions VALUES (?,?,?,?,?,?)',row)
    rec={}
    # First pass only if version not parsed. Record-level inserts remain idempotent.
    def fresh(a,kind):return not c.execute('SELECT 1 FROM records WHERE asset_id=? AND hash=? AND kind=? LIMIT 1',(a['id'],a['hash'],kind)).fetchone()
    if fresh(a,'research_observation'):
        for i,x in enumerate(d['sources']):c.execute('INSERT OR IGNORE INTO source_refs VALUES (?,?,?,?,?)',(x['id'],a['id'],a['hash'],f'/sources/{i}',dumps(x)))
        for i,x in enumerate(d['records']):rec[x['id']]=add_record(c,a,'research_observation',x['id'],f'/records/{i}',x)
        for i,x in enumerate(d['fields']):
            if not set(x.get('source_ids',[]))<={r['id'] for r in d['sources']}:raise ValueError('unresolved historical source')
            value=x.get('value');state=normalize_status(x['status'])
            if state=='unknown' and value=='':value=None
            add_assertion(c,rec[x['sample']],x['field'],value,state,x['status'],'historical_migration',{'locator':f'/fields/{i}','original':x,'evidence_type':'archived_annotation_not_primary_reread'})
        for typ,items in d['graph'].items():
            for i,x in enumerate(items):
                r=rec.get(x.get('sample'))
                c.execute('INSERT OR IGNORE INTO relation_objects VALUES (?,?,?,?)',(objid(a['hash'],typ,x['id']),r,typ,dumps(x)))
        for x in d['identity_review']:
            rr=x['records'];
            # Pairwise candidate references; preserve full group without collapsing records.
            for z in rr[1:]:
                c.execute('INSERT OR IGNORE INTO identity_candidates VALUES (?,?,?,?,?)',(objid('historical',x['id'],z),rec[rr[0]],rec[z],dumps(x),'unresolved'))
        a['parsed']=True
    else:
        rec={r['local_id']:r['id'] for r in c.execute("SELECT local_id,id FROM records WHERE asset_id=? AND hash=? AND kind='research_observation'",(a['id'],a['hash']))}
    # Import exact historical table, preserving original product/variant ambiguity and secondary-source provenance.
    b=asset('OPEN-SAMPLE',mi/'input/business_sources/open_sample.json','GLOBAL_REVIEW','coded_product_table','MI04', '2026-12-01')
    if fresh(b,'product_table_row'):
        S=read(mi/'input/business_sources/open_sample.json');old={x['id']:x for x in d['records']};prods={}
        for i,x in enumerate(S['products']):
            rid=add_record(c,b,'product_table_row',x['产品ID'],f'/products/{i}',x);prods[x['产品ID']]=rid
            # Only literal values already present in the table. Preserve role and grain as candidates.
            def extract(field,col,value=None):
                raw=x.get(col)
                if raw is None or str(raw).strip() in {'','未知','颜色版本见原页'}:return
                add_assertion(c,rid,field,raw if value is None else value,'extracted_candidate','历史表格明示','table_projection_v1',{'locator':f'/products/{i}/{col}','quote':raw,'evidence_type':'secondary_archive','scope':'historical_model_sample_global_config_unverified','source_url':x.get('主来源'),'caveat':x.get('证据边界')})
            extract('I.01','品牌',{'brand_name':x['品牌']});extract('I.02','型号',{'model_name':x['型号']});extract('I.03','P_地区配置',{'variant_statement':x['P_地区配置']});extract('S.02','S_维护边界');extract('M.01','M_行业类别');extract('M.02','F_功能声明');
            if isinstance(x.get('P_标称容量ml'),(int,float)):extract('P.01','P_标称容量ml',{'kind':'nominal','value':x['P_标称容量ml'],'unit':'mL','version':'unverified'})
            cmf=x.get('CMF','')
            if any(z in cmf for z in ['铝合金','锌合金','不锈钢','玻璃','皮革','金属','PC','PCTG','IML','PU']):extract('DES.04','CMF',{'material_statement':cmf,'surface_roles_unverified':True})
            if '屏显' in (x.get('F_功能声明') or ''):extract('F.04','F_功能声明',{'display_statement':'屏显','absence_not_inferred':True})
            if '状态指示' in (x.get('F_功能声明') or '') or '电量指示' in (x.get('F_功能声明') or ''):extract('F.03','F_功能声明',{'indicator_statement':x['F_功能声明']})
            o=old.get(x['产品ID'])
            if o and str(o['brand']).casefold()==str(x['品牌']).casefold() and str(o['model']).casefold()==str(x['型号']).casefold():
                c.execute('INSERT OR IGNORE INTO identity_candidates VALUES (?,?,?,?,?)',(objid('table-alias',rid,rec[o['id']]),rid,rec[o['id']],dumps({'same_archived_id_and_name':True,'note':'same record family not config/SKU confirmation'}),'conditional_same_archived_identity'))
        for i,x in enumerate(S['voc']):
            rid=add_record(c,b,'voc_coded',x['VOC_ID'],f'/voc/{i}',x)
            for field,col in [('U.03','来源类型'),('U.05','情境'),('U.06','主题'),('U.07','子标签'),('U.08','倾向')]:
                if x.get(col):add_assertion(c,rid,field,x[col],'extracted_candidate','历史VOC编码','table_projection_v1',{'locator':f'/voc/{i}/{col}','quote':x[col],'evidence_type':'coded_summary_not_verbatim','scope':x['地域'],'source_url':x['来源URL']})
        for i,x in enumerate(S['relations']):add_record(c,b,'lineage_candidate',x['关系ID'],f'/relations/{i}',x)
        b['parsed']=True
    # Row-grain sales archive with the original purchase-unit and metric uncertainty.
    for ch,filename in [('ST','st_raw.json'),('FMCG','fmcg_raw.json')]:
        raw=read(mi/'input'/filename);wb=mi/'input'/raw['file'];
        if h(wb.read_bytes())!=raw['sha256']:raise ValueError('raw workbook hash mismatch')
        w=asset(ch+'-WORKBOOK',wb,'US','sales_workbook','MI06','2026-09-30',ch+'-202609')
        s=asset(ch+'-ROWS',mi/'input'/filename,'US','sales_snapshot','MI06','2026-09-30',ch+'-202609')
        if fresh(s,'sales_label_row'):
            rows=raw['rows'];metric='ST原表观测量（表头万个）' if ch=='ST' else 'FMCG原表指标（保留原单位，非确认SKU销量）'
            for i,row in enumerate(rows[2:],3):
                rid=add_record(c,s,'sales_label_row',str(i),f'/rows/{i-1}',{'label':row[0],'row':i,'sheet':raw['sheet'],'workbook_hash':w['hash'],'channel':ch,'grain':'raw_label_not_SKU'})
                for j,v in enumerate(row[1:],2):
                    month=rows[0][j-1];month=('20'+month) if len(month)==5 else month
                    if v is not None and (not isinstance(v,(int,float)) or not math.isfinite(v) or v<0):raise ValueError('invalid measure')
                    c.execute('INSERT OR IGNORE INTO measures VALUES (?,?,?,?,?,?,?,?)',(objid(rid,month,metric),rid,ch,month,metric,v,'observed_raw' if v is not None else 'missing',f'row={i};col={j}'))
            for j,v in enumerate(rows[1][1:],2):
                month=rows[0][j-1];month=('20'+month) if len(month)==5 else month
                calc=c.execute('SELECT SUM(m.value) FROM measures m JOIN records r ON r.id=m.record_id WHERE r.asset_id=? AND r.hash=? AND m.period=?',(s['id'],s['hash'],month)).fetchone()[0]
                if not math.isclose(calc,v,rel_tol=1e-8,abs_tol=1e-6):raise ValueError('source total mismatch')
            s['parsed']=True
    # Source registry + expert state snapshots as opaque evidence-bearing objects; no automatic promotion.
    for name,path in reg['state_paths'].items():
        p=root/path
        if p.is_file():asset('STATE-'+name,p,'US','expert_state',name,'2026-11-21' if name!='MI04' else ASOF,'historical-expert-states')
    asset('INDUSTRY-BASE',root/reg['base_seed']['path'],'US','industry_context','SX','2026-11-21')
    for aid,p in [('SOURCE-REGISTRY','00_总体架构/共享参考/工具/sources.yaml'),('CHANNEL-REGISTRY','00_总体架构/共享参考/工具/channel_catalog.yaml')]:asset(aid,root/p,'US','legacy_registry','Library','2026-11-21')
    v=asset('SOCIAL-CODED',root/'00_总体架构/社媒语料库/us/corpus.jsonl','REGION_UNVERIFIED','coded_corpus','MI01/MI02','2026-11-21')
    if fresh(v,'social_coded_row'):
        for i,l in enumerate((root/'00_总体架构/社媒语料库/us/corpus.jsonl').read_text().splitlines()):
            if not l.strip():continue
            x=json.loads(l);add_record(c,v,'social_coded_row',str(i+1),f'line:{i+1}',x)
        v['parsed']=True
    # Product platform candidate membership and legacy mapping are research outputs, not approved SKUs.
    asset('PLATFORM-CANDIDATES',mi/'input/business_sources/platform_candidates.json','GLOBAL_REVIEW','platform_candidates','MI04',ASOF)
    asset('LABEL-BRIDGE',mi/'run_v36/mapping.json','US','conditional_market_mapping','MI04/MI06',ASOF,'ST-FMCG-derived')
    c.commit();return logs

def snapshot(c,aid):
    r=c.execute('SELECT * FROM assets WHERE id=?',(aid,)).fetchone()
    if not r:raise ValueError('unknown asset')
    b=c.execute('SELECT content FROM blobs WHERE hash=?',(r['head'],)).fetchone()[0]
    if h(b)!=r['head']:raise ValueError('asset hash mismatch')
    return dict(r),b

def retrieve(c,expert,industry,region,kind,field=None,limit=2000,include_context=False,record_only=False):
    if not all(str(x).strip() for x in (expert,industry,region,kind)):raise ValueError('missing scope')
    if not 1<=limit<=50000:raise ValueError('limit out of bounds')
    # Cross-geography records are only available if explicitly selected as context.
    regions=[region]
    if include_context and region=='US':regions+=['GLOBAL_REVIEW','REGION_UNVERIFIED']
    if record_only and field:raise ValueError('record-only and field filters incompatible')
    sql=('SELECT r.* FROM records r JOIN assets s ON s.id=r.asset_id AND s.head=r.hash' if record_only else 'SELECT r.*,a.id AS label_id,a.field,a.value_json,a.state,a.original_status,a.origin,a.evidence,a.approval FROM records r JOIN assets s ON s.id=r.asset_id AND s.head=r.hash LEFT JOIN assertions a ON a.record_id=r.id')+' WHERE r.industry=? AND r.kind=? AND r.region IN ('+','.join('?' for _ in regions)+')'
    args=[industry,kind,*regions]
    if field:sql+=' AND a.field=?';args.append(field)
    sql+=(' ORDER BY r.id LIMIT ?' if record_only else ' ORDER BY r.id,a.field LIMIT ?');args.append(limit+1)
    rr=[dict(r) for r in c.execute(sql,args)];truncated=len(rr)>limit;rr=rr[:limit]
    # Corpus export is deliberately not enabled through general query API.
    if kind=='social_coded_row':raise ValueError('corpus raw text requires separately approved access adapter')
    for r in rr:
        for k in ['payload','value_json','evidence']:
            if r.get(k) is not None:r[k]=json.loads(r[k])
        r['use_scope']='context_only' if r['region']!=region else 'candidate_only'
    refs=sorted({(r['asset_id'],r['hash']) for r in rr});ref_list=[{'asset_id':a,'hash':b} for a,b in refs]
    q={'kind':kind,'field':field,'limit':limit,'include_context':include_context,'record_only':record_only};scope={'industry':industry,'region':region};rh=h(dumps(rr).encode());receipt=objid(expert,scope,q,rh)
    c.execute('INSERT OR IGNORE INTO receipts VALUES (?,?,?,?,?,?,?)',(receipt,expert,dumps(scope),dumps(q),rh,dumps(ref_list),'query_returned_not_analysis'));c.commit()
    return {'receipt_id':receipt,'expert':expert,'scope':scope,'query':q,'refs':ref_list,'result_hash':rh,'truncated':truncated,'rows':rr}

def consume(c,receipt,claim_ids):
    if not claim_ids or any(not x for x in claim_ids):raise ValueError('usage needs claim IDs')
    r=c.execute('SELECT * FROM receipts WHERE id=?',(receipt,)).fetchone()
    if not r:raise ValueError('receipt missing')
    for x in json.loads(r['refs']):
        if c.execute('SELECT head FROM assets WHERE id=?',(x['asset_id'],)).fetchone()[0]!=x['hash']:raise ValueError('stale evidence; reread')
    c.execute('UPDATE receipts SET used_state=? WHERE id=?',(dumps({'state':'used_in_local_research','claim_ids':claim_ids}),receipt));c.commit()

def _receipt(c,expert,scope,query,result,refs):
    rh=h(dumps(result).encode());rid=objid(expert,scope,query,rh)
    c.execute('INSERT OR IGNORE INTO receipts VALUES (?,?,?,?,?,?,?)',(rid,expert,dumps(scope),dumps(query),rh,dumps(refs),'query_returned_not_analysis'));c.commit()
    return {'receipt_id':rid,'expert':expert,'scope':scope,'query':query,'result_hash':rh,'refs':refs,'result':result}

def asset_query(c,expert,industry,region,aid,include_context=False):
    a,b=snapshot(c,aid)
    if a['industry']!=industry or (a['region']!=region and not(include_context and region=='US' and a['region']=='GLOBAL_REVIEW')):raise ValueError('scope mismatch')
    if a['kind'] not in {'expert_state','industry_context','platform_candidates','conditional_market_mapping','legacy_registry'}:raise ValueError('use typed record query or approved adapter')
    try:result=json.loads(b)
    except (ValueError,UnicodeDecodeError):result=b.decode('utf-8')
    return _receipt(c,expert,{'industry':industry,'region':region},{'asset':aid,'context_only':a['region']!=region},result,[{'asset_id':aid,'hash':a['head']}])

def measure_query(c,expert,industry,region,channel,start,end,label=None):
    if start>end or len(start)!=7 or len(end)!=7:raise ValueError('invalid period')
    sql="SELECT m.period, m.metric, SUM(m.value) AS total, COUNT(*) AS rows, SUM(CASE WHEN m.state='missing' THEN 1 ELSE 0 END) AS missing FROM measures m JOIN records r ON m.record_id=r.id JOIN assets a ON a.id=r.asset_id AND a.head=r.hash WHERE r.industry=? AND r.region=? AND m.channel=? AND m.period BETWEEN ? AND ?"
    args=[industry,region,channel,start,end]
    if label is not None:sql+=" AND json_extract(r.payload,'$.label')=?";args.append(label)
    rows=[dict(x) for x in c.execute(sql+' GROUP BY m.period,m.metric ORDER BY m.period',args)]
    refs=[{'asset_id':x[0],'hash':x[1]} for x in c.execute('SELECT DISTINCT r.asset_id,r.hash FROM records r JOIN measures m ON m.record_id=r.id JOIN assets a ON a.id=r.asset_id AND a.head=r.hash WHERE r.industry=? AND r.region=? AND m.channel=? AND m.period BETWEEN ? AND ? ORDER BY r.asset_id',args[:5])]
    # No missing row imputation. No aggregation across channels or incomparable metrics.
    return _receipt(c,expert,{'industry':industry,'region':region},{'channel':channel,'start':start,'end':end,'label':label,'metric_scope':'source_raw_metric'},rows,refs)

def parse_source(c,aid,format_,pointer=''):
    a,b=snapshot(c,aid);ref={'id':aid,'hash':a['head']}
    if a['kind'] in {'sales_workbook','coded_corpus','sales_snapshot','structure_review','coded_product_table','expert_state'}:raise ValueError('use existing approved type adapter, not generic parser')
    old=c.execute("SELECT id FROM records WHERE asset_id=? AND hash=? AND kind='extraction_source' ORDER BY local_id",(aid,a['head'])).fetchall()
    if old:return {'record_ids':[x[0] for x in old],'state':'reused_parsed_version'}
    def node(obj,path):
        for k in path.strip('/').split('/') if path else []:
            obj=obj[int(k)] if isinstance(obj,list) else obj[k.replace('~1','/').replace('~0','~')]
        return obj
    if format_=='json':
        obj=node(json.loads(b),pointer);items=[(str(i),pointer+'/'+str(i),x) for i,x in enumerate(obj)] if isinstance(obj,list) else [('0',pointer or '/',obj)]
    elif format_=='jsonl':items=[(str(i),f'line:{i}',json.loads(line)) for i,line in enumerate(b.decode('utf-8').splitlines(),1) if line.strip()]
    elif format_=='text':
        # Whole source bounded; callers export referenced PDF/image passages with source metadata separately.
        text=b.decode('utf-8');items=[('0','text:0-end',{'text':text})]
    else:raise ValueError('unsupported source format')
    out=[]
    if any(not isinstance(x,dict) for _,_,x in items):raise ValueError('each extraction source must be an object')
    for i,loc,x in items:
        out.append(add_record(c,ref,'extraction_source',i,loc,x))
    c.commit();return {'record_ids':out,'state':'parsed','source_hash':a['head']}

def prepare_extract(c,aid,record_id,fields):
    a,b=snapshot(c,aid);r=c.execute('SELECT * FROM records WHERE id=? AND asset_id=? AND hash=?',(record_id,aid,a['head'])).fetchone()
    if not r:raise ValueError('record/version mismatch')
    defs=[]
    for f in sorted(set(fields)):
        d=c.execute('SELECT definition FROM field_definitions WHERE id=?',(f,)).fetchone()
        if not d:raise ValueError('unknown field')
        defs.append(json.loads(d[0]))
    if not defs:raise ValueError('no applicable fields')
    # Text/visual model adapter is host-provided; evidence here is exact archived row content.
    req={'asset_id':aid,'hash':a['head'],'record_id':record_id,'scope':{'industry':r['industry'],'region':r['region']},'locator':r['locator'],'source_record':json.loads(r['payload']),'fields':defs,'rules':['return candidate values with exact source column and quote; do not infer absence, actual performance, approved status or missing fields','record grain/scope must be retained']}
    req['id']=objid(req);c.execute('INSERT OR IGNORE INTO requests VALUES (?,?,?,?,?,?)',(req['id'],aid,a['head'],dumps(req['scope']),dumps(req),'needs_host_review'));c.commit();return req

def commit_extract(c,request_id,candidates):
    x=c.execute('SELECT * FROM requests WHERE id=?',(request_id,)).fetchone()
    if not x:raise ValueError('no extraction request')
    req=json.loads(x['payload']);a,b=snapshot(c,x['asset_id'])
    if a['head']!=x['hash']:raise ValueError('stale extraction request')
    seen=set();allowed={f['id'] for f in req['fields']};out=[];staged=[]
    for z in candidates:
        f=z.get('field');col=z.get('column');quote=z.get('quote');value=z.get('value')
        if f not in allowed or f in seen or col not in req['source_record'] or quote in (None,'','未知'):raise ValueError('untraceable or duplicate extraction')
        raw=req['source_record'][col]
        if quote!=raw and not (isinstance(raw,str) and isinstance(quote,str) and quote in raw):raise ValueError('quote absent from source')
        if value!=quote and not z.get('transformation'):raise ValueError('normalized value needs transformation note')
        if z.get('approved') or z.get('state') not in (None,'extracted_candidate') or value in (None,''):raise ValueError('no self-approved or missing assertion')
        seen.add(f);staged.append((f,value,{'locator':req['locator']+'/'+str(col),'quote':quote,'request_id':request_id,'grain_review':'pending_domain_review','transformation':z.get('transformation','literal_copy')}))
    if not staged:raise ValueError('no extracted assertions')
    with c:
        for f,value,evidence in staged:
            out.append(add_assertion(c,req['record_id'],f,value,'extracted_candidate','host_extracted_candidate','host_request:'+request_id,evidence))
        c.execute('UPDATE requests SET status=? WHERE id=?',('candidate_committed',request_id))
    return out

def status(c):
    counts={t:c.execute('SELECT COUNT(*) FROM '+t).fetchone()[0] for t in ['assets','asset_versions','blobs','field_definitions','source_refs','records','assertions','relation_objects','identity_candidates','measures','requests','receipts','changes','review_queue']}
    return {'schema':SCHEMA,'counts':counts,'record_kinds':dict(c.execute('SELECT kind,count(*) FROM records GROUP BY kind').fetchall()),'assertion_states':dict(c.execute('SELECT state,count(*) FROM assertions GROUP BY state').fetchall()),'assertion_origins':dict(c.execute('SELECT origin,count(*) FROM assertions GROUP BY origin').fetchall()),'domain_counts':dict(c.execute('SELECT f.domain,count(*) FROM assertions a JOIN field_definitions f ON f.id=a.field GROUP BY f.domain').fetchall()),'approval_counts':dict(c.execute('SELECT approval,count(*) FROM assertions GROUP BY approval').fetchall()),'measure_counts':dict(c.execute('SELECT channel,count(*) FROM measures GROUP BY channel').fetchall()),'integrity':c.execute('PRAGMA integrity_check').fetchone()[0],'foreign_key_issues':len(c.execute('PRAGMA foreign_key_check').fetchall())}

def cli():
    p=argparse.ArgumentParser();p.add_argument('--db',type=Path,required=True);s=p.add_subparsers(dest='cmd',required=True)
    s.add_parser('seed');s.add_parser('status');q=s.add_parser('query');q.add_argument('--expert',required=True);q.add_argument('--industry',required=True);q.add_argument('--region',required=True);q.add_argument('--kind',required=True);q.add_argument('--field');q.add_argument('--limit',type=int,default=2000);q.add_argument('--include-context',action='store_true');q.add_argument('--out',type=Path);q.add_argument('--record-only',action='store_true')
    r=s.add_parser('register');r.add_argument('--id',required=True);r.add_argument('--path',type=Path,required=True);r.add_argument('--root',type=Path,required=True);r.add_argument('--industry',required=True);r.add_argument('--region',required=True);r.add_argument('--kind',required=True);r.add_argument('--owner',required=True);r.add_argument('--as-of',required=True);r.add_argument('--authorization',required=True);r.add_argument('--run-as-of',default=ASOF)
    a=s.add_parser('parse');a.add_argument('--asset',required=True);a.add_argument('--format',choices=['json','jsonl','text'],required=True);a.add_argument('--pointer',default='')
    a=s.add_parser('measure');a.add_argument('--expert',required=True);a.add_argument('--industry',required=True);a.add_argument('--region',required=True);a.add_argument('--channel',required=True);a.add_argument('--start',required=True);a.add_argument('--end',required=True);a.add_argument('--label')
    a=s.add_parser('consume');a.add_argument('--receipt',required=True);a.add_argument('--claims',nargs='+',required=True)
    a=s.add_parser('prepare-extract');a.add_argument('--asset',required=True);a.add_argument('--record',required=True);a.add_argument('--fields',nargs='+',required=True)
    a=s.add_parser('commit-extract');a.add_argument('--request',required=True);a.add_argument('--candidate',type=Path,required=True)
    a=p.parse_args();c=connect(a.db,a.cmd in ('seed','register'))
    if a.cmd=='seed':out={'assets':seed(c),'status':status(c)}
    elif a.cmd=='status':out=status(c)
    elif a.cmd=='query':out=retrieve(c,a.expert,a.industry,a.region,a.kind,a.field,a.limit,a.include_context,a.record_only);put(a.out,out) if a.out else None
    elif a.cmd=='register':out=register(c,a.id,a.path,a.industry,a.region,a.kind,a.owner,a.as_of,authorization=a.authorization,root=a.root,run_as_of=a.run_as_of);c.commit()
    elif a.cmd=='parse':out=parse_source(c,a.asset,a.format,a.pointer)
    elif a.cmd=='measure':out=measure_query(c,a.expert,a.industry,a.region,a.channel,a.start,a.end,a.label)
    elif a.cmd=='consume':consume(c,a.receipt,a.claims);out={'state':'recorded', 'receipt':a.receipt}
    elif a.cmd=='prepare-extract':out=prepare_extract(c,a.asset,a.record,a.fields)
    else:out=commit_extract(c,a.request,read(a.candidate))
    print(json.dumps(out,ensure_ascii=False,indent=2))
if __name__=='__main__':cli()
