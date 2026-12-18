#!/usr/bin/env python3
"""Reproducible integration demo: existing archived evidence and isolated neutral fixtures.
No external fetches, simulated market facts or domain approvals.
"""
import json, time, tempfile, sqlite3
from pathlib import Path
import library_service as s
import library_cli as l
ROOT=l.ROOT;LIB=ROOT/'04_Library_共享数据与知识工程';OUT=LIB/'3_运行与审核'/'on_demand_demo';OUT.mkdir(exist_ok=True)
DB=LIB/'2_知识库'/'library.sqlite'
# Use a copy for real-archive demo, leave shared production candidate database unchanged.
copydb=OUT/'library_request_demo.sqlite'
if copydb.exists():copydb.unlink()
a=l.connect(DB);b=sqlite3.connect(copydb);a.backup(b);b.close();a.close()
c=s.init(l.connect(copydb));pre=l.status(c)
r=c.execute("SELECT * FROM records WHERE asset_id='OPEN-SAMPLE' AND kind='product_table_row' AND local_id='O18'").fetchone();assert r
p={'industry':r['industry'],'region':r['region'],'record_id':r['id'],'cutoff':'2026-12-02','purpose':'archive safety declaration and identity evidence review','priority':'P1','quality':'candidate'}
t=time.perf_counter();a=s.submit(c,{**p,'expert':'MI04','request_key':'archive-demo-MI04','fields':['I.02','F.03','DES.09']});dt1=(time.perf_counter()-t)*1000
b=s.submit(c,{**p,'expert':'A1','request_key':'archive-demo-A1','fields':['F.03','I.02'],'priority':'P0'});before=s.queue(c,r['industry'],r['region']);j=s.dispatch(c,r['industry'],r['region'],'current-host')
assert len(j['tasks'])==2 and sum(x['subscribers'] for x in before)==5
raw=json.loads(r['payload']);assert '缺液提示' in raw['F_功能声明']
items=[]
for f in j['tasks']:
    if f['field']['id']=='F.03':items.append({'task_id':f['id'],'outcome':'candidate','record_id':r['id'],'column':'F_功能声明','quote':'缺液提示','value':'缺液提示','transformation':'仅记录历史资料中的功能声明，不认定实际效果或结构原理'})
    elif f['field']['id']=='DES.09':items.append({'task_id':f['id'],'outcome':'unavailable','reason':'原档案没有对应原始产品图片，不能仅用文字给出设计风格','attempts':['核对历史型号行 CMF','检查已有图像字段及来源登记']})
