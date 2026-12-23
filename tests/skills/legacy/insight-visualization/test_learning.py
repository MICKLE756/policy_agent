#!/usr/bin/env python3
from pathlib import Path
import tempfile, copy, json, sys, subprocess
import pytest
pytest.importorskip("plotly")
_GALLERY = Path(__file__).resolve().parents[4]/'skills'/'legacy'/'insight-visualization'/'examples'/'gallery.json'
if not _GALLERY.is_file():
    pytest.skip("examples/gallery.json 未生成", allow_module_level=True)
sys.path.insert(0,str(Path(__file__).resolve().parents[4]/'skills'/'legacy'/'insight-visualization'/'scripts'))
from learn import Store, BASE, digest, file_hash, read, CRITERIA, run_research
from render import Renderer, chart
checks=[]
def ok(label,fn):
    fn();checks.append({'test':label,'result':'pass'})
def reject(label,fn):
    try:fn()
    except (ValueError,KeyError,TypeError,FileExistsError):checks.append({'test':label,'result':'rejected_as_expected'});return
    raise AssertionError('unexpected acceptance '+label)
seed=read(BASE/'learning/seed/cases.json')
with tempfile.TemporaryDirectory() as t:
    st=Store(t);[st.ingest(c) for c in seed]
    ok('13 seed records persist',lambda: (__import__('builtins').exec('assert len(Store(t).state()["cases"])==13',globals(),locals())))
    reject('duplicate case revision',lambda:st.ingest(seed[0]))
    dupe=copy.deepcopy(seed[0]);dupe['case_id']='DUP';reject('duplicate original source/locator',lambda:st.ingest(dupe))
    bad=copy.deepcopy(seed[0]);bad['case_id']='BAD';bad['source_url']='javascript:alert(1)';reject('unsafe source URL',lambda:st.ingest(bad))
    c=seed[4];r={'case_id':c['case_id'],'case_digest':digest({k:v for k,v in c.items() if k!='status'}),'reviewer':c['author'],'independence':'FIXTURE ONLY','criteria':{k:{'score':3,'basis':'FIXTURE ONLY'} for k in CRITERIA},'disposition':'reference_approved','open_blockers':[],'source_check':'FIXTURE ONLY'}
    reject('same author cannot self-approve',lambda:st.review(r));r['reviewer']='fixture-reviewer';r['disposition']='classic_approved';r['reuse_test_locator']='fixture';r['reader_check']='fixture';reject('text-only source cannot be classic',lambda:st.review(r));r['disposition']='reference_approved';r['criteria']['visual_clarity']['score']=1;reject('low score blocks approval',lambda:st.review(r));r['criteria']['visual_clarity']['score']=3
    ok('separate reference review persisted (fixture only)',lambda:st.review(r));assert st.recommend(['小多图']) and st.recommend(['共同基准']);assert not st.recommend(['Gapminder']);assert st.recommend(['Gapminder'],True)
    rev=copy.deepcopy(c);rev['revision']=2;rev['proposed_action']+='（测试修订）';ok('case revision invalidates approval',lambda:st.ingest(rev));assert st.state()['cases'][c['case_id']]['status']=='candidate' and c['case_id'] not in st.state()['reviews'];reject('stale case review',lambda:st.review(r))
    f=dict(feedback_id='FT1',expert='VIS',report_locator='fixture report',problem='comparison gap',desired='common reference',source_kind='fixture',classification='component_gap',submitted_by='test',priority='P1',components=['small_multiples'],data_handling='no personal data')
    ok('feedback accepted',lambda:st.feedback(f));assert any(j.get('id')=='FT1' for j in st.plan('2026-12-05')['jobs']);checks.append({'test':'feedback research trigger','result':'pass'})
    plan=st.plan('2027-04-05');assert any(j['trigger']=='source_recheck' for j in plan['jobs']) and any(j['trigger']=='open_discovery' for j in plan['jobs']);checks.append({'test':'periodic source and open scan triggers','result':'pass'})
    # Exercise runner protocol with a mock external response; this is not a live search.
    runner=Path(t)/'fixture_runner.py';new=copy.deepcopy(seed[0]);new.update(case_id='EXT-FIXTURE',source_url='https://example.invalid/fixture',locator='fixture',author='fixture-researcher')
    resp={'runner':'test-fixture-not-real-search','cases':[new],'source_receipts':[{'job_id':'open_discovery-periodic','status':'retrieved','detail':'fixture only','url':new['source_url'],'locator':new['locator'],'access_date':'2026-12-05','inspection':'text'}],'open_scan_completed':True}
    runner.write_text('import sys,json\njson.load(sys.stdin)\nprint('+repr(json.dumps(resp,ensure_ascii=False))+')')
    ok('external runner protocol fixture',lambda:run_research(st,'2026-12-05',[sys.executable,str(runner)]));assert st.state()['cases']['EXT-FIXTURE']['status']=='candidate';assert not st.recommend(['FT Visual Vocabulary'])
    prop={'proposal_id':'TEST-PROP','title':'test','author':'fixture-author','change':'reference extension','compatibility':'fixture','rollback':'fixture','version':'fixture','reader_evaluation':'fixture','case_ids':[c['case_id']],'feedback_ids':['FT1'],'files':{'scripts/render.py':file_hash(BASE/'scripts/render.py')},'test_receipt':'fixture'}
    ok('proposal binds candidate file and case hash',lambda:st.propose(prop));pp=st.state()['proposals']['TEST-PROP'];rr={'proposal_id':'TEST-PROP','proposal_digest':digest({k:v for k,v in pp.items() if k!='status'}),'reviewer':'fixture-author','independence':'fixture','disposition':'candidate_verified','open_blockers':[],'semantic_check':'fixture','compatibility_check':'fixture','visual_check':'fixture','test_receipt_check':'fixture'}
    reject('proposal self-approval blocked',lambda:st.verify_proposal(rr));rr['reviewer']='fixture-other';rev['revision']=3;st.ingest(rev);reject('changed source case blocks proposal release',lambda:st.verify_proposal(rr));
    # Tampering with an existing line must be rejected.
    p=Path(t)/'events.jsonl';p.write_text(p.read_text(encoding='utf-8').replace('"sequence": 1','"sequence": 9',1), encoding='utf-8');reject('event hash chain tampering detected',lambda:Store(t))
# New feature: original no-reference data and shared reference version.
gallery=read(BASE/'examples/gallery.json');sm=next(c for g in gallery['groups'] for c in g['components'] if c['kind']=='small_multiples');d=copy.deepcopy(sm['data']);old=chart('small_multiples',d);d['reference']={'label':'共同参考','values':[28,28,29,30,31],'basis':'synthetic fixture'};new=chart('small_multiples',d)
assert len(new.data)==2*len(old.data);assert all(list(new.data[j].y)==d['reference']['values'] for j in range(1,len(new.data),2));checks.append({'test':'shared reference repeated with identical values','result':'pass'})
for label,mut in [('reference length mismatch',lambda x:x['reference'].update(values=[1,2])),('reference missing basis',lambda x:x['reference'].update(basis='')),('reference duplicates series name',lambda x:x['reference'].update(label=x['series'][0]['label']))]:
    dd=copy.deepcopy(d);mut(dd);reject(label,lambda:chart('small_multiples',dd))
report={'schema':'vis-learning-regression/1.1','tests':checks,'status':'passed','scope':'程序合成测试；不构成真实搜索、专家复审或生产部署'};(BASE/'evals/learning_regression.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print('learning checks:',len(checks),'passed')
