"""Check a dated research release before its separate substantive review."""
import argparse,json,hashlib
from collections import Counter
from pathlib import Path
from html.parser import HTMLParser
class Anchors(HTMLParser):
    def __init__(self):
        super().__init__();self.ids=[];self.targets=[]
    def handle_starttag(self,tag,attrs):
        props=dict(attrs)
        if props.get('id'):self.ids.append(props['id'])
        if tag=='a' and props.get('href','').startswith('#'):self.targets.append(props['href'][1:])
def hashed(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read_json(path):return json.loads(path.read_text(encoding='utf-8'))
def run(folder):
    folder=Path(folder)
    def read(name):return read_json(folder/name)
    if not (folder/'report_data.json').exists() and (folder/'run.json').exists():
        state=read('policy_state.json'); engine=read('run.json')
        as_of=(engine.get('snapshot') or {}).get('as_of')
        if state.get('schema')!='policy_state/1.0' or not as_of or state.get('as_of')!=as_of:
            raise ValueError('引擎 policy_state 与 run.json 截点不一致')
        return {'status':'passed','scope':'引擎 policy_state 与 run.json','as_of':as_of}
    d=read('report_data.json'); state=read('policy_state.json');a=read('policy_snapshot.json')
    if state['snapshot_id']!=a['snapshot_id'] or hashed(folder/'policy_snapshot.json')!=state['snapshot_sha256']:raise ValueError('政策事实快照与下游状态不一致')
    for ref in state['feeds'].values():
        if hashed(folder/ref['name'])!=ref['sha256']:raise ValueError('下游证据已改变 '+ref['name'])
    if state['claims']!=d['claims']:raise ValueError('发布稿与状态的主张不同')
    claims={v['id']:v for v in d['claims']};figs={f['id']:f for f in d['figures']}
    if len(claims)!=len(d['claims']) or len(figs)!=len(d['figures']):raise ValueError('主张或图号重复')
    for f in figs.values():
        if not f['rows'] or not f['sources'] or not set(f['sources'])<=d['sources'].keys() or any(len(r)!=len(f['columns']) for r in f['rows']):raise ValueError('图表来源或字段 '+f['id'])
    for doc in [d['deep'],d['full']]:
        parser=Anchors();parser.feed((folder/doc).read_text(encoding='utf-8'));keys=set(parser.ids)
        if len(keys)!=len(parser.ids) or set(parser.targets)-keys:raise ValueError('报告索引缺失或重复 '+doc)
        expected=set(d['deep_figures']).union(*(set(v) for v in d['deep_figures'].values())) if doc==d['deep'] else set(claims)|set(figs)|set(d['extras'])
        if not expected<=keys:raise ValueError('缺少读者可见的主张或图表 '+str(expected-keys))
    states=read('states.json'); source_ids={x['id'] for x in states['sources']}
    for event in states['events']:
        if not(event.get('date') or event.get('date_range')) or not event['date_precision'] or not set(event['source_ids'])<=source_ids:raise ValueError('事件缺少日期精度或来源 '+event['id'])
    need=read('needs.json')
    if need['policy_snapshot']['event_sha256']!=hashed(folder/'states.json'):raise ValueError('政策和需求阶段实用不同事件版本')
    return {'status':'passed','scope':'结构、版本、引用和图表完整性','claims':len(claims),'exhibits':len(figs),'events':len(states['events']),'checks':['报告锚点、图表、范围','下游与研究快照指纹','政策阶段与需求实际执行材料一致']}
if __name__=='__main__':
    cli=argparse.ArgumentParser();cli.add_argument('release',type=Path);args=cli.parse_args();print(json.dumps(run(args.release),ensure_ascii=False))
