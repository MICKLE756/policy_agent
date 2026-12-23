#!/usr/bin/env python3
import argparse,json
from pathlib import Path
from playwright.sync_api import sync_playwright

def check(p,sizes):
 rows=[]
 with sync_playwright() as pw:
  launch={'headless':True,'args':['--no-sandbox','--disable-dev-shm-usage']}
  chrome=__import__('os').environ.get('CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/bin/chromium').is_file() else None)
  if chrome: launch['executable_path']=chrome
  b=pw.chromium.launch(**launch)
  for w,h in sizes:
   page=b.new_page(viewport={'width':w,'height':h},device_scale_factor=1);errors=[];network=[]
   page.on('pageerror',lambda err:errors.append(str(err)))
   page.on('request',lambda req:network.append(req.url) if req.url.startswith(('http://','https://')) else None)
   page.set_content(p.read_text(encoding='utf-8'),wait_until='load',timeout=30000)
   page.evaluate("document.querySelectorAll('[data-plot]').forEach(renderPlot)")
   page.wait_for_function("[...document.querySelectorAll('[data-plot]')].every(el=>el.querySelector('.main-svg') || el.dataset.error)",timeout=20000)
   report=page.evaluate('''()=>({width:innerWidth,documentWidth:document.documentElement.scrollWidth,plots:document.querySelectorAll('[data-plot]').length,rendered:document.querySelectorAll('[data-plot].js-plotly-plot').length,failed:[...document.querySelectorAll('[data-error]')].map(e=>[e.dataset.plot,e.dataset.error]),overflow:[...document.querySelectorAll('.cv-component,.cv-plot')].filter(x=>x.getBoundingClientRect().right>innerWidth+2 || x.getBoundingClientRect().left< -2).map(x=>x.id||x.dataset.plot),images:[...document.images].every(i=>i.complete&&i.naturalWidth>0)})''')
   if page.locator('#search').count():
    page.locator('#search').fill('温场');report['search_result']=int(page.locator('#visible-count').inner_text());page.locator('#search').fill('');page.locator('button[data-group="G06"]').click();report['category_count']=int(page.locator('#visible-count').inner_text());page.locator('button[data-group="all"]').click();report['reset_count']=int(page.locator('#visible-count').inner_text())
   report.update(file=p.name,viewport=f'{w}×{h}',errors=errors,external_requests=network)
   rows.append(report);print(json.dumps(report,ensure_ascii=False),flush=True)
   if w==1440 and page.locator('#DEMO-contour').count():page.locator('#DEMO-contour').screenshot(path=str(Path(__file__).resolve().parents[1]/'evals/contour_desktop.png'),timeout=10000)
   if w==390 and page.locator('#DEMO-dumbbell').count():page.locator('#DEMO-dumbbell').screenshot(path=str(Path(__file__).resolve().parents[1]/'evals/dumbbell_mobile.png'),timeout=10000)
   page.close()
  b.close()
 return rows
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('paths',nargs='+');p.add_argument('--output',required=True);a=p.parse_args();out=[]
 for f in a.paths:out+=check(Path(f),[(1440,900),(390,844)])
 Path(a.output).write_text(json.dumps(out,ensure_ascii=False,indent=2));assert all(r['plots']==r['rendered'] and not r['failed'] and not r['errors'] and not r['overflow'] and not r['external_requests'] and r['images'] and r['documentWidth']<=r['width']+2 for r in out)
