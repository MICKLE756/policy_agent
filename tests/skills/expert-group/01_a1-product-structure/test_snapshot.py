#!/usr/bin/env python3
import hashlib,sys,tempfile,datetime,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[4]/'skills'/'expert-group'/'01_a1-product-structure'/'scripts'))
from check_market_snapshot import check
class Snapshot(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.root=Path(self.t.name);(self.root/'a.json').write_text('{}');self.m=dict(snapshot_id='TEST',domain='synthetic',scope_key='test:scope',schema_version='2.2',as_of='2026-01-01',valid_until='2026-01-31',dictionary_version='1.2',contract_version='1.0',vocab_version='2.1',evidence_version='1',review_status='approved',reviewer='synthetic',content_hashes={'a.json':hashlib.sha256(b'{}').hexdigest()})
 def tearDown(self):self.t.cleanup()
 def result(self):return check(self.m,self.root,'test:scope','1.2','1.0',datetime.date(2026,1,15))['status']
 def test_01_reuse(self):self.assertEqual(self.result(),'reuse_snapshot')
 def test_02_not_approved(self):self.m['review_status']='candidate';self.assertEqual(self.result(),'refresh_or_block')
 def test_03_expired(self):self.m['valid_until']='2026-01-02';self.assertEqual(self.result(),'refresh_or_block')
 def test_04_scope(self):self.m['scope_key']='other';self.assertEqual(self.result(),'refresh_or_block')
 def test_05_version(self):self.m['contract_version']='0.9';self.assertEqual(self.result(),'refresh_or_block')
 def test_06_tamper(self):(self.root/'a.json').write_text('changed');self.assertEqual(self.result(),'refresh_or_block')
 def test_07_missing_date(self):del self.m['valid_until'];self.assertEqual(self.result(),'refresh_or_block')
if __name__=='__main__':unittest.main(verbosity=2)
