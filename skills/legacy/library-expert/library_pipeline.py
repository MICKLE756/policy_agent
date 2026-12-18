#!/usr/bin/env python3
"""Source-driven Library v1.2: local, explicit, evidence-bound candidate processing.
No implicit web fetch, no model invocation, no semantic/production approval. Old APIs remain legacy.
"""
import argparse, collections, datetime as dt, json, math, re, sqlite3
from pathlib import Path
import library_cli as l
import library_service as s
HERE=Path(__file__).resolve().parent
PROFILES=l.read(HERE/'source_profiles_v12.json')
VERSION='library-pipeline/1.2-candidate'
SQL='''
CREATE TABLE IF NOT EXISTS lp_sources(asset_id TEXT NOT NULL,hash TEXT NOT NULL,profile TEXT NOT NULL,metadata TEXT NOT NULL,PRIMARY KEY(asset_id,hash),FOREIGN KEY(asset_id,hash) REFERENCES asset_versions(asset_id,hash));
CREATE TABLE IF NOT EXISTS lp_aliases(id TEXT PRIMARY KEY,canonical_asset TEXT NOT NULL,hash TEXT NOT NULL,metadata TEXT NOT NULL,FOREIGN KEY(canonical_asset,hash) REFERENCES asset_versions(asset_id,hash));
CREATE TABLE IF NOT EXISTS lp_packets(id TEXT PRIMARY KEY,record_id TEXT NOT NULL REFERENCES records(id),payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS lp_decisions(packet_id TEXT REFERENCES lp_packets(id),field TEXT REFERENCES field_definitions(id),payload TEXT NOT NULL,PRIMARY KEY(packet_id,field));
'''
def init(c):
    s.init(c);c.executescript(SQL);c.commit();return c

def asset_meta(c,asset):
    a,_=l.snapshot(c,asset);r=c.execute('SELECT profile,metadata FROM lp_sources WHERE asset_id=? AND hash=?',(asset,a['head'])).fetchone()
    return a,(dict(r) if r else None)

def source_profile(c,r):
    a,m=asset_meta(c,r['asset_id']);kind=r['kind']
    if m:
        p=m['profile'];meta=json.loads(m['metadata'])
    else:
        p={'product_table_row':'coded_product_table','voc_coded':'coded_voc','research_observation':'structure_review','sales_label_row':'sales_snapshot'}.get(kind)
        if not p:raise ValueError('explicit source profile required; unregistered type cannot be assumed primary')
        meta={'capture_method':'historical_archive','source_url':None,'document_date':a['as_of'],'retrieved_at':None}
    pr=PROFILES['profiles'][p]
    raw=json.loads(r['payload'])
    if raw.get('record_type')=='fda_appendix_a' and (r['industry'],r['region'])!=('e-cigarette','US'):raise ValueError('FDA capture scope mismatch')
    if raw.get('record_type')=='cpsc_recall_notice' and (r['industry'],r['region'])!=('home-coffee-machines','US'):raise ValueError('CPSC capture scope mismatch')
    if kind not in pr['kinds']:raise ValueError('record grain incompatible with declared source profile')
    return a,p,pr,meta

