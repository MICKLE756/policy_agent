#!/usr/bin/env python3
"""Synthetic regression, not a measured industry classification accuracy."""
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[4]/'skills'/'expert-group'/'01_a1-product-structure'/'scripts'))
from compute_matches import atom_ok,compute

class TestEvidenceGate(unittest.TestCase):
    def setUp(self):
        self.src={'E':{'id':'E','read_status':'original_read'},'OLD':{'id':'OLD','read_status':'inherited_summary'}}
        self.f={'kind':'product_fact','source_ids':['E'],'locator':'synthetic test §1','state':'known','value':'mesh'}
        self.s={'id':'S','facets':{'heater':self.f}}
        self.entities=[dict(id='a',sample_id='S',role='A',**self.f),dict(id='b',sample_id='S',role='B',**self.f)]
        self.rel=dict(id='r',sample_id='S',from_id='a',to_id='b',predicate='links',support='source_stated',**self.f)
        self.p={'type':'relation','from':{'role':'A'},'to':{'role':'B'},'predicate':'links'}
        self.pos={'type':'facet','dimension':'heater','contains_any':['mesh']}
        self.neg=dict(self.pos,negate=True,explicit=True)
    def ok(self,a):return atom_ok(a,self.s,self.entities,[self.rel],self.src)
    def test_01_source_stated(self):self.assertTrue(self.ok(self.p))
    def test_02_ai_inferred(self):self.rel['support']='ai_inferred';self.assertFalse(self.ok(self.p))
    def test_03_label_inferred(self):self.rel['support']='label_inferred';self.assertFalse(self.ok(self.p))
    def test_04_inference_kind(self):self.rel['kind']='inference';self.assertFalse(self.ok(self.p))
    def test_05_missing_source(self):self.rel['source_ids']=[];self.assertFalse(self.ok(self.p))
    def test_06_history(self):self.rel['admission']='historical_only';self.assertFalse(self.ok(self.p))
    def test_07_inherited_summary(self):self.rel['source_ids']=['OLD'];self.assertFalse(self.ok(self.p))
    def test_08_cross_sample(self):self.entities[1]['sample_id']='OTHER';self.assertFalse(self.ok(self.p))
    def test_09_missing_endpoint_provenance(self):self.entities[1]['source_ids']=[];self.assertFalse(self.ok(self.p))
    def test_10_exact_positive(self):self.assertTrue(self.ok(self.pos))
    def test_11_negated_text(self):self.f['value']='cannot establish mesh';self.assertFalse(self.ok(self.pos))
    def test_12_missing_negation(self):self.s['facets']={};self.assertFalse(self.ok(self.neg))
    def test_13_unknown_negation(self):self.f.update(value=None,state='unknown');self.assertFalse(self.ok(self.neg))
    def test_14_explicit_absence(self):self.f.update(value='no mesh',assertion='explicit_absence',absent_targets=['mesh']);self.assertTrue(self.ok(self.neg));self.assertFalse(self.ok(self.pos))
    def test_15_unrelated_negation(self):self.f.update(value='no other feature',assertion='explicit_absence',absent_targets=['other']);self.assertFalse(self.ok(self.neg))
    def test_16_conflict(self):self.f['state']='conflict';self.assertFalse(self.ok(self.pos))
    def test_17_entity_role_without_provenance(self):self.entities[0]['source_ids']=[];self.assertFalse(self.ok({'type':'entity','role':'A'}))
    def test_18_reviewed_normalization(self):self.f.update(value='descriptive source statement',normalized_value='mesh');self.assertFalse(self.ok(self.pos));self.f['normalization_reviewed']=True;self.assertTrue(self.ok(self.pos))
    def test_19_condition(self):self.rel['condition']='A';self.assertFalse(self.ok(dict(self.p,condition='B')));self.assertTrue(self.ok(dict(self.p,condition='A')))
    def test_20_type_exact(self):self.f['value']=True;self.assertFalse(self.ok(dict(self.pos,value_in=[1])))
    def test_21_no_silent_override(self):
        self.rel['support']='ai_inferred'
        b={'sources':list(self.src.values()),'samples':[self.s],'entities':self.entities,'relations':[self.rel],'prototypes':[{'id':'P','required_patterns':[self.pos,self.p]}],'matches':[{'id':'M','sample_id':'S','prototype_id':'P','status':'confirmed'}]}
        self.assertEqual(len(compute(b)),1);self.assertEqual(b['matches'][0]['computed']['status'],'conditional');self.assertEqual(b['matches'][0]['status'],'confirmed')
    def test_22_false_zero(self):
        self.f['value']=0;self.assertTrue(self.ok(dict(self.pos,value_in=[0])))
    def test_23_empty_required_patterns(self):
        b={'sources':list(self.src.values()),'samples':[self.s],'prototypes':[{'id':'P'}],'matches':[{'id':'M','sample_id':'S','prototype_id':'P','status':'confirmed'}]};compute(b);self.assertEqual(b['matches'][0]['computed']['status'],'not_computable')
if __name__=='__main__':unittest.main(verbosity=2)
