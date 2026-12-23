import unittest,tempfile,copy,time,json,sqlite3,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[4]/'skills'/'legacy'/'library-expert'))
import library_service as s
import library_cli as l

class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.d=Path(self.tmp.name);self.c=s.init(l.connect(self.d/'db.sqlite',True))
        s.setup(self.c,'test-appliance',{'industry':'test-appliance','version':'fixture-1','field_definitions':[{'id':x,'domain':'I','grain':'config','owner':'test','definition':x} for x in ['X.name','X.power','X.material','X.safety']]})
        self.p={'expert':'MI04','request_key':'req-1','industry':'test-appliance','region':'US','identity':{'brand':'TestBrand','model':'TestModel','configuration':'US-A'},'fields':['X.name','X.material'],'purpose':'test shared data','cutoff':'2026-12-02','priority':'P1'}
        self.source=self.d/'source.csv';self.source.write_text('brand,model,configuration,material,safety\nTestBrand,TestModel,US-A,Steel,Guard fitted\n')
        self.reg()
    def tearDown(self):self.c.close();self.tmp.cleanup()
    def reg(self):
        l.register(self.c,'src',self.source,'test-appliance','US','product_text','tester','2026-12-02',root=self.d);self.c.commit();self.r=s.parse(self.c,'src','csv')['record_ids'][0]
    def sub(self,**kw):return s.submit(self.c,{**self.p,**kw})
    def binding(self,q):s.bind(self.c,q['target_id'],self.r,{'column':'model','quote':'TestModel','reason':'test exact fixture config'})
    def lease(self):return s.dispatch(self.c,'test-appliance','US','test-worker')
    def item(self,j,field,col='material',value='Steel'):
        return {'task_id':next(t['id'] for t in j['tasks'] if t['field']['id']==field),'outcome':'candidate','record_id':self.r,'column':col,'quote':value,'value':value}
    def test_cache_hit_and_merge(self):
        a=self.sub();b=self.sub(expert='A1',request_key='req-2',fields=['X.material','X.power'],priority='P0');self.assertEqual(len(s.queue(self.c,'test-appliance','US')),3);self.assertEqual(a['fields'][0]['task_id'],next(x['task_id'] for x in b['fields'] if x['field']=='X.material'));self.binding(a);j=self.lease();self.assertEqual(len(j['tasks']),3)
        s.complete(self.c,j['lease'],[self.item(j,'X.material')]);a2=s.result(self.c,a['ticket_id']);b2=s.result(self.c,b['ticket_id']);self.assertEqual(a2['ready_fields'],1);self.assertEqual(b2['ready_fields'],1);self.assertEqual(next(x['values'] for x in a2['fields'] if x['field']=='X.material'),next(x['values'] for x in b2['fields'] if x['field']=='X.material'))
        c=self.sub(expert='MI06',request_key='req3',fields=['X.material']);self.assertEqual(c['status'],'ready')
    def test_idempotent_request(self):
        a=self.sub();b=self.sub();self.assertEqual(a['response_id'],b['response_id']);self.assertEqual(len(s.queue(self.c,'test-appliance','US')),2)
    def test_request_key_collision(self):
        self.sub()
        with self.assertRaises(ValueError):self.sub(fields=['X.power'])
    def test_priority(self):
        self.sub();b=self.sub(request_key='urgent',priority='P0',fields=['X.power'],identity={'brand':'TestBrand','model':'Other','configuration':'US-A'});self.assertEqual(self.lease()['target']['id'],b['target_id'])
    def test_partial(self):
        a=self.sub();self.binding(a);j=self.lease();s.complete(self.c,j['lease'],[self.item(j,'X.material')]);self.assertEqual(s.result(self.c,a['ticket_id'])['status'],'partial')
    def test_unknown_field(self):
        with self.assertRaises(ValueError):self.sub(fields=['not-in-dictionary'])
    def test_cross_industry(self):
        with self.assertRaises(ValueError):self.sub(industry='other')
    def test_region_isolation(self):
        a=self.sub(region='EU');
        with self.assertRaises(ValueError):self.binding(a)
        self.assertEqual(self.lease()['state'],'no_queued_tasks')
    def test_config_contradiction(self):
        a=self.sub(identity={'brand':'TestBrand','model':'TestModel','configuration':'US-B'})
        with self.assertRaises(ValueError):self.binding(a)
    def test_candidates_not_auto_identity(self):
        a=self.sub();j=self.lease();self.assertEqual(len(j['local_identity_candidates']),1);self.assertEqual(j['sources'],[])
    def test_unbound_evidence(self):
        a=self.sub();j=self.lease()
        with self.assertRaises(ValueError):s.complete(self.c,j['lease'],[self.item(j,'X.material')])
    def test_fabricated_quote(self):
        a=self.sub();self.binding(a);j=self.lease()
        with self.assertRaises(ValueError):s.complete(self.c,j['lease'],[self.item(j,'X.material',value='Gold')])
    def test_self_approval(self):
        a=self.sub();self.binding(a);j=self.lease()
        with self.assertRaises(ValueError):s.complete(self.c,j['lease'],[{**self.item(j,'X.material'),'approved':True}])
    def test_approved_gate(self):
        a=self.sub(quality='approved',fields=['X.material']);self.binding(a);j=self.lease();s.complete(self.c,j['lease'],[self.item(j,'X.material')]);self.assertEqual(s.result(self.c,a['ticket_id'])['fields'][0]['state'],'waiting_review')
    def test_no_duplicate_lease(self):
        a=self.sub();j=self.lease();self.assertEqual(self.lease()['state'],'no_queued_tasks')
    def test_expired_lease(self):
        a=self.sub();j=self.lease();self.c.execute('UPDATE svc_tasks SET lease_until=0');self.c.commit();j2=self.lease();self.assertNotEqual(j['lease'],j2['lease'])
        with self.assertRaises(ValueError):s.complete(self.c,j['lease'],[self.item(j,'X.material')])
    def test_source_updated(self):
        a=self.sub(fields=['X.material']);self.binding(a);j=self.lease();s.complete(self.c,j['lease'],[self.item(j,'X.material')]);old=s.result(self.c,a['ticket_id']);s.consume_response(self.c,old['response_id'],['test-claim']);self.source.write_text('brand,model,configuration,material,safety\nTestBrand,TestModel,US-A,Glass,Guard fitted\n');self.reg();self.assertEqual(s.result(self.c,a['ticket_id'])['status'],'pending')
        with self.assertRaises(ValueError):s.consume_response(self.c,old['response_id'],['test-claim'])
        self.assertEqual(self.c.execute('SELECT count(*) FROM review_queue WHERE receipt_id=?',(old['response_id'],)).fetchone()[0],1)
    def test_unavailable_reopen(self):
        a=self.sub(fields=['X.power']);j=self.lease();tid=j['tasks'][0]['id'];s.complete(self.c,j['lease'],[{'task_id':tid,'outcome':'unavailable','reason':'no source','attempts':['local search']}]);self.assertEqual(s.result(self.c,a['ticket_id'])['status'],'blocked');self.assertEqual(s.reopen(self.c,tid,'new evidence requested'),'queued')
    def test_conflict(self):
        a=self.sub(fields=['X.material']);self.binding(a);j=self.lease();s.complete(self.c,j['lease'],[self.item(j,'X.material')]);l.add_assertion(self.c,self.r,'X.material','Other','extracted_candidate','fixture','fixture_conflict',{'locator':'test'});self.c.commit();self.assertEqual(s.result(self.c,a['ticket_id'])['fields'][0]['state'],'conflict')
    def test_parser_cache(self):self.assertTrue(s.parse(self.c,'src','csv')['reused'])
    def test_html_parse(self):
        p=self.d/'p.html';p.write_text('<h1>Test</h1><script>do not run</script><p>Housing: Steel</p>');l.register(self.c,'html',p,'test-appliance','US','product_text','tester','2026-12-02',root=self.d);self.c.commit();o=s.parse(self.c,'html','html');self.assertEqual(len(o['record_ids']),2);self.assertNotIn('do not run',str([self.c.execute('SELECT payload FROM records WHERE id=?',(x,)).fetchone()[0] for x in o['record_ids']]))
    def test_notification_fanout(self):
        a=self.sub(fields=['X.material']);b=self.sub(expert='A1',request_key='req-B',fields=['X.material']);self.binding(a);j=self.lease();s.complete(self.c,j['lease'],[self.item(j,'X.material')]);
        for expert,r in [('MI04',a),('A1',b)]:
            n=s.notifications(self.c,expert,'test-appliance','US');self.assertEqual(len(n),1);self.assertEqual(n[0]['response_id'],s.result(self.c,r['ticket_id'])['response_id']);
            with self.assertRaises(ValueError):s.ack(self.c,'MI09',n[0]['id'])
            s.ack(self.c,expert,n[0]['id']);self.assertFalse(s.notifications(self.c,expert,'test-appliance','US'))
    def test_pdf_parser(self):
        fitz = __import__('pytest').importorskip('fitz')
        p=self.d/'fixture.pdf';doc=fitz.open();page=doc.new_page();page.insert_text((50,70),'Fixture only: Steel housing.');page2=doc.new_page();doc.save(p);doc.close();l.register(self.c,'pdf',p,'test-appliance','US','product_text','tester','2026-12-02',root=self.d);self.c.commit();o=s.parse(self.c,'pdf','pdf');self.assertEqual(len(o['record_ids']),1);self.assertIn('page 2:',str(o['notes']));r=self.c.execute('SELECT locator,payload FROM records WHERE id=?',(o['record_ids'][0],)).fetchone();self.assertIn('page:1:block:1',r[0]);self.assertIn('Steel housing',r[1]);self.assertIn('bbox',r[1])
    def test_image_metadata_not_style(self):
        Image = __import__('pytest').importorskip('PIL.Image')
        p=self.d/'fixture.png';Image.new('RGB',(20,30),'white').save(p);l.register(self.c,'img',p,'test-appliance','US','product_image','tester','2026-12-02',root=self.d);self.c.commit();o=s.parse(self.c,'img','image');r=json.loads(self.c.execute('SELECT payload FROM records WHERE id=?',(o['record_ids'][0],)).fetchone()[0]);self.assertEqual(r['state'],'vision_review_required');self.assertEqual((r['width'],r['height']),(20,30));self.assertFalse(self.c.execute('SELECT 1 FROM assertions WHERE record_id=?',(o['record_ids'][0],)).fetchone())
    def test_integrity(self):self.assertEqual(self.c.execute('PRAGMA integrity_check').fetchone()[0],'ok');self.assertFalse(self.c.execute('PRAGMA foreign_key_check').fetchall())

if __name__=='__main__':unittest.main(verbosity=2)