def intake(c,m,root):
    """Host-authorized local bytes or explicit source captures. Never treat capture hash as original hash."""
    req=('id','path','industry','region','profile','format','owner','document_date','retrieved_at','authorization','evidence_family','capture_method')
    if any(not m.get(k) for k in req):raise ValueError('source manifest incomplete')
    if m['profile'] not in PROFILES['profiles']:raise ValueError('unknown source profile')
    if m['profile'] in {'sales_snapshot','coded_product_table','coded_voc','structure_review'}:raise ValueError('use existing approved grain-specific adapter for archive/sales')
    d=c.execute("SELECT value FROM meta WHERE key='dictionary_scope'").fetchone()
    if not d or d[0]!=m['industry']:raise ValueError('dictionary scope mismatch')
    for k in ['document_date','retrieved_at']:
        dt.date.fromisoformat(m[k])
    if not m['document_date']<=m['retrieved_at']<=l.ASOF:raise ValueError('invalid source dates')
    root=Path(root).resolve();p=(root/m['path']).resolve()
    if not p.is_relative_to(root) or not p.is_file():raise ValueError('source not within authorized root')
    if p.stat().st_size>20_000_000:raise ValueError('intake size budget exceeded')
    digest=l.h(p.read_bytes())
    if m.get('sha256') and m['sha256']!=digest:raise ValueError('manifest checksum mismatch')
    if m['capture_method'] not in {'original_local_bytes','host_web_excerpt','host_pdf_table_capture','host_structured_export'}:raise ValueError('unknown capture method')
    if m['capture_method']!='original_local_bytes' and not m.get('source_url'):raise ValueError('capture requires source URL')
    # For the same scoped, same-source content we reuse the canonical parsed records; keep alias lineage.
    old=c.execute('SELECT * FROM assets WHERE id=?',(m['id'],)).fetchone()
    if old:
        am=c.execute('SELECT profile,metadata FROM lp_sources WHERE asset_id=? AND hash=?',(m['id'],old['head'])).fetchone()
        if am and (am['profile']!=m['profile'] or json.loads(am['metadata']).get('capture_method')!=m['capture_method']):raise ValueError('source profile/capture kind changed; use new ID')
    match=c.execute('''SELECT a.id FROM assets a JOIN lp_sources x ON x.asset_id=a.id AND x.hash=a.head
    WHERE a.head=? AND a.industry=? AND a.region=? AND a.evidence_family=? AND a.authorization=? AND a.as_of=? AND x.profile=? AND a.id<>? AND json_extract(x.metadata,'$.capture_method')=? AND coalesce(json_extract(x.metadata,'$.source_url'),'')=? AND json_extract(x.metadata,'$.format')=? AND coalesce(json_extract(x.metadata,'$.pointer'),'')=? ORDER BY a.id LIMIT 1''',
    (digest,m['industry'],m['region'],m['evidence_family'],m['authorization'],m['document_date'],m['profile'],m['id'],m['capture_method'],m.get('source_url',''),m['format'],m.get('pointer',''))).fetchone()
    if match and not old:
        records=[x[0] for x in c.execute('SELECT id FROM records WHERE asset_id=? AND hash=? ORDER BY local_id',(match[0],digest))]
        if records:
            with c:c.execute('INSERT OR IGNORE INTO lp_aliases VALUES (?,?,?,?)',(l.objid(m['id'],match[0],digest),match[0],digest,l.dumps(m)))
            return {'state':'reused_same_source_content','asset_id':match[0],'hash':digest,'record_ids':records,'alias':m['id']}
    # Prevent parser cache collisions across pointer/format changes.
    if old and old['head']==digest and am:
        prior=json.loads(am['metadata'])
        if any(prior.get(k,'')!=m.get(k,'') for k in ('format','pointer','source_url','document_date')):raise ValueError('same bytes with changed parsing/source metadata require explicit version/ID')
    a=l.register(c,m['id'],p,m['industry'],m['region'],m['profile'],m['owner'],m['document_date'],m['evidence_family'],m['authorization'],root=root);c.commit()
    with c:c.execute('INSERT OR IGNORE INTO lp_sources VALUES (?,?,?,?)',(a['id'],a['hash'],m['profile'],l.dumps(m)))
    if m['format'] in ('json','jsonl','text'):res=l.parse_source(c,a['id'],m['format'],m.get('pointer',''))
    elif m['format'] in ('html','csv','pdf','image'):res=s.parse(c,a['id'],m['format'])
    else:raise ValueError('unsupported format')
    return {'state':a['state'],'asset_id':a['id'],'hash':a['hash'],'record_ids':res['record_ids'],'parse_reused':res.get('reused',False) or res.get('state')=='reused_parsed_version','capture_method':m['capture_method']}

def present(c,rid,field,ver):
    return [dict(x) for x in c.execute('SELECT id,state,approval,value_json FROM assertions WHERE record_id=? AND field=? AND dict_version=? AND state NOT IN (\'unknown\',\'not_applicable\')',(rid,field,ver))]

