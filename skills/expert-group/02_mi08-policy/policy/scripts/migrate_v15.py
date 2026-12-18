#!/usr/bin/env python3
"""Parse MI08-A v15 report HTML into a structured snapshot (migration, not re-research)."""
import os,re,json
from bs4 import BeautifulSoup
import argparse
ap=argparse.ArgumentParser(); ap.add_argument('--html',required=True); ap.add_argument('--out',required=True); ap.add_argument('--as-of',default='')
args=ap.parse_args(); f=os.path.basename(args.html)
soup=BeautifulSoup(open(args.html,encoding='utf-8').read(),'html.parser')
T=lambda e:e.get_text(' ',strip=True) if e else ''
def cites(e): return [{'id':a.get_text(strip=True).strip('[]'),'url':a.get('href'),'title':a.get('title')} for a in e.find_all('a',class_='citation')] if e else []
out={'source_report':f,'as_of':args.as_of,'policies':[],'themes':[],'sources':[]}
for sec in soup.find_all('section',class_='policy'):
    p={'policy_id':sec['id'],'name':T(sec.find('h2')),'full_title':T(sec.find('p',class_='fulltitle'))}
    mu=sec.find('p',class_='muted'); p['meta']=T(mu); p['lead']=T(sec.find('p',class_='lead'))
    p['states']={T(d.find('b')):T(d).replace(T(d.find('b')),'',1).strip() for d in sec.select('.six .state')}
    # sections by h3
    cur=None; p['goal']=''; p['clauses']=[]; p['events']=[]; p['forecasts']=[]; p['conflicts']=''; p['coverage']=[]
    for el in sec.children:
        if getattr(el,'name',None)=='h3': cur=T(el); continue
        if not getattr(el,'name',None) or cur is None: continue
        if cur.startswith('公共目标'): p['goal']+=T(el)
        elif cur.startswith('核心条款'):
            for tr in el.select('tbody tr'):
                td=tr.find_all('td')
                if len(td)<3: continue
                c0=td[0]; loc=T(c0.find('small')); title=T(c0).split(loc)[0].strip() if loc else T(c0)
                title=re.sub(r'(\[S?\d+\])+','',title).strip()
                stg=T(td[1].find('small')); content=T(td[1]).replace(stg,'').strip()
                cond_small=T(td[2].find('small')); cond=T(td[2]).replace(cond_small,'').strip()
                p['clauses'].append({'id':f"{p['policy_id']}#R{len(p['clauses'])+1:02d}",'title':title,'locator':loc,'content':content,
                  'stages':stg.replace('涉及环节：','').strip(),'conditions':cond,'status_note':cond_small,'cites':cites(c0)})
        elif cur.startswith('重要事件'):
            for ev in ([el] if 'event' in (el.get('class') or []) else el.select('.event')):
                p['events'].append({'date':T(ev.find(class_='date')),'title':T(ev.find('h4')),'important':'important' in ev.get('class',[]),
                    'text':' '.join(T(x) for x in ev.find_all('p')),'cites':cites(ev)})
        elif cur.startswith('本法未来趋势'):
            if el.name=='h4': p['forecasts'].append({'unit':T(el),'baseline':'','windows':[]})
            elif el.name=='p' and p['forecasts'] and not p['forecasts'][-1]['baseline']: p['forecasts'][-1]['baseline']=T(el)
            elif 'two' in (el.get('class') or []) and p['forecasts']:
                for fc in el.select('.forecast'):
                    rows={T(tr.find_all('td')[0]):T(tr.find_all('td')[1]) for tr in fc.select('tbody tr')}
                    p['forecasts'][-1]['windows'].append({'window':T(fc.find(class_='tag')),'span':T(fc.find('p',class_='muted')),'lead':T(fc.find('p',class_='lead')),**rows})
        elif cur.startswith('冲突'): p['conflicts']+=T(el)+' '
        elif cur.startswith('覆盖审计'):
            for tr in el.select('tbody tr'): p['coverage'].append([T(td) for td in tr.find_all('td')])
            if not el.select('tbody tr') and T(el): p['coverage'].append([T(el)])
    out['policies'].append(p)
# synthesis themes
tr=soup.find('section',id='trends')
if tr:
    for h in tr.find_all('h3'):
        th={'id':h.get('id'),'title':T(h),'windows':[],'synthesis':'','basis':[]}
        el=h.find_next_sibling()
        while el and el.name!='h3':
            if 'two' in (el.get('class') or []):
                for fc in el.select('.forecast'): th['windows'].append({'tag':T(fc.find(class_='tag')),'paras':[T(x) for x in fc.find_all('p')]})
            else:
                tx=T(el)
                if '综合新增认识' in tx: th['synthesis']=tx
                if el.find_all('a'): th['basis']+= [a.get('href','').lstrip('#') for a in el.find_all('a')]
            el=el.find_next_sibling()
        out['themes'].append(th)
src=soup.find('section',id='sources')
srcs=[]
for a in (soup.select('#sources li') or []): srcs.append(T(a))
out['sources_raw']=srcs
json.dump(out,open(args.out,'w',encoding='utf-8'),ensure_ascii=False,indent=1)
print(len(out['policies']), sum(len(p['clauses']) for p in out['policies']), sum(len(p['events']) for p in out['policies']), sum(len(p['forecasts']) for p in out['policies']), len(out['themes']), len(srcs))
for p in out['policies']: print(p['policy_id'],len(p['clauses']),len(p['events']),len(p['forecasts']),list(p['states'].keys())[:2])
