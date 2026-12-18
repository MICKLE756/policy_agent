#!/usr/bin/env python3
"""Render a self-contained, evidence-linked atlas from the A1 contract."""
import base64,html,json,mimetypes,sys
from pathlib import Path
from validate_bundle import validate
from v2_views import views, v21_views

def esc(v):return html.escape(str(v),quote=True)
def lis(xs):return '<ul>'+''.join('<li>'+esc(x)+'</li>' for x in xs)+'</ul>'
def render(d,base):
    check=validate(d,base)
    if not check['ok']:raise ValueError(check['errors'])
    def img(i):
        if i['status']=='missing':return '<figure class="missing"><b>图证待补</b><p>'+esc(i['reason'])+'</p></figure>'
        p=base/i.get('path','');mime=mimetypes.guess_type(p.name)[0] or 'application/octet-stream'
        data=i.get('embedded_data_url') or ('data:'+mime+';base64,'+base64.b64encode(p.read_bytes()).decode())
        return '<figure><img src="'+esc(data)+'" alt="'+esc(i['caption'])+'"><figcaption>'+esc(i['caption'])+'</figcaption></figure>'
    cards=[]
    for c in d['cards']:
        ims=c['images'];photos=''.join(img(i) for i in ims if i['role']!='schematic');schem=''.join(img(i) for i in ims if i['role']=='schematic')
        rows=''.join('<tr>'+''.join('<td>'+esc(x)+'</td>' for x in [q['text'],q['kind'],q['confidence'],q['reason'],', '.join(q['source_ids'])])+'</tr>' for q in c['claims'])
        cards.append('<article id="'+esc(c['id'])+'"><p class="eyebrow">'+esc(c['id'])+' · '+esc(c['prototype_id'])+'</p><h2>'+esc(c['title'])+'</h2><p class="lead">'+esc(c['summary'])+'</p><div class="images">'+photos+'</div><div class="cols"><section><h3>组件与通路</h3>'+lis(c['modules'])+lis(c['paths'])+'</section><section><h3>共性与变体</h3>'+lis(c['variants'])+'<h3>未知与适用边界</h3>'+lis(c['gaps'])+'</section></div>'+schem+'<details><summary>展开证据与置信度</summary><table><thead><tr><th>判断</th><th>性质</th><th>置信度</th><th>理由</th><th>来源</th></tr></thead><tbody>'+rows+'</tbody></table></details></article>')
    protos=''.join('<tr><td>'+esc(p['id'])+'</td><td>'+esc(p['name'])+'</td><td>'+esc(p['definition'])+'</td><td>'+esc(p['confidence'])+'</td></tr>' for p in d['prototypes'])
    samples=''.join('<tr>'+''.join('<td>'+esc(s.get(k,''))+'</td>' for k in ['name','status','signature','confidence'])+'</tr>' for s in d['samples'])
    sources=''.join('<li id="source-'+esc(s['id'])+'"><b>'+esc(s['id'])+'</b> <a href="'+esc(s['url'])+'">'+esc(s['title'])+'</a><br>'+esc(s['locator'])+' · '+esc(s['scope'])+'</li>' for s in d['sources'])
    runs=''.join('<li>'+esc(json.dumps(r,ensure_ascii=False))+'</li>' for r in d['runs'])
    v2=views(d) if str(d.get('schema_version','')).startswith('2') else ''
    if str(d.get('schema_version',''))>='2.1': v2=v21_views(d)+v2
    raw=json.dumps(d,ensure_ascii=False).replace('</','<\\/')
    return '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'''+esc(d['title'])+'''</title><style>
*{box-sizing:border-box}.scroll{overflow-x:auto}.scroll table{min-width:760px}body{margin:0;background:#eef2f5;color:#173047;font:16px/1.65 system-ui,"Noto Sans CJK SC","Microsoft YaHei",sans-serif}main{max-width:1240px;margin:auto;padding:32px 24px}header,article,.panel{background:white;padding:30px;border-radius:18px;margin-bottom:24px}header{background:#17364a;color:white}h1{font-size:32px;line-height:1.25}h2{font-size:25px;margin:4px 0 14px}h3{font-size:17px;color:#177f88}a{color:#147786}header a{color:#a9ecdf}.eyebrow{color:#168a89;font-size:13px;letter-spacing:1px}.lead{font-size:18px}.images{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:16px}figure{margin:0;background:#f8fafb;border:1px solid #dfe8ed;border-radius:12px;padding:16px}img{width:100%;height:320px;object-fit:contain}figcaption{font-size:13px;color:#586d7a;line-height:1.45;margin-top:10px}.cols{display:grid;grid-template-columns:1fr 1fr;gap:24px}table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:10px;border-bottom:1px solid #dde5e9;vertical-align:top}th{background:#edf5f6}details{margin-top:18px}summary{cursor:pointer;color:#147786;font-weight:600}.missing{border:1px dashed #ce9d3c;background:#fff9eb}nav{display:flex;gap:12px;flex-wrap:wrap}li{margin:6px 0}.badge{display:inline-block;background:#e5f2ef;border-radius:20px;padding:3px 12px;color:#136a63}button{padding:8px 14px;border:0;border-radius:8px;cursor:pointer}footer{color:#5e7482;font-size:13px}@media(max-width:700px){.cols{grid-template-columns:1fr}main{padding:14px}header,article,.panel{padding:20px}table{display:block;overflow:auto}}@media print{body{background:white}main{max-width:none;padding:0}article{break-before:page}details,nav,button{display:none}img{height:240px}}
</style><main><header><p>A1 · 行业结构与项目复用</p><h1>'''+esc(d['title'])+'</h1><p>'+esc(d['scope']['text'])+'</p><p>核实日期 '+esc(d['scope']['as_of'])+'</p><nav>'+''.join('<a href="#'+esc(c['id'])+'">'+esc(c['title'])+'</a>' for c in d['cards'])+'''</nav></header>'''+v2+'''<section class="panel"><h2>典型结构目录</h2><p>'''+esc(d['coverage']['summary'])+'</p><table><tr><th>ID</th><th>结构</th><th>定义</th><th>置信度</th></tr>'+protos+'</table><h3>覆盖缺口</h3>'+lis(d['coverage']['gaps'])+'</section>'+''.join(cards)+'<section class="panel"><h2>样本与来源</h2><details><summary>轻量样本表</summary><table><tr><th>产品</th><th>状态</th><th>结构签名</th><th>置信度</th></tr>'+samples+'</table></details><details><summary>原始来源与适用范围</summary><ol>'+sources+'</ol></details><details><summary>实际节点记录</summary><ul>'+runs+'</ul></details><button onclick="downloadData()">下载结构化数据</button></section><footer>置信度是限定陈述的证据判断，不是校准概率。专利参考不证明商业产品采用。</footer></main><script id="bundle" type="application/json">'+raw+'''</script><script>function downloadData(){const b=new Blob([document.getElementById('bundle').textContent],{type:'application/json'});const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='structure-library.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)}</script></html>'''

if __name__=='__main__':
    p=Path(sys.argv[1]);out=Path(sys.argv[2]);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(render(json.loads(p.read_text()),p.parent));print(out)