def literal(field,column,quote,value=None,kind='literal_source_value',note=None):
    return {'field':field,'column':column,'quote':quote,'value':quote if value is None else value,'claim_kind':kind,'transformation':note or '原字段明示值；不推断缺失、真实效果或跨配置适用。','outcome':'candidate'}

def project_rules(p,raw):
    """Narrow explicit projections. No free text inference, no parameter fabrication.
    Profile rules may be extended with reviewed adapters; generic semantic fields go to host.
    """
    out={}
    def put(field,col,val=None,kind='literal_source_value',note=None):
        if col in raw and raw[col] not in (None,'','未知','未确认','冲突'):
            out[field]=literal(field,col,raw[col],val,kind,note)
    if p=='coded_product_table':
        put('I.09','试验角色',kind='research_sample_role')
        put('S.01','S_储液与主机',kind='archived_structure_statement',note='仅保存原研究表的结构描述，非A1正式拓扑匹配。')
        if raw.get('S_电池更换') in ('内置','可换电池'):put('S.19','S_电池更换',kind='archived_structure_statement')
        if raw.get('F_功能声明') and ('防误触声明' in raw['F_功能声明'] or '缺液提示' in raw['F_功能声明']):
            q='防误触声明' if '防误触声明' in raw['F_功能声明'] else '缺液提示与停止输出（厂商声明）'
            if q in raw['F_功能声明']:out['F.07']=literal('F.07','F_功能声明',q,{'statement':q,'verification':'unverified'},'manufacturer_statement','二级历史表的保护功能声明，不等于实测。')
        if '液位可视' in (raw.get('F_功能声明') or ''):out['S.05']=literal('S.05','F_功能声明','液位可视',{'statement':'液位可视','method':'unknown'},'archived_structure_statement','仅记录可视性声明；不推断自由液、透明材料或显示方式。')
    elif p=='coded_voc':
        if raw.get('产品ID') and raw.get('对象粒度'):put('U.02','产品ID',{'archived_product_ref':raw['产品ID'],'grain':raw['对象粒度'],'configuration_confirmed':False,'region_statement':raw.get('地域')},'coded_voc_association','仅记录原编码的关联对象；不确认具体配置或地域。')
    elif p=='regulatory_document':
        # Explicit regulator table capture: keep the decision identity separate from GTIN/SKU.
        if raw.get('record_type')=='fda_appendix_a':
            put('I.01','applicant',{'applicant':raw['applicant']},'regulatory_table_observation')
            put('I.02','model',{'official_regulatory_name':raw['model']},'regulatory_table_observation')
            put('I.03','configuration',{'region':'US','regulatory_product_id':raw['configuration'],'not_sales_sku':True},'regulatory_table_observation')
            put('I.04','package_quantity',{'declared_package_quantity':raw['package_quantity'],'not_sales_sku':True},'regulatory_table_observation')
            put('I.05','subcategory',kind='regulatory_table_observation')
            if raw.get('decision')=='MARKETING GRANTED ORDERS' and raw.get('order_date') and raw.get('publication_date') and raw.get('configuration'):
                put('R.04','decision',{'event':'marketing_granted_order','order_date':raw['order_date'],'publication_date':raw['publication_date'],'regulatory_product_id':raw['configuration'],'jurisdiction':'US','not_fda_approval':True,'current_status_requires_check':True},'regulatory_order_candidate','命令第1页与附录A该行同时核对，公告日期单列；仅记录该日期命令，不推断当前全面合规。')
            if raw.get('liquid_volume_ml') is not None:
                v=raw['liquid_volume_ml']
                if isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and v>=0:
                    put('P.01','liquid_volume_ml',{'kind':'regulatory_table_value','value':v,'unit':'mL','volume_basis':'as_listed_not_inferred_pack_total'},'regulatory_table_observation','保留表内容量值，不由包件数量推算容量；主机0不是未知。')
        elif raw.get('record_type')=='cpsc_recall_notice':
            # Independent, explicitly scoped appliance dictionary (not e-cigarette tags).
            for f,col in [('I.brand','brand'),('I.model','model'),('I.config','configuration'),('R.recall_id','recall_id'),('R.date','recall_date'),('R.remedy','remedy'),('T.hazard','hazard_summary'),('P.tank','tank_statement'),('T.reports','incident_reports'),('T.injuries','injury_reports'),('R.units','units_approx')]:
                put(f,col,kind='regulatory_notice_observation',note='CPSC公告字段或其明确摘要；数量保持原始下限/约数，不能计算故障率。')
    return out

