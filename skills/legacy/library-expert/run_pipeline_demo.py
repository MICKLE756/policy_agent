#!/usr/bin/env python3
"""Replay actual source-capture ingestion and archival projection; no autonomous browsing.
Regulatory captures prepared by host from inspected public sources, not full original binaries.
"""
import sqlite3, collections, json, tempfile, time
from pathlib import Path
import library_cli as l
import library_service as s
import library_pipeline as p
ROOT=l.ROOT; LIB=ROOT/'04_Library_共享数据与知识工程'; OUT=LIB/'3_运行与审核/v12'; SRC=OUT/'sources'
DB=LIB/'2_知识库/library.sqlite'
FDA='https://www.accessdata.fda.gov/Static/searchtobacco/juul/JUUL2%20PMTA%20Marketing%20Granted%20Letter%20OCC%20Clearance%20R3%208.17_Updated%208.21%20OCCrev_Redacted.pdf'
NEWS='https://www.fda.gov/tobacco-products/ctp-newsroom/fda-authorizes-marketing-juul2-e-cigarette-device-and-tobacco-and-menthol-flavored-pods'
CPSC='https://www.cpsc.gov/Recalls/2026/Coffeemakers-Recalled-Due-to-Risk-of-Serious-Injury-from-Burn-Hazard-Imported-by-Kidisle'

def make_sources():
    SRC.mkdir(parents=True,exist_ok=True)
    common={'record_type':'fda_appendix_a','brand':'JUUL','applicant':'JUUL Labs Inc.','decision':'MARKETING GRANTED ORDERS','order_date':'2026-08-27','publication_date':'2026-08-28','publication_date_source':NEWS,'capture_note':'Host transcribed selected cells from rendered PDF pages, not original full PDF. Formal order p.1; posting date on cover and announcement. No GTIN assertion.'}
    rows=[{**common,'configuration':'PM0007393.PD1','model':'JUUL2 Virginia Tobacco 2-pack 18 mg/mL nicotine','subcategory':'Closed E-Liquid','package_quantity':'2 Cartridges','liquid_volume_ml':1.2,'source_locator':'Order printed p.6 (PDF page 7), Appendix A, STN.PD PM0007393.PD1; order date printed p.1'},
          {**common,'configuration':'PM0007393.PD2','model':'JUUL2 Device','subcategory':'Closed E-Cigarette','package_quantity':'1 Device','liquid_volume_ml':0,'source_locator':'Order printed p.6 (PDF page 7), Appendix A, STN.PD PM0007393.PD2; order date printed p.1'},
          {**common,'configuration':'PM0008161.PD1','model':'Polar Menthol JUUL2 pod','subcategory':'Closed E-Liquid','package_quantity':'2 Cartridges','liquid_volume_ml':1.2,'source_locator':'Order printed p.7 (PDF page 8), Appendix A, STN.PD PM0008161.PD1; order date printed p.1'}]
    l.put(SRC/'fda_selected_rows.json',{'source_url':FDA,'capture_method':'host_pdf_table_capture','original_pdf_download':'container direct download failed; web rendering inspected pages 2,7,8 (1-based PDF)','rows':rows})
    cm={'id':'FDA-ORDER-20260827-CAPTURE','path':'fda_selected_rows.json','industry':'e-cigarette','region':'US','profile':'regulatory_document','format':'json','pointer':'/rows','owner':'MI08','document_date':'2026-08-27','retrieved_at':'2026-12-02','authorization':'public_official_source_selected_facts','evidence_family':'FDA-JUUL2-2026-08-27-order','capture_method':'host_pdf_table_capture','source_url':FDA}
    l.put(SRC/'fda_manifest.json',cm)
    # A separate real new-industry source, independent dictionary. Preserve scope and approximate/lower-bound nature.
    coffee={'record_type':'cpsc_recall_notice','brand':'Kidisle','model':'KC101B','configuration':'US CPSC recall 26-557 listed model','recall_id':'26-557','recall_date':'2026-06-11','remedy':'Refund','hazard_summary':'堵塞可能导致热液或蒸汽积聚并意外释放，存在严重烫伤风险。','tank_statement':'50-ounce detachable water tank','incident_reports':{'lower_bound':107,'unit':'reports'},'injury_reports':{'lower_bound':27,'unit':'reported injuries'},'units_approx':{'approximate':17600,'unit':'recalled units'},'source_locator':'CPSC recall 26-557: Description, Hazard, Recall Date, Units, Remedy, Incidents/Injuries','capture_note':'selected factual fields and Chinese paraphrase; web page inspected, no original HTML downloaded; no inferred rates'}
    l.put(SRC/'cpsc_selected_notice.json',{'source_url':CPSC,'rows':[coffee]})
    cc={**cm,'id':'CPSC-26-557-CAPTURE','path':'cpsc_selected_notice.json','industry':'home-coffee-machines','owner':'MI08','document_date':'2026-06-11','evidence_family':'CPSC-26-557','capture_method':'host_web_excerpt','source_url':CPSC};l.put(SRC/'cpsc_manifest.json',cc)
    return cm,cc

