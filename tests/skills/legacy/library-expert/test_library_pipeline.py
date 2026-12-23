#!/usr/bin/env python3
import unittest,tempfile,sqlite3,json,copy,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[4]/'skills'/'legacy'/'library-expert'))
import library_cli as l
import library_service as s
import library_pipeline as p
from run_pipeline_demo import make_sources,SRC,DB

class PipelineTests(unittest.TestCase):
    def setUp(self):
        if not Path(DB).is_file():
            self.skipTest('历史 Library 数据库不在本仓库')
        self.t=tempfile.TemporaryDirectory();self.root=Path(self.t.name);self.db=self.root/'test.sqlite';a=l.connect(DB);b=sqlite3.connect(self.db);a.backup(b);a.close();b.close();self.c=p.init(l.connect(self.db));self.rid=self.c.execute("SELECT id FROM records WHERE asset_id='OPEN-SAMPLE' AND kind='product_table_row' AND local_id='O18'").fetchone()[0]
        self.cm,self.cc=make_sources()
        self.a=self.root/'source.json';self.a.write_text(json.dumps({'rows':[{'brand':'TestCo','model':'T1','configuration':'US1','text':'Liquid level visible','source_locator':'p. 1'}]}));self.m={'id':'test-source','path':'source.json','industry':'e-cigarette','region':'US','profile':'official_manual_or_spec','format':'json','pointer':'/rows','owner':'MI04','document_date':'2026-01-01','retrieved_at':'2026-12-02','authorization':'local_test','evidence_family':'test-family','capture_method':'original_local_bytes'}
    def tearDown(self):
        if getattr(self, 'c', None) is not None:
            self.c.close();self.t.cleanup()
    def intake(self,m=None):return p.intake(self.c,m or self.m,self.root)
    def action(self,packet,f):return next(x for x in packet['fields'] if x['field']==f)
    def test_01_all_fields(self):self.assertEqual(len(p.plan(self.c,self.rid)['fields']),163)
    def test_02_source_unsupported_not_absent(self):
        x=p.plan(self.c,self.rid);self.assertEqual(self.action(x,'V.01')['action'],'not_supported_by_source');self.assertFalse(self.c.execute("SELECT 1 FROM assertions WHERE record_id=? AND field='V.01'",(self.rid,)).fetchone())
    def test_03_governance_metadata(self):self.assertEqual(self.action(p.plan(self.c,self.rid),'E.01')['action'],'governance_metadata')
    def test_04_incremental(self):
        a=p.process(self.c,self.rid);b=p.process(self.c,self.rid);self.assertGreater(len(a['new']),0);self.assertEqual(b['new'],[])
    def test_05_candidate_not_approved(self):
        p.process(self.c,self.rid);self.assertEqual(self.c.execute("SELECT count(*) FROM assertions WHERE approval='approved'").fetchone()[0],0)
    def test_06_projection_tamper(self):
        q=p.plan(self.c,self.rid);x=copy.deepcopy(self.action(q,'I.09')['proposal']);x['value']={'verification':'verified'}
        with self.assertRaises(ValueError):p.commit(self.c,q['id'],[x])
    def test_07_no_source(self):
        with self.assertRaises(ValueError):self.intake({**self.m,'path':'../absent.json'})
    def test_08_wrong_scope(self):
        with self.assertRaises(ValueError):self.intake({**self.m,'industry':'wrong'})
    def test_09_capture_needs_url(self):
        with self.assertRaises(ValueError):self.intake({**self.m,'capture_method':'host_web_excerpt'})
    def test_10_hash_mismatch(self):
        with self.assertRaises(ValueError):self.intake({**self.m,'sha256':'x'})
    def test_11_future_date(self):
        with self.assertRaises(ValueError):self.intake({**self.m,'document_date':'2027-01-01'})
    def test_12_duplicate_alias(self):
        a=self.intake();b=self.intake({**self.m,'id':'alias'});self.assertEqual(a['record_ids'],b['record_ids']);self.assertEqual(b['state'],'reused_same_source_content')
    def test_13_distinct_source_family(self):
        a=self.intake();b=self.intake({**self.m,'id':'other','evidence_family':'other'});self.assertNotEqual(a['record_ids'],b['record_ids']);self.assertEqual(a['hash'],b['hash'])
    def test_14_pointer_change(self):
        self.intake()
        with self.assertRaises(ValueError):self.intake({**self.m,'pointer':''})
    def test_15_stale_packet(self):
        a=self.intake();q=p.plan(self.c,a['record_ids'][0]);self.a.write_text(json.dumps({'rows':[{'text':'updated'}]}));self.intake({**self.m,'document_date':'2026-02-01'})
        with self.assertRaises(ValueError):p.commit(self.c,q['id'],[{'field':'F.01','outcome':'source_insufficient','reason':'old','attempts':['read']}])
    def test_16_wrong_quote(self):
        q=p.plan(self.c,self.intake()['record_ids'][0]);x={'field':'F.01','column':'text','quote':'wrong','value':'wrong','claim_kind':'literal','transformation':'copy','outcome':'candidate'}
        with self.assertRaises(ValueError):p.commit(self.c,q['id'],[x])
    def test_17_no_style_from_text(self):
        q=p.plan(self.c,self.intake()['record_ids'][0]);self.assertEqual(self.action(q,'DES.09')['action'],'not_supported_by_source')
    def test_18_capacity_validation(self):
        q=p.plan(self.c,self.intake()['record_ids'][0]);x={'field':'P.01','column':'text','quote':'Liquid level visible','value':{'unit':'mL','value':-1},'claim_kind':'literal','transformation':'none','outcome':'candidate'}
        with self.assertRaises(ValueError):p.commit(self.c,q['id'],[x])
    def test_19_approval_forbidden(self):
        q=p.plan(self.c,self.rid);x={**self.action(q,'I.09')['proposal'],'approved':True}
        with self.assertRaises(ValueError):p.commit(self.c,q['id'],[x])
    def test_20_unavailable_needs_attempt(self):
        q=p.plan(self.c,self.rid)
        with self.assertRaises(ValueError):p.commit(self.c,q['id'],[{'field':'S.03','outcome':'source_insufficient','reason':'missing'}])
    def test_21_regulator_rows_not_sku(self):
        a=p.intake(self.c,self.cm,SRC)
        for r in a['record_ids']:p.process(self.c,r)
        rr=[json.loads(x[0]) for x in self.c.execute("SELECT a.value_json FROM assertions a JOIN records r ON r.id=a.record_id WHERE r.asset_id=? AND a.field='I.03'",(a['asset_id'],))];self.assertEqual(len(rr),3);self.assertTrue(all(x['not_sales_sku'] for x in rr));self.assertEqual(len({x['regulatory_product_id'] for x in rr}),3)
    def test_22_zero_not_unknown(self):
        a=p.intake(self.c,self.cm,SRC);p.process(self.c,a['record_ids'][1]);v=json.loads(self.c.execute("SELECT value_json FROM assertions WHERE record_id=? AND field='P.01'",(a['record_ids'][1],)).fetchone()[0]);self.assertEqual(v['value'],0)
    def test_23_distinct_dates(self):
        a=p.intake(self.c,self.cm,SRC);p.process(self.c,a['record_ids'][0]);v=json.loads(self.c.execute("SELECT value_json FROM assertions WHERE record_id=? AND field='R.04'",(a['record_ids'][0],)).fetchone()[0]);self.assertEqual((v['order_date'],v['publication_date']),('2026-08-27','2026-08-28'))
    def test_24_no_regulatory_inference_from_manual(self):self.assertEqual(self.action(p.plan(self.c,self.intake()['record_ids'][0]),'R.04')['action'],'not_supported_by_source')
    def test_25_analysis_gap_rejected(self):self.assertEqual(p.gap_batch(self.c,[{'gap_id':'x','dimension':'Q2','reason':'not enough reasoning','fields':['F.07'],'gap_type':'analysis_insufficient'}])[0]['state'],'rejected')
    def test_26_voc_grain(self):
        r=self.c.execute("SELECT id FROM records WHERE asset_id='OPEN-SAMPLE' AND kind='voc_coded' LIMIT 1").fetchone()[0];q=p.plan(self.c,r);self.assertEqual(self.action(q,'U.01')['action'],'not_supported_by_source');p.process(self.c,r);v=json.loads(self.c.execute("SELECT value_json FROM assertions WHERE record_id=? AND field='U.02'",(r,)).fetchone()[0]);self.assertFalse(v['configuration_confirmed'])
if __name__=='__main__':unittest.main(verbosity=2)