def plan(c,rid):
    r=s.scoped_record(c,rid);a,p,pr,meta=source_profile(c,r);raw=json.loads(r['payload']);proposals=project_rules(p,raw);fields=[]
    defs=[dict(x) for x in c.execute('SELECT * FROM field_definitions ORDER BY id')]
    # include dictionary definitions hash, source profile and exact source version, not old assertions in packet identity.
    packet_id=l.objid(VERSION,rid,r['hash'],l.h(l.dumps(defs).encode()),l.h(l.dumps(PROFILES).encode()))
    for f in defs:
        key=f['id'];exist=present(c,rid,key,f['dict_version'])
        if f['domain']=='E':action='governance_metadata'
        elif f['domain'] not in pr['domains'] or (key in PROFILES.get('field_source_limits',{}) and p not in PROFILES['field_source_limits'][key]):action='not_supported_by_source'
        elif exist:
            values={l.dumps((x['state']=='explicit_no',json.loads(x['value_json']))) for x in exist if x['state'] in s.GOOD}
            action='already_present' if len(values)==1 and all(x['state'] in s.GOOD for x in exist) else 'existing_unresolved_review_required'
        elif key in proposals:action='literal_projection'
        elif p=='product_image':action='vision_review_required'
        elif f['domain'] in pr['specialist_domains'] or key in PROFILES['always_specialist']:action='specialist_review_required'
        else:action='host_extraction_required'
        fields.append({'field':key,'domain':f['domain'],'owner':f['owner'],'grain':f['grain'],'definition':json.loads(f['definition']),'action':action,'existing_ids':[x['id'] for x in exist],'proposal':proposals.get(key) if action=='literal_projection' else None})
    data={'id':packet_id,'record_id':rid,'asset_id':a['id'],'source_hash':a['head'],'source_profile':p,'source_role':pr['role'],'scope':{'industry':r['industry'],'region':r['region']},'source_meta':meta,'locator':r['locator'],'fields':fields,'source_record':raw,'guard':'source coverage is not product coverage; no unknown->absent; no auto approval'}
    with c:c.execute('INSERT OR IGNORE INTO lp_packets VALUES (?,?,?)',(packet_id,rid,l.dumps(data)))
    return data