def copydb(src,dest):
    if dest.exists():dest.unlink()
    x=l.connect(src);y=sqlite3.connect(dest);x.backup(y);y.close();x.close()

def request(expert,key,rid,industry,region,fields,prio='P1'):
    return {'expert':expert,'request_key':key,'industry':industry,'region':region,'record_id':rid,'fields':fields,'purpose':'source-bound evidence pilot','cutoff':'2026-12-02','priority':prio,'quality':'candidate'}

def main():
    # Preserve active baseline and add actual candidate evidence to a separately named research DB.
    cm,cc=make_sources(); dest=OUT/'library_v12_research.sqlite';copydb(DB,dest);c=p.init(l.connect(dest));pre=l.status(c)
    records=[x[0] for x in c.execute("SELECT id FROM records WHERE asset_id='OPEN-SAMPLE' AND kind='product_table_row' ORDER BY local_id")];assert len(records)==20
    arch=[p.process(c,r) for r in records];after_arch=l.status(c);arch_count=after_arch['counts']['assertions']-pre['counts']['assertions'];assert arch_count>0
    second=[p.process(c,r) for r in records];assert sum(len(x['new']) for x in second)==0
    voc_ids=[x[0] for x in c.execute("SELECT id FROM records WHERE asset_id='OPEN-SAMPLE' AND kind='voc_coded' ORDER BY local_id")];voc=[p.process(c,r) for r in voc_ids];voc_count=sum(len(x['new']) for x in voc);assert voc_count==6
    after_arch=l.status(c)
    # New configuration request arrives before acquisition; host confirms exact regulatory record identity.
    pending=s.submit(c,{'expert':'MI08','request_key':'new-regulatory-before-intake','industry':'e-cigarette','region':'US','identity':{'brand':'JUUL','model':'JUUL2 Device','configuration':'PM0007393.PD2'},'fields':['R.04','I.03','I.04'],'purpose':'核对具体监管对象','cutoff':'2026-12-02','priority':'P0'});assert pending['status']=='pending'
    fda=p.intake(c,cm,SRC);assert len(fda['record_ids'])==3
    new_rid=fda['record_ids'][1];s.bind(c,pending['target_id'],new_rid,{'column':'configuration','quote':'PM0007393.PD2','reason':'PDF Appendix A exact model and STN.PD; candidate binding, not SKU confirmation'})
    new=[p.process(c,r) for r in fda['record_ids']];pending_final=s.result(c,pending['ticket_id']);assert pending_final['status']=='ready';assert any(x['response_id']==pending_final['response_id'] for x in s.notifications(c,'MI08','e-cigarette','US'))
    after_fda=l.status(c);fda_count=after_fda['counts']['assertions']-after_arch['counts']['assertions'];assert fda_count==21
    again=p.intake(c,cm,SRC);dup=p.intake(c,{**cm,'id':'FDA-ORDER-DUPLICATE-CAPTURE'},SRC);assert dup['record_ids']==fda['record_ids'] and dup['state']=='reused_same_source_content'
    # Claim date vs publication date, independent configuration, zero retained, no approved labels.
    records_out=[]
    for rid in fda['record_ids']:
        raw=json.loads(s.scoped_record(c,rid)['payload']);fields={x['field']:json.loads(x['value_json']) for x in c.execute('SELECT field,value_json FROM assertions WHERE record_id=?',(rid,))};records_out.append({'record_id':rid,'model':raw['model'],'regulatory_id':raw['configuration'],'fields':fields});assert fields['R.04']['order_date']!=fields['R.04']['publication_date']
    assert len({x['regulatory_id'] for x in records_out})==3 and any(x['fields']['P.01']['value']==0 for x in records_out)
    assert all(x['fields']['I.04']['not_sales_sku'] for x in records_out)
    # Exercise actual small-brain adapter on a known archive record and two specialists requesting same fields.
    rid=c.execute("SELECT id FROM records WHERE asset_id='OPEN-SAMPLE' AND kind='product_table_row' AND local_id='O18'").fetchone()[0]
    gap_common={'gap_type':'missing_information','industry':'e-cigarette','region':'GLOBAL_REVIEW','record_id':rid,'dimension':'D28','reason':'证据库需要补齐特定配置的保护声明和设计风格证据','cutoff':'2026-12-02','quality':'candidate'}
    gaps=[{**gap_common,'gap_id':'D28-MI04-O18','expert':'MI04','fields':['F.07','DES.09'],'priority':'P1'},{**gap_common,'gap_id':'D28-A1-O18','expert':'A1','fields':['F.07','DES.09'],'priority':'P0'},{**gap_common,'gap_id':'Q2-semantic','expert':'MI04','fields':['F.07'],'gap_type':'analysis_insufficient'}]
    go=p.gap_batch(c,gaps);assert go[0]['ready_fields']==1 and go[1]['ready_fields']==1 and go[2]['state']=='rejected';que=s.queue(c,'e-cigarette','GLOBAL_REVIEW');assert len(que)==2 and all(x['subscribers']==2 for x in que)
    job=p.enrich_dispatch(c,'e-cigarette','GLOBAL_REVIEW','host-demo');assert len(job['tasks'])==1 and job['tasks'][0]['field']['id']=='DES.09';assert 'product_image' in job['tasks'][0]['eligible_source_profiles'];s.complete(c,job['lease'],[{'task_id':job['tasks'][0]['id'],'outcome':'unavailable','reason':'历史资料没有该配置原始产品图，未获得可核对设计风格证据','attempts':['核对当前OPEN-SAMPLE记录CMF与原图索引','查询同配置已登记证据；没有原始图']}]);res1=s.result(c,go[0]['ticket_id']);res2=s.result(c,go[1]['ticket_id']);assert res1['ready_fields']==res2['ready_fields']==1
    # Newly imported regulatory evidence reused by two experts with strict local region, no SKU identity promotion.
    drid=records_out[1]['record_id'];r1=s.submit(c,request('MI08','regulator-demo-r04',drid,'e-cigarette','US',['R.04','I.03','I.04']));r2=s.submit(c,request('MI04','regulator-demo-r04',drid,'e-cigarette','US',['R.04','I.03','I.04']));assert r1['status']==r2['status']=='ready';assert [v['id'] for f in r1['fields'] for v in f['values']]==[v['id'] for f in r2['fields'] for v in f['values']]
    # approved evidence requirement must still block candidate use.
    rr=s.submit(c,{**request('MI08','regulator-approved-check',drid,'e-cigarette','US',['R.04']), 'quality':'approved'});assert rr['status']=='blocked'
    after=l.status(c);assert after['integrity']=='ok' and after['foreign_key_issues']==0 and after['approval_counts'].get('approved',0)==0
    result={'version':p.VERSION,'baseline':pre,'voc':{'records':len(voc_ids),'new_candidates':voc_count,'note':'原编码关联，不等于原始用户评论重新核读'},'archive':{'records':len(records),'new_candidates':arch_count,'plans':sum(sum(x['planned'].values()) for x in arch),'field_counts':dict(collections.Counter(z['field'] for x in arch for z in x['new'])),'second_run_new':sum(len(x['new']) for x in second),'plan_actions':dict(sum((collections.Counter(x['planned']) for x in arch),collections.Counter()))},'fda':{'source_url':FDA,'publication_url':NEWS,'record_count':len(new),'new_candidates':fda_count,'captures':records_out,'parse_reused':again['parse_reused'],'alias_reused':dup['state'],'full_pdf_downloaded':False,'before_intake_ticket':pending,'after_intake_ticket':pending_final},'gaps':{'input':gaps,'results':go,'queue':[{k:v for k,v in x.items() if k!='lease'} for x in que],'outcomes':[res1,res2],'unavailable_attempts':'no matched raw image in archive'},'shared_regulatory':{'expert1':r1,'expert2':r2,'approved_request':rr},'final':after,'active_db_unchanged':True}
    c.close()
    # Cross-industry: real CPSC recall, separate DB, new dictionary, no cross-industry field reuse.
    coffdb=OUT/'coffee_research.sqlite'
    if coffdb.exists():coffdb.unlink()
    co=p.init(l.connect(coffdb,True));fields=[]
    definitions={'I.brand':'brand','I.model':'model','I.config':'specific recall configuration','R.recall_id':'recall identifier','R.date':'recall effective announcement date','R.remedy':'regulator announced remedy','T.hazard':'hazard reported by regulator','P.tank':'declared tank volume, original unit','T.reports':'minimum number of incident reports, not rate','T.injuries':'minimum number of reported injuries, not rate','R.units':'approximate units subject to recall, not a rate denominator','T.rate':'failure rate only with comparable complete numerator and denominator'}
    for k,v in definitions.items():fields.append({'id':k,'domain':k.split('.')[0],'grain':'notice_scoped_configuration','owner':'MI08' if k.startswith('R.') else 'A1','definition':v})
    s.setup(co,'home-coffee-machines',{'industry':'home-coffee-machines','version':'pilot-coffee-1','field_definitions':fields});cf=p.intake(co,cc,SRC);cp=p.process(co,cf['record_ids'][0]);assert len(cp['new'])==11
    q=s.submit(co,request('A1','coffee-real-safety',cf['record_ids'][0],'home-coffee-machines','US',['P.tank','T.hazard','T.rate']));assert q['ready_fields']==2
    q2=s.submit(co,request('MI08','coffee-real-safety',cf['record_ids'][0],'home-coffee-machines','US',['R.recall_id','R.date','T.hazard']));assert q2['status']=='ready';job=p.enrich_dispatch(co,'home-coffee-machines','US','coffee-host');assert job['tasks'][0]['field']['id']=='T.rate';s.complete(co,job['lease'],[{'task_id':job['tasks'][0]['id'],'outcome':'unavailable','reason':'召回公告只有报告次数下限与约数，缺实际完整暴露分母，不能计算故障率','attempts':['核对CPSC Incidents/Injuries及Units字段']}]);qf=s.result(co,q['ticket_id']);assert qf['ready_fields']==2
    result['coffee']={'source_url':CPSC,'capture':cf,'new_candidates':len(cp['new']),'dictionary_fields':len(fields),'request':qf,'other_expert':q2,'status':l.status(co),'full_html_downloaded':False};co.close()
    l.put(OUT/'pipeline_results.json',result)
    print(json.dumps({'archive_added':arch_count,'voc_added':voc_count,'fda_added':fda_count,'coffee_added':len(cp['new']),'fda_records':len(records_out),'reused_alias':dup['state'],'total_assertions_research_copy':after['counts']['assertions'],'gaps':go,'integrity':after['integrity']},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
