import unittest,copy,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[4]/'skills'/'legacy'/'au'/'scripts'))
from au import *
class TestAU(unittest.TestCase):
 def setUp(self):
  self.p=prepare('MI02','L2',unit_ids=['U1']); pol=load(ROOT/'references/review_policy.json'); d=self.p['digest']; ok={'state':'通过','basis':'SYNTHETIC TEST ONLY','locator':'test locator'}
  self.r={'packet_digest':d,'self_review_digest':d,'author':'fixture author','reviewer':'fixture reader','independence':'SYNTHETIC TEST','coverage_basis':'fixture','separate_execution':True,'execution_receipt':'fixture','status':'reviewed','common':{x:copy.copy(ok) for x in self.p['required_common']},'domain':{x:copy.copy(ok) for x in self.p['required_domain']},'core':{'U1':{'scores':{k:3 for k in pol['rubric']},'disposition':'retain','locator':'fixture','basis':'fixture'}},'blind_freeze':True,'freeze_receipt':'fixture','omission_routes':{k:'fixture' for k in ['predefined','open','cross_expert']},'visual':{'packet_digest':d,'semantic_review':True,'basis':'fixture','screenshots':['pilot/screenshots/MI02_1440.png']},'open_blockers':[],'remediation':[]}
 def test_inventory(self):self.assertEqual(len(inventory()['MI_experts']),11);self.assertEqual(inventory()['invalid'],[])
 def test_valid_fixture_not_approval(self):self.assertEqual(gate(self.p,self.r)['status'],'record_conditions_met_pending_authorized_signoff')
 def blocked(self):self.assertEqual(gate(self.p,self.r)['status'],'blocked')
 def test_wrong_version(self):self.r['packet_digest']='bad';self.blocked()
 def test_author_self(self):self.r['reviewer']=self.r['author'];self.blocked()
 def test_no_separate_execution(self):self.r['separate_execution']=False;self.blocked()
 def test_missing_common(self):del self.r['common']['AU12'];self.blocked()
 def test_partial_common(self):self.r['common']['AU12']['state']='部分';self.blocked()
 def test_missing_domain(self):self.r['domain']={};self.blocked()
 def test_core_missing(self):self.r['core']={};self.blocked()
 def test_low_evidence_high_score(self):self.r['core']['U1']['scores']['evidence']=1;self.blocked()
 def test_blind_missing(self):self.r['blind_freeze']=False;self.blocked()
 def test_routes_missing(self):del self.r['omission_routes']['open'];self.blocked()
 def test_visual_only_layout(self):self.r['visual']['semantic_review']=False;self.blocked()
 def test_screenshot_missing(self):self.r['visual']['screenshots']=['missing.png'];self.blocked()
 def test_blocker(self):self.r['open_blockers']=['P0'];self.blocked()
 def test_stale_fix(self):self.r['remediation']=[{'closed':True,'recheck_basis':'test','packet_digest':'old'}];self.blocked()
 def test_tamper_packet(self):self.p['expert']='MI09';self.blocked()
 def test_lookup(self):self.assertTrue(lookup('未匹配包装','MI07'))
if __name__=='__main__':unittest.main()
