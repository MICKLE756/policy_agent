import unittest,tempfile,sqlite3,copy,sys,json,math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[4]/'skills'/'legacy'/'library-expert'))
from library_cli import *
HIST = Path(__file__).resolve().parents[4]/'13_MI04_产品服务与供给演进'/'1_Skill'/'input'/'review_db.json'

class TestLibrary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not HIST.is_file():
            raise unittest.SkipTest('历史 Library 种子不在本仓库')
        cls.tmp=tempfile.TemporaryDirectory();cls.dir=Path(cls.tmp.name);cls.c=connect(cls.dir/'test.sqlite',True);cls.first=seed(cls.c)
    @classmethod
    def tearDownClass(cls):
        if getattr(cls, 'c', None) is not None:
            cls.c.close();cls.tmp.cleanup()
    def test_dictionary(self):self.assertEqual(status(self.c)['counts']['field_definitions'],163)
    def test_structure_migration(self):self.assertEqual(status(self.c)['record_kinds']['research_observation'],154)
    def test_historical_fields(self):self.assertEqual(status(self.c)['assertion_origins']['historical_migration'],5004)
    def test_historical_graph(self):self.assertEqual(status(self.c)['counts']['relation_objects'],572)
    def test_candidate_projection(self):self.assertEqual(status(self.c)['assertion_origins']['table_projection_v1'],198)
    def test_unknown_not_zero(self):self.assertEqual(self.c.execute("SELECT count(*) FROM assertions WHERE state='unknown' AND value_json!='null'").fetchone()[0],0)
    def test_no_approval(self):self.assertEqual(self.c.execute("SELECT count(*) FROM assertions WHERE approval!='candidate_unapproved'").fetchone()[0],0)
    def test_source_idempotence(self):
        before=status(self.c)['counts'];rr=seed(self.c);after=status(self.c)['counts'];self.assertEqual(before['assertions'],after['assertions']);self.assertTrue(all(a['state']=='reused_identical' and not a['parsed'] for a in rr))
    def test_sales_counts(self):self.assertEqual(status(self.c)['measure_counts'],{'FMCG':7670,'ST':29342})
    def test_sales_sum(self):
        q=measure_query(self.c,'MI06',INDUSTRY,'US','FMCG','2026-09','2026-09');self.assertAlmostEqual(q['result'][0]['total'],5164.88,places=5)
    def test_scope_isolation(self):
        q=retrieve(self.c,'MI04','coffee','US','research_observation',include_context=True,record_only=True);self.assertFalse(q['rows'])
    def test_scope_no_silent_context(self):
        q=retrieve(self.c,'MI04',INDUSTRY,'US','product_table_row',record_only=True);self.assertFalse(q['rows'])
    def test_shared_query(self):
        a=retrieve(self.c,'MI04',INDUSTRY,'US','product_table_row','P.01',include_context=True);b=retrieve(self.c,'A1',INDUSTRY,'US','product_table_row','P.01',include_context=True);self.assertEqual(len(a['rows']),20);self.assertEqual(a['result_hash'],b['result_hash']);self.assertTrue(all(x['use_scope']=='context_only' for x in a['rows']))
    def test_corpus_restriction(self):
        with self.assertRaises(ValueError):retrieve(self.c,'MI02',INDUSTRY,'US','social_coded_row',include_context=True)
    def test_path_boundary(self):
        with self.assertRaises(ValueError):register(self.c,'path-bad',REGISTRY,'test','US','text','owner',ASOF,root=self.dir)
    def test_unsupported_asset_scope(self):
        with self.assertRaises(ValueError):asset_query(self.c,'MI04','coffee','US','PLATFORM-CANDIDATES',True)
    def test_new_source_update_and_receipt(self):
        # synthetic non-domain fixture; only test generic adapter and version propagation.
        p=self.dir/'fixture.json';p.write_text(json.dumps([{'text':'Aluminium housing.','model':'Test model A'}]));a=register(self.c,'fixture',p,'test','US','product_text','tester',ASOF,root=self.dir);self.c.commit()
        rr=parse_source(self.c,'fixture','json');rid=rr['record_ids'][0];self.assertEqual(len(rr['record_ids']),1)
        req=prepare_extract(self.c,'fixture',rid,['DES.04','I.02'])
        with self.assertRaises(ValueError):commit_extract(self.c,req['id'],[{'field':'DES.04','column':'text','quote':'not in source','value':'not in source'}])
        with self.assertRaises(ValueError):commit_extract(self.c,req['id'],[{'field':'DES.04','column':'text','quote':'Aluminium housing.','value':'Aluminium housing.','approved':True}])
        vals=[{'field':'DES.04','column':'text','quote':'Aluminium housing.','value':'Aluminium housing.'},{'field':'I.02','column':'model','quote':'Test model A','value':'Test model A'}];out=commit_extract(self.c,req['id'],vals);self.assertEqual(len(out),2);self.assertEqual(commit_extract(self.c,req['id'],vals),out)
        q=retrieve(self.c,'MI04','test','US','extraction_source');consume(self.c,q['receipt_id'],['test-claim']);p.write_text(json.dumps([{'text':'Steel housing.','model':'Test model A'}]));new=register(self.c,'fixture',p,'test','US','product_text','tester',ASOF,root=self.dir);self.c.commit();self.assertNotEqual(a['hash'],new['hash']);self.assertEqual(self.c.execute("SELECT count(*) FROM review_queue WHERE receipt_id=?",(q['receipt_id'],)).fetchone()[0],1)
        with self.assertRaises(ValueError):commit_extract(self.c,req['id'],vals)
        with self.assertRaises(ValueError):consume(self.c,q['receipt_id'],['test-claim'])
        nr=parse_source(self.c,'fixture','json');self.assertNotEqual(nr['record_ids'][0],rid);q2=retrieve(self.c,'MI04','test','US','extraction_source');self.assertEqual(len(q2['rows']),1);self.assertEqual(q2['rows'][0]['payload']['text'],'Steel housing.');self.assertIsNone(q2['rows'][0]['field'])
    def test_integrity(self):self.assertEqual(status(self.c)['foreign_key_issues'],0);self.assertEqual(status(self.c)['integrity'],'ok')
if __name__=='__main__':unittest.main(verbosity=2)