def validate(c,packet,z):
    f=next((x for x in packet['fields'] if x['field']==z.get('field')),None)
    if not f:raise ValueError('unknown field in packet')
    if z.get('approved') or z.get('approval')=='approved':raise ValueError('self approval forbidden')
    rid=packet['record_id'];r=s.scoped_record(c,rid);a,p,pr,meta=source_profile(c,r)
    if r['hash']!=packet['source_hash'] or p!=packet['source_profile']:raise ValueError('stale source/profile packet')
    fd=c.execute('SELECT * FROM field_definitions WHERE id=?',(z['field'],)).fetchone()
    defs=[dict(x) for x in c.execute('SELECT * FROM field_definitions ORDER BY id')]
    if l.objid(VERSION,rid,r['hash'],l.h(l.dumps(defs).encode()),l.h(l.dumps(PROFILES).encode()))!=packet['id']:raise ValueError('dictionary/profile version changed')
    if f['action'] not in {'literal_projection','host_extraction_required','specialist_review_required','vision_review_required'}:raise ValueError('source/field not eligible; do not overwrite existing evidence')
    if z.get('outcome')=='source_insufficient':
        if not z.get('reason') or not z.get('attempts'):raise ValueError('insufficient needs attempts and reason')
        return None
    if z.get('outcome')!='candidate':raise ValueError('only candidate or source_insufficient accepted')
    if f['action']=='vision_review_required':raise ValueError('image metadata cannot provide visual semantic evidence; require external image review adapter')
    col=z.get('column');q=z.get('quote');v=z.get('value');raw=json.loads(r['payload']);k=z.get('claim_kind')
    if col not in raw or q is None or q=='' or q=='未知' or v is None or v=='' or (q!=raw[col] and not (isinstance(raw[col],str) and isinstance(q,str) and q in raw[col])):raise ValueError('untraceable candidate quote/value')
    if not k or not z.get('transformation'):raise ValueError('candidate evidence nature and transformation required')
    if f['action']=='literal_projection' and z!=f['proposal']:raise ValueError('literal projection must match typed adapter output')
    if f['action']=='specialist_review_required' and not z.get('review_owner')==f['owner']:raise ValueError('specialist review owner required')
    if z['field']=='R.04' and (p!='regulatory_document' or f['action']!='literal_projection'):raise ValueError('R.04 only through typed regulatory adapter in this candidate')
    if z['field']=='P.01':
        if not isinstance(v,dict) or v.get('unit')!='mL' or not isinstance(v.get('value'),(float,int)) or isinstance(v.get('value'),bool) or not math.isfinite(v['value']) or v['value']<0:raise ValueError('invalid typed capacity')
    # Explicit state unknown != false. Host candidate meaning still requires specialist validation.
    loc=r['locator']+'/'+str(col)
    if meta.get('capture_method') in ('host_pdf_table_capture','host_web_excerpt','host_structured_export'):
        if not raw.get('source_locator'):raise ValueError('capture requires original document locator')
        loc=raw['source_locator']+' / '+str(col)+' (capture '+loc+')'
    ev={'locator':loc,'quote':q,'transformation':z['transformation'],'source_profile':p,'claim_kind':k,'source_role':pr['role'],'capture_method':meta.get('capture_method'),'source_url':meta.get('source_url'),'source_record_id':rid,'capture_quote_is_original_verbatim':False if meta.get('capture_method') in ('host_pdf_table_capture','host_web_excerpt','host_structured_export') else None,'dict_version':fd['dict_version'],'review_owner':f['owner'],'approval_required':True}
    return ev

def commit(c,packet_id,items):
    p=c.execute('SELECT payload FROM lp_packets WHERE id=?',(packet_id,)).fetchone()
    if not p:raise ValueError('unknown extraction packet')
    packet=json.loads(p[0]);out=[];seen=set()
    if not items:raise ValueError('no items')
    with c:
        for z in items:
            f=z.get('field')
            if f in seen:raise ValueError('duplicate field in commit')
            seen.add(f)
            # Idempotent immutable receipt; if source stale, even replay refuses.
            s.scoped_record(c,packet['record_id'])
            old=c.execute('SELECT payload FROM lp_decisions WHERE packet_id=? AND field=?',(packet_id,f)).fetchone()
            if old:
                old=json.loads(old[0])
                if old['submitted']!=z:raise ValueError('different decision; new source or explicit review required')
                out.append({**old['result'],'reused':True});continue
            ev=validate(c,packet,z)
            if ev is None:res={'field':f,'status':'source_insufficient','reason':z['reason']}
            else:
                ver=c.execute('SELECT dict_version FROM field_definitions WHERE id=?',(f,)).fetchone()[0]
                if present(c,packet['record_id'],f,ver):raise ValueError('concurrent/existing evidence requires replan; no silent overwrite')
                aid=l.add_assertion(c,packet['record_id'],f,z['value'],'extracted_candidate','source_pipeline_candidate','pipeline:'+packet_id,ev)
                res={'field':f,'status':'candidate_written','assertion_id':aid,'claim_kind':z['claim_kind']}
            c.execute('INSERT INTO lp_decisions VALUES (?,?,?)',(packet_id,f,l.dumps({'submitted':z,'result':res})));out.append(res)
    # Push local outbox for all existing requests bound to this source record.
    linked=[x[0] for x in c.execute('SELECT DISTINCT q.id FROM svc_tickets q JOIN svc_bindings b ON b.target_id=q.target_id WHERE b.record_id=?',(packet['record_id'],))]
    for tid in linked:s.result(c,tid)
    return out