# Deliver safety declaration first, then explicitly report missing evidence.
commit1=s.complete(c,j['lease'],[items[0]]) if items[0]['outcome']=='candidate' else s.complete(c,j['lease'],[items[1]])
mid=s.result(c,a['ticket_id']);remaining=next(x for x in items if x['outcome']=='unavailable');commit2=s.complete(c,j['lease'],[remaining]);a2=s.result(c,a['ticket_id']);b2=s.result(c,b['ticket_id'])
t=time.perf_counter();d=s.submit(c,{**p,'expert':'MI06','request_key':'archive-demo-MI06','fields':['I.02','F.03']});dt2=(time.perf_counter()-t)*1000
assert a2['ready_fields']==2 and a2['status']=='partial' and b2['status']=='ready' and d['status']=='ready'
# New consumer receives same evidence IDs; no extra extraction/write.
def values(x,f):return [y['id'] for z in x['fields'] if z['field']==f for y in z['values']]
assert values(a2,'F.03')==values(b2,'F.03')==values(d,'F.03')
# Original HTML report: actual file parsing, only evidence indexing; never auto-promote claims.
archive=ROOT/'13_MI04_产品服务与供给演进/1_Skill/input/business_sources/combined_pod_20261120.html'
l.register(c,'ARCHIVE-REPORT-DEMO',archive,'e-cigarette','US','historical_report','MI04','2026-11-20',root=ROOT);c.commit();html=s.parse(c,'ARCHIVE-REPORT-DEMO','html');html2=s.parse(c,'ARCHIVE-REPORT-DEMO','html')
assert html2['reused'];after=l.status(c)
res={'archive_demo':{'scope':{'industry':r['industry'],'region':r['region']},'record':r['local_id'],'before_A':a,'before_B':b,'before_queue':before,'dispatch':{k:v for k,v in j.items() if k not in ('lease','expires_at')},'partial_after_first':mid,'commit_candidate':commit1,'commit_unavailable':commit2,'final_A':a2,'final_B':b2,'late_consumer':d,'initial_submit_ms':round(dt1,2),'cache_hit_submit_ms':round(dt2,2),'new_assertions':after['counts']['assertions']-pre['counts']['assertions'],'original_assertions':pre['counts']['assertions'],'final_assertions':after['counts']['assertions'],'html_blocks':len(html['record_ids']),'html_cache_reused':html2['reused'],'final_queue':s.queue(c,r['industry'],r['region']),'integrity':after['integrity'],'foreign_key_issues':after['foreign_key_issues']}}
# Do not include live lease secrets in exported run evidence.
c.close()
# New product end-to-end: isolated synthetic home appliance test, clearly not real evidence.
with tempfile.TemporaryDirectory() as tmp:
    q=Path(tmp);nc=s.init(l.connect(q/'test.sqlite',True));s.setup(nc,'fixture-home-appliance',{'industry':'fixture-home-appliance','version':'fixture-1','field_definitions':[{'id':i,'domain':'I','grain':'config','owner':'fixture','definition':d} for i,d in [('X.name','model identity'),('X.material','housing material'),('X.capacity','rated volume')]]})
    pp={'industry':'fixture-home-appliance','region':'US','identity':{'brand':'FixtureCo','model':'Kettle-A','configuration':'US-A'},'cutoff':'2026-12-02','purpose':'synthetic integration test','fields':['X.name','X.material','X.capacity']}
    rq=s.submit(nc,{**pp,'expert':'MI04','request_key':'new-product-test'});job=s.dispatch(nc,pp['industry'],pp['region'],'fixture-host');assert job['sources']==[]
    src=q/'fixture.csv';src.write_text('brand,model,configuration,material,capacity\nFixtureCo,Kettle-A,US-A,Stainless steel,1.0 L\n',encoding='utf-8');l.register(nc,'fixture-csv',src,pp['industry'],pp['region'],'product_text','fixture','2026-12-02',root=q);nc.commit();parsed=s.parse(nc,'fixture-csv','csv');rid=parsed['record_ids'][0];s.bind(nc,rq['target_id'],rid,{'column':'model','quote':'Kettle-A','reason':'synthetic source has identical brand/model/configuration'})
    fields={'X.name':('model','Kettle-A'),'X.material':('material','Stainless steel'),'X.capacity':('capacity','1.0 L')};ret=s.complete(nc,job['lease'],[{'task_id':i['id'],'outcome':'candidate','record_id':rid,'column':fields[i['field']['id']][0],'quote':fields[i['field']['id']][1],'value':fields[i['field']['id']][1]} for i in job['tasks']]);rr=s.result(nc,rq['ticket_id']);assert rr['status']=='ready';late=s.submit(nc,{**pp,'expert':'A1','request_key':'reuse-new-product'});assert late['status']=='ready';res['new_product_fixture']={'note':'synthetic appliance fixture, not a real product','first_request':rq['status'],'source_registered':True,'parsed_records':len(parsed['record_ids']),'completion':ret,'ready_fields':rr['ready_fields'],'total_fields':rr['total_fields'],'second_expert':late['status'],'assertion_count':l.status(nc)['counts']['assertions'],'integrity':l.status(nc)['integrity']};nc.close()
l.put(OUT/'demo_results.json',res);print(json.dumps({'archive':{k:v for k,v in res['archive_demo'].items() if k in ['new_assertions','initial_submit_ms','cache_hit_submit_ms','html_blocks','html_cache_reused','integrity','foreign_key_issues']},'new_product_fixture':res['new_product_fixture']},ensure_ascii=False,indent=2))