def process(c,rid):
    p=plan(c,rid);items=[f['proposal'] for f in p['fields'] if f['action']=='literal_projection']
    # The packet may already have committed some fields; never rebuild a prior immutable packet.
    res=commit(c,p['id'],items) if items else []
    after=plan(c,rid)
    return {'packet_id':p['id'],'record_id':rid,'profile':p['source_profile'],'planned':dict(collections.Counter(f['action'] for f in p['fields'])),'new':res,'remaining':dict(collections.Counter(f['action'] for f in after['fields']))}

def gap_batch(c,items):
    """Small-brain explicit scoped field gaps -> same request service. No broad guessed identity."""
    out=[]
    for x in items:
        try:
            if not x.get('gap_id') or not x.get('dimension') or not x.get('reason') or not x.get('fields'):raise ValueError('structured gap incomplete')
            if x.get('gap_type')!='missing_information':raise ValueError('analysis/semantic gaps belong to responsible expert')
            if not (x.get('record_id') or x.get('identity')):raise ValueError('specific evidence object/config identity required')
            p={k:x[k] for k in ('expert','industry','region','record_id','identity','fields','cutoff','min_as_of','quality','priority') if k in x};p['purpose']=x['dimension']+': '+x['reason'];p['request_key']='cerebellum:'+x['gap_id']+':'+l.objid(p)
            r=s.submit(c,p);out.append({'gap_id':x['gap_id'],'state':r['status'],'ticket_id':r['ticket_id'],'ready_fields':r['ready_fields'],'total_fields':r['total_fields']})
        except (ValueError,KeyError) as e:out.append({'gap_id':x.get('gap_id'),'state':'rejected','reason':str(e)})
    return out

def enrich_dispatch(c,industry,region,worker):
    j=s.dispatch(c,industry,region,worker)
    if j['state']!='leased':return j
    # Per task route is derived from dictionary + profile, not guessed from source name.
    for t in j['tasks']:
        f=t['field'];domain=f['domain'];t['eligible_source_profiles']=[p for p,v in PROFILES['profiles'].items() if domain in v['domains'] and (f['id'] not in PROFILES.get('field_source_limits',{}) or p in PROFILES['field_source_limits'][f['id']])]
        t['source_strategy']='查已绑定来源；再查同范围资产及准确身份；不足则请求授权原始来源；不得用同名或全球资料替代地区版本。'
    j['pipeline_entry']='plan / process / commit; use existing service.complete for leased outcomes with validated evidence; after new source bind call pump; host required for external acquisition and semantic review'
    return j

def cli():
    ap=argparse.ArgumentParser();ap.add_argument('--db',required=True,type=Path);ap.add_argument('--out',type=Path);sp=ap.add_subparsers(dest='cmd',required=True)
    a=sp.add_parser('intake');a.add_argument('--manifest',required=True,type=Path);a.add_argument('--root',required=True,type=Path)
    for name in ('plan','process'):
        a=sp.add_parser(name);a.add_argument('--record',required=True)
    for name in ('commit','gaps'):
        a=sp.add_parser(name);a.add_argument('--input',required=True,type=Path)
    a=sp.add_parser('dispatch');a.add_argument('--industry',required=True);a.add_argument('--region',required=True);a.add_argument('--worker',required=True)
    a=ap.parse_args();c=init(l.connect(a.db));
    if a.cmd=='intake':res=intake(c,l.read(a.manifest),a.root)
    elif a.cmd=='plan':res=plan(c,a.record)
    elif a.cmd=='process':res=process(c,a.record)
    elif a.cmd=='commit':q=l.read(a.input);res=commit(c,q['packet_id'],q['items'])
    elif a.cmd=='gaps':res=gap_batch(c,l.read(a.input))
    else:res=enrich_dispatch(c,a.industry,a.region,a.worker)
    if a.out:l.put(a.out,res)
    print(json.dumps(res,ensure_ascii=False,indent=2));c.close()
if __name__=='__main__':cli()
