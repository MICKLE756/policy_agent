#!/usr/bin/env python3
"""Offline, source-bound visualization renderer. No data collection or inference."""
from pathlib import Path
import json, math, html, re, argparse, itertools
import plotly.graph_objects as go
from plotly.offline import get_plotlyjs
from plotly.utils import PlotlyJSONEncoder
BASE=Path(__file__).resolve().parents[1]
PALETTE=['#00645f','#8ea9b1','#b98b50','#7c829c','#a65e4c','#8eaa84','#c4a8bc']
REG=json.loads((BASE/'references/component_registry.json').read_text(encoding='utf-8'))
KINDS={r['id']:r for r in REG}
e=lambda x:html.escape(str(x),quote=True)
def req(b,m):
 if not b: raise ValueError(m)
def num(x):return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)
def nums(v,nonneg=False):
 req(isinstance(v,list) and len(v)>0 and all(num(x) and (not nonneg or x>=0) for x in v),'numeric array required');return v
def textlist(v):
 req(isinstance(v,list) and v and all(isinstance(x,str) and x.strip() for x in v),'nonempty label list required');return v
def same(*v):req(len(set(map(len,v)))==1,'array length mismatch')
def fmt(v):return f'{v:,.4f}'.rstrip('0').rstrip('.') if isinstance(v,float) else f'{v:,}' if num(v) else str(v)
def lab(s):return e(s)
def table(headers,rows):
 textlist(headers);req(isinstance(rows,list) and all(isinstance(r,list) and len(r)==len(headers) for r in rows),'invalid table rows')
 return '<div class="cv-tablewrap"><table class="cv-table"><thead><tr>'+''.join('<th scope="col">'+e(h)+'</th>' for h in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+e(x)+'</td>' for x in r)+'</tr>' for r in rows)+'</tbody></table></div>'
def stats(items):
 req(isinstance(items,list) and items,'items required')
 return '<div class="cv-stats">'+''.join(f'<div class="cv-stat"><div class="cv-value">{e(i["value"])}</div><div class="cv-label">{e(i["label"])}</div><div class="cv-small">{e(i.get("detail",""))}</div></div>' for i in items)+'</div>'
def cells(items):
 req(isinstance(items,list) and items,'items required')
 return '<div class="cv-stats">'+''.join(f'<div class="cv-cell"><b>{e(i["label"])}</b><p>{e(i["detail"])}</p><span class="cv-small">{e(i.get("basis",""))}</span></div>' for i in items)+'</div>'
def timeline(items):
 req(isinstance(items,list) and items,'timeline items required')
 return '<div class="cv-timeline">'+''.join(f'<div class="cv-event"><b>{e(i["date"])}</b><strong>{e(i["label"])}</strong><p>{e(i["detail"])}</p></div>' for i in items)+'</div>'
def flow(steps):
 req(isinstance(steps,list) and len(steps)>=2 and all(isinstance(i,str) and i.strip() for i in steps),'steps invalid')
 return '<div class="cv-path">'+'<span class="cv-arrow" aria-hidden="true">→</span>'.join(f'<div class="cv-node">{e(s)}</div>' for s in steps)+'</div>'
def tree(node,depth=0):
 req(depth<12 and isinstance(node,dict) and node.get('label'),'invalid tree')
 title=e(node['label']);note=e(node.get('detail',''));children=node.get('children',[]);req(isinstance(children,list),'children must be list')
 if not children:return f'<div class="cv-tree-leaf"><b>{title}</b><div class="cv-small">{note}</div></div>'
 return f'<details {"open" if depth<2 else ""}><summary>{title}</summary><div class="cv-tree"><p class="cv-small">{note}</p>'+''.join(tree(c,depth+1) for c in children)+'</div></details>'
def dag(d):
 nodes=d['nodes'];edges=d['edges'];req(nodes and edges,'nodes/edges required');ids={n['id'] for n in nodes};req(len(ids)==len(nodes),'duplicate node')
 req(all(isinstance(n.get('level'),int) and n['level']>=0 for n in nodes),'level required')
 req(all(a['from'] in ids and a['to'] in ids and a['from']!=a['to'] and a.get('status') and a.get('label') for a in edges),'edge endpoint/status invalid')
 levels=sorted(set(n['level'] for n in nodes));req(len(levels)<=5,'max 5 levels for diagram; split graph');names={n['id']:n['label'] for n in nodes};lv={n['id']:n['level'] for n in nodes}
 req(all(lv[a['from']]<lv[a['to']] for a in edges),'DAG edges must progress through levels')
 groups=[[n for n in nodes if n['level']==l] for l in levels];req(max(map(len,groups))<=5,'split dense graph')
 # Layer view is legible on phones; edge table conveys exact relations, never an inferred arrow.
 W=760; H=max(235,92*max(map(len,groups))); nw=min(142, (W-55)/len(groups)-14); nh=50
 pos={}
 for j,group in enumerate(groups):
  for i,n in enumerate(group):pos[n['id']]=(25+j*(W-50-nw)/max(1,len(groups)-1), (i+.5)*H/len(group)-nh/2)
 # Stable layered SVG; textual edge table retains labels and evidence statuses.
 out=[f'<svg viewBox="0 0 {W} {H}" class="cv-dag-svg" role="img" aria-label="层级关系图，具体边见下表">']
 for a in edges:
  x,y=pos[a['from']];u,v=pos[a['to']];x+=nw;y+=nh/2;v+=nh/2;dash=' stroke-dasharray="5 4"' if ('待' in a['status'] or '假' in a['status']) else '';out.append(f'<path d="M {x},{y} C {(x+u)/2},{y} {(x+u)/2},{v} {u-6},{v}" stroke="#81a69a" stroke-width="2" fill="none"{dash}/><polygon points="{u},{v} {u-8},{v-4} {u-8},{v+4}" fill="#81a69a"/>')
 for n in nodes:
  x,y=pos[n['id']];label=n['label'];req(len(label)<=30,'long node label: use shorter label and details');lines=[label[i:i+10] for i in range(0,len(label),10)];out.append(f'<rect x="{x}" y="{y}" width="{nw}" height="{nh}" rx="7" fill="#eef4f0" stroke="#a8c3b8"/>');out.extend(f'<text x="{x+nw/2}" y="{y+nh/2+(i-(len(lines)-1)/2)*13+4}" text-anchor="middle">{e(line)}</text>' for i,line in enumerate(lines))
 out.append('</svg>');body=''.join(out)
 return body+'<div class="cv-small">逐边关系与证据状态</div>'+table(['起点','关系','终点','状态'],[[names[a['from']],a['label'],names[a['to']],a['status']] for a in edges])
def pairs(items):
 req(isinstance(items,list) and items,'pairs required');parts=[]
 for i in items:
  req(num(i['start']) and num(i['end']),'pair numeric required');unit=i['unit']
  parts.append(f'<b>{e(i["label"])}</b><div class="cv-pair"><div><div class="cv-small">{e(i["start_label"])}</div><div class="cv-value">{e(fmt(i["start"])+unit)}</div></div><div class="cv-arrow">→</div><div><div class="cv-small">{e(i["end_label"])}</div><div class="cv-value">{e(fmt(i["end"])+unit)}</div><div class="cv-small">{e(i.get("delta",""))}</div></div></div>')
 return ''.join(parts)
def matrix(d):
 cols=textlist(d['columns']);rows=textlist(d['rows']);z=d['values'];same(rows,z);req(all(len(r)==len(cols) and all(v is None or num(v) for v in r) for r in z),'matrix invalid');vs=[v for r in z for v in r if v is not None];lo,hi=d.get('scale',[min(vs,default=0),max(vs,default=1)]);req(num(lo) and num(hi) and lo<=hi and all(lo<=v<=hi for v in vs),'matrix scale invalid')
 return '<div class="cv-tablewrap"><table class="cv-table cv-matrix"><thead><tr><th scope="col">'+e(d.get('row_label','对象'))+'</th>'+''.join(f'<th scope="col">{e(c)}</th>' for c in cols)+'</tr></thead><tbody>'+''.join(f'<tr><th scope="row">{e(r)}</th>'+''.join('<td class="cv-heat" style="background:rgba(0,100,95,'+str(0 if v is None else round(.08+.32*(v-lo)/(hi-lo or 1),3))+')">'+('未知' if v is None else e(fmt(v)))+'</td>' for v in vals)+'</tr>' for r,vals in zip(rows,z))+'</tbody></table></div>'
def series(d,nonneg=False,allow_null=False):
 labels=textlist(d['labels']);ss=d['series'];req(isinstance(ss,list) and ss and len(ss)<=12,'series required');
 for s in ss:
  req(isinstance(s.get('label'),str) and s['label'],'series label');v=s['values'];same(labels,v)
  if allow_null:req(any(num(x) for x in v) and all(x is None or (num(x) and (not nonneg or x>=0)) for x in v),'series invalid')
  else:nums(v,nonneg)
 return labels,ss
def chart(k,d):
 f=go.Figure();unit=d.get('unit','');req(isinstance(unit,str),'unit must be text');x_title=d.get('x_label','');y_title=d.get('y_label',unit);cat=False
 if k in {'bar','lollipop','pareto'}:
  labels=textlist(d['labels']);v=nums(d['values'],k=='pareto');same(labels,v)
  if k=='pareto':
   req(sum(v)>0,'pareto needs positive total');z=sorted(zip(labels,v),key=lambda x:-x[1]);labels,v=map(list,zip(*z));cum=[100*x/sum(v) for x in itertools.accumulate(v)]
   f.add_bar(x=labels,y=v,name='数量',marker_color=PALETTE[0]);f.add_scatter(x=labels,y=cum,mode='lines+markers',name='累计占比',yaxis='y2',marker_color=PALETTE[2]);f.update_layout(yaxis2=dict(overlaying='y',side='right',range=[0,105],ticksuffix='%'),yaxis=dict(rangemode='tozero'))
  elif k=='bar':f.add_bar(y=labels[::-1],x=v[::-1],orientation='h',marker_color=PALETTE[0],text=[fmt(x)+unit for x in v[::-1]],textposition='auto');f.update_xaxes(rangemode='tozero',title=unit);f.update_yaxes(automargin=True)
  else:
   for l,x in zip(labels,v):f.add_scatter(x=[0,x],y=[l,l],mode='lines+markers',line=dict(color=PALETTE[1],width=3),marker=dict(color=[PALETTE[1],PALETTE[0]],size=[1,10]),showlegend=False,hovertemplate=f'{e(l)}: %{{x}}{e(unit)}<extra></extra>')
   f.update_xaxes(rangemode='tozero',title=unit);f.update_yaxes(autorange='reversed')
 elif k in {'grouped_bar','stacked_bar','percent_stacked','line','area','stacked_area','indexed_line'}:
  labels,ss=series(d,k in {'stacked_bar','percent_stacked','area','stacked_area'},k=='line');tot=[sum(s['values'][i] for s in ss) for i in range(len(labels))] if k=='percent_stacked' else None
  if k in {'stacked_bar','percent_stacked','stacked_area'}:req(d.get('denominator'),'composition denominator required')
  if k=='percent_stacked':req(all(t>0 for t in tot),'empty composition');unit='%';y_title='占比 (%)'
  for j,s in enumerate(ss):
   v=s['values'];raw=v
   if k=='indexed_line':req(v[0]>0 and all(x>=0 for x in v),'index base positive');v=[x/v[0]*100 for x in v];y_title='首期=100'
   if k=='percent_stacked':v=[100*x/t for x,t in zip(v,tot)]
   if k in {'grouped_bar','stacked_bar','percent_stacked'}:f.add_bar(x=labels,y=v,name=s['label'],marker_color=PALETTE[j%len(PALETTE)],customdata=raw,hovertemplate='%{x}<br>%{y:.2f}'+unit+'<br>原始值 %{customdata}<extra>%{fullData.name}</extra>')
   else:
    if k=='area':req(len(ss)==1,'area requires one series; use stacked_area for composition')
    f.add_scatter(x=labels,y=v,customdata=raw,name=s['label'],mode='lines+markers' if k in {'line','indexed_line'} else 'lines',connectgaps=False,fill='tozeroy' if k=='area' else None,stackgroup='one' if k=='stacked_area' else None,line=dict(color=PALETTE[j%len(PALETTE)],width=2.8))
  if k in {'grouped_bar','stacked_bar','percent_stacked'}:f.update_layout(barmode='group' if k=='grouped_bar' else 'stack',bargap=.22);f.update_yaxes(rangemode='tozero')
  if k=='percent_stacked':f.update_yaxes(range=[0,100],ticksuffix='%')
  if k in {'line','area','stacked_area','indexed_line'}:f.update_xaxes(type=d.get('x_type','category'))
 elif k in {'dumbbell','slope'}:
  labels=textlist(d['labels']);a=nums(d['start']);b=nums(d['end']);same(labels,a,b);ends=textlist(d['periods']);req(len(ends)==2,'two periods required')
  for j,(l,x,y) in enumerate(zip(labels,a,b)):
   f.add_scatter(x=[x,y] if k=='dumbbell' else ends,y=[l,l] if k=='dumbbell' else [x,y],mode='lines+markers',name=l,showlegend=k=='slope',line=dict(color=PALETTE[j%len(PALETTE)],width=3),marker=dict(size=10,symbol=['circle','diamond']),hovertemplate=f'{e(l)}<br>%{{x}}, %{{y}}<extra></extra>')
  if k=='dumbbell':f.update_xaxes(title=unit);f.update_yaxes(autorange='reversed');f.add_annotation(xref='paper',yref='paper',x=0,y=1.08,text=f'圆点：{e(ends[0])} · 菱形：{e(ends[1])}',showarrow=False)
 elif k=='bullet':
  labels=textlist(d['labels']);actual=nums(d['actual'],True);target=nums(d['target'],True);same(labels,actual,target);f.add_bar(y=labels[::-1],x=target[::-1],orientation='h',name='目标',marker_color='#dbe6e0',width=.64);f.add_bar(y=labels[::-1],x=actual[::-1],orientation='h',name='实测',marker_color=PALETTE[0],width=.30);f.add_scatter(y=labels[::-1],x=target[::-1],mode='markers',marker=dict(symbol='line-ns',size=24,color=PALETTE[2],line=dict(width=2,color=PALETTE[2])),name='目标值');f.update_layout(barmode='overlay');f.update_xaxes(rangemode='tozero',title=unit)
 elif k=='band_line':
  x=textlist(d['labels']);v=nums(d['values']);lo=nums(d['lower']);hi=nums(d['upper']);same(x,v,lo,hi);req(all(a<=b<=c for a,b,c in zip(lo,v,hi)),'interval bounds');req(d.get('interval_label'),'interval type required');f.add_scatter(x=x,y=lo,mode='lines',line=dict(width=0),showlegend=False,hoverinfo='skip');f.add_scatter(x=x,y=hi,mode='lines',fill='tonexty',fillcolor='rgba(0,100,95,0.17)',line=dict(width=0),name=d['interval_label']);f.add_scatter(x=x,y=v,mode='lines+markers',line=dict(color=PALETTE[0],width=3),name='估计值');f.update_xaxes(type=d.get('x_type','category'))
 elif k=='donut':
  x=textlist(d['labels']);v=nums(d['values'],True);same(x,v);req(sum(v)>0 and d.get('denominator'),'whole denominator required');f.add_pie(labels=x,values=v,hole=.5,sort=False,textinfo='label+percent',marker_colors=PALETTE,hovertemplate='%{label}: %{value}<br>%{percent}<extra></extra>')
 elif k in {'treemap','sunburst'}:
  labels=textlist(d['labels']);ids=textlist(d['ids']);parents=d['parents'];v=nums(d['values'],True);same(labels,ids,parents,v);req(len(set(ids))==len(ids) and sum(p=='' for p in parents)==1,'one unique root required');mp=dict(zip(ids,parents));vp=dict(zip(ids,v));req(all(p=='' or p in mp for p in parents),'parent invalid');
  for i in ids:
   seen=set();a=i
   while a:
    req(a not in seen,'hierarchy cycle');seen.add(a);a=mp[a]
   sub=[vp[z] for z,p in mp.items() if p==i];req(not sub or abs(sum(sub)-vp[i])<1e-7*max(1,vp[i]),'parent total differs from children')
  req(d.get('denominator'),'hierarchy denominator required');cls=go.Treemap if k=='treemap' else go.Sunburst;f.add_trace(cls(labels=labels,ids=ids,parents=parents,values=v,branchvalues='total',marker_colors=PALETTE[:1]+[PALETTE[(i%6)+1] for i in range(len(v)-1)]))
 elif k=='waterfall':
  x=textlist(d['labels']);v=nums(d['values']);meas=d['measure'];same(x,v,meas);req(all(m in {'absolute','relative','total'} for m in meas) and meas[0]=='absolute','invalid waterfall measures');req(all(y==0 for m,y in zip(meas,v) if m=='total'),'total rows must be zero; renderer calculates');f.add_waterfall(x=x,y=v,measure=meas,text=[fmt(a) if m!='total' else '合计' for m,a in zip(meas,v)],textposition='outside',increasing_marker_color=PALETTE[0],decreasing_marker_color=PALETTE[4],totals_marker_color=PALETTE[1],connector_line_color='#9cb0a7');f.update_yaxes(rangemode='tozero')
 elif k=='sankey':
  labels=textlist(d['labels']);s=d['source'];t=d['target'];v=nums(d['values'],True);same(s,t,v);req(all(isinstance(i,int) and 0<=i<len(labels) for i in s+t) and all(a!=b for a,b in zip(s,t)) and all(a>0 for a in v) and d.get('denominator'),'invalid flow / denominator');f.add_sankey(node=dict(label=labels,pad=18,thickness=16,color=[PALETTE[i%len(PALETTE)] for i in range(len(labels))]),link=dict(source=s,target=t,value=v,color='rgba(90,146,132,.29)'),valueformat=',.2f',valuesuffix=unit)
 elif k=='funnel':
  x=textlist(d['labels']);v=nums(d['values'],True);same(x,v);req(v[0]>0 and all(a>=b for a,b in zip(v,v[1:])) and d.get('denominator'),'ordered cohort required');f.add_funnel(y=x,x=v,textinfo='value+percent initial',marker_color=PALETTE[0]);f.update_xaxes(rangemode='tozero')
 elif k in {'histogram','box','violin','ecdf'}:
  ss=d['samples'];req(isinstance(ss,list) and ss,'raw sample arrays required')
  for j,s in enumerate(ss):
   v=nums(s['values']);n=s['label'];col=PALETTE[j%len(PALETTE)];req(len(v)>=2,'at least two samples')
   if k=='histogram':f.add_histogram(x=v,name=n,opacity=.64,marker_color=col,xbins=d.get('bins'),histnorm=d.get('histnorm',''))
   elif k=='box':f.add_box(y=v,name=n,boxpoints='outliers',marker_color=col)
   elif k=='violin':req(len(v)>=5,'violin needs at least 5; adequacy still needs review');f.add_violin(y=v,name=n,box_visible=True,meanline_visible=True,points='all',marker_color=col,line_color=col)
   else:v=sorted(v);f.add_scatter(x=v,y=[(i+1)/len(v)*100 for i in range(len(v))],mode='lines',line=dict(shape='hv',color=col,width=3),name=n);f.update_yaxes(range=[0,100],ticksuffix='%')
  if k=='histogram':f.update_layout(barmode='overlay');f.update_yaxes(rangemode='tozero',title=d.get('histnorm') or '频数')
 elif k=='interval':
  labels=textlist(d['labels']);v=nums(d['values']);lo=nums(d['lower']);hi=nums(d['upper']);same(labels,v,lo,hi);req(all(a<=b<=c for a,b,c in zip(lo,v,hi)) and d.get('interval_label'),'interval invalid');f.add_scatter(y=labels,x=v,mode='markers',marker=dict(color=PALETTE[0],size=9),error_x=dict(type='data',symmetric=False,array=[c-b for b,c in zip(v,hi)],arrayminus=[b-a for a,b in zip(lo,v)],color=PALETTE[0],thickness=2),name=d['interval_label']);f.update_xaxes(title=unit);f.update_yaxes(autorange='reversed')
 elif k in {'scatter','bubble','quadrant'}:
  pts=d['points'];req(isinstance(pts,list) and pts and all(num(p['x']) and num(p['y']) for p in pts),'point invalid');x=[p['x'] for p in pts];y=[p['y'] for p in pts];labels=[p['label'] for p in pts];size=12
  if k=='bubble':size=nums([p['size'] for p in pts],True);req(max(size)>0 and d.get('size_label'),'bubble size unit required')
  f.add_scatter(x=x,y=y,text=labels,mode='markers+text' if len(pts)<=10 else 'markers',textposition='top center',marker=dict(color=PALETTE[0],size=size,sizemode='area' if k=='bubble' else 'diameter',sizeref=2*max(size)/42**2 if k=='bubble' else 1,opacity=.7,line=dict(width=1,color='#fff')),customdata=[p.get('size','') for p in pts],hovertemplate='%{text}<br>x=%{x}<br>y=%{y}'+('<br>'+e(d['size_label'])+': %{customdata}' if k=='bubble' else '')+'<extra></extra>')
  if k=='quadrant':req(num(d['x_cut']) and num(d['y_cut']) and d.get('threshold_basis'),'quadrant threshold basis required');f.add_vline(x=d['x_cut'],line_dash='dot',line_color='#b98b50');f.add_hline(y=d['y_cut'],line_dash='dot',line_color='#b98b50')
 elif k in {'heatmap','correlation'}:
  x=textlist(d['columns']);y=textlist(d['rows']);z=d['values'];same(y,z);req(all(len(r)==len(x) and all(v is None or num(v) for v in r) for r in z),'heatmap invalid');opts={}
  if k=='correlation':req(x==y and all(v is None or -1<=v<=1 for r in z for v in r) and all(z[i][j]==z[j][i] for i in range(len(x)) for j in range(len(x))) and d.get('method'),'correlation matrix invalid');opts=dict(zmin=-1,zmax=1,zmid=0,colorscale=[[0,'#ad644d'],[.5,'#faf9f4'],[1,'#00645f']])
  else:opts=dict(colorscale=[[0,'#f4f6f2'],[1,'#00645f']]);
  f.add_heatmap(x=x,y=y,z=z,text=[[('未知' if v is None else fmt(v)) for v in r] for r in z],texttemplate='%{text}',hoverongaps=False,**opts);f.update_yaxes(autorange='reversed')
 elif k=='radar':
  labels,ss=series(d,True);req(len(labels)>=3 and d.get('scale_basis') and all(v<=100 for z in ss for v in z['values']),'radar requires normalized 0–100 scores and scale basis');
  for j,z in enumerate(ss):f.add_scatterpolar(r=z['values']+[z['values'][0]],theta=labels+[labels[0]],fill='toself',opacity=.55,name=z['label'],line=dict(color=PALETTE[j%len(PALETTE)],width=2.5))
  f.update_layout(polar=dict(radialaxis=dict(range=[0,100],visible=True),bgcolor='#fffefa'))
 elif k=='control_chart':
  x=textlist(d['labels']);v=nums(d['values']);same(x,v);a,b,c=d['lower'],d['center'],d['upper'];req(all(num(i) for i in [a,b,c]) and a<b<c and d.get('limit_basis'),'control limits invalid or missing baseline');
  f.add_scatter(x=x,y=v,mode='lines+markers',name='测量',line=dict(color=PALETTE[0],width=2.5),marker=dict(color=[PALETTE[4] if y<a or y>c else PALETTE[0] for y in v],size=8));
  for y,l,col in [(a,'LCL',PALETTE[4]),(b,'CL',PALETTE[1]),(c,'UCL',PALETTE[4])]:f.add_scatter(x=[x[0],x[-1]],y=[y,y],mode='lines',line=dict(dash='dash',color=col,width=1.5),name=l)
  f.update_xaxes(type='category')
 elif k=='contour':
  x=nums(d['x']);y=nums(d['y']);z=d['values'];same(y,z);req(len(x)>=2 and len(y)>=2 and all(b>a for a,b in zip(x,x[1:])) and all(b>a for a,b in zip(y,y[1:])) and all(len(r)==len(x) and all(num(v) for v in r) for r in z) and d.get('grid_basis'),'contour needs complete regular observed grid and grid basis');
  f.add_contour(x=x,y=y,z=z,colorscale=[[0,'#e2ece6'],[.5,'#68a69b'],[1,'#b16b45']],contours=dict(showlabels=True,labelfont=dict(size=11,color='#172a35')),colorbar=dict(title=unit),hovertemplate='x=%{x}<br>y=%{y}<br>z=%{z}<extra></extra>');y_title=d.get('y_label','y');f.update_xaxes(range=[min(x),max(x)],constrain='domain');f.update_yaxes(range=[min(y),max(y)],scaleanchor='x',scaleratio=1,constrain='domain')
 elif k=='small_multiples':
  from plotly.subplots import make_subplots
  labels,ss=series(d,allow_null=True);req(2<=len(ss)<=6 and d.get('comparison_basis'),'2–6 comparable series required');f=make_subplots(rows=len(ss),cols=1,shared_xaxes=True,shared_yaxes=True,vertical_spacing=.065,subplot_titles=[z['label'] for z in ss]);vs=[v for z in ss for v in z['values'] if num(v)]
  ref=d.get('reference')
  if ref is not None:
   req(isinstance(ref,dict) and isinstance(ref.get('label'),str) and ref['label'].strip() and ref['label'] not in [z['label'] for z in ss] and isinstance(ref.get('basis'),str) and ref['basis'].strip(),'reference label/basis required, distinct from series')
   rv=ref.get('values');req(isinstance(rv,list) and len(rv)==len(labels) and all(v is None or num(v) for v in rv) and any(num(v) for v in rv),'reference must have matched time points and at least one numeric value');vs.extend(v for v in rv if num(v))
  req(bool(vs),'small multiples require measured values');lo,hi=min(vs),max(vs);pad=max((hi-lo)*.12,0.01)
  for j,z in enumerate(ss,1):
   f.add_trace(go.Scatter(x=labels,y=z['values'],mode='lines+markers',connectgaps=False,name=z['label'],showlegend=False,line=dict(color=PALETTE[0],width=2.5)),row=j,col=1)
   if ref is not None:f.add_trace(go.Scatter(x=labels,y=ref['values'],mode='lines',connectgaps=False,name=ref['label'],legendgroup='reference',showlegend=(j==1),line=dict(color='#667b82',width=1.7,dash='dash')),row=j,col=1)
   f.update_yaxes(range=[lo-pad,hi+pad],row=j,col=1);f.update_xaxes(type=d.get('x_type','category'),row=j,col=1)
 elif k=='parallel_coordinates':
  dims=d['dimensions'];pts=d['records'];req(3<=len(dims)<=8 and pts and all(num(x['min']) and num(x['max']) and x['min']<x['max'] and x.get('label') for x in dims),'explicit comparable dimension ranges required');labels=[x['label'] for x in dims]
  for j,r in enumerate(pts):
   v=nums(r['values']);same(v,dims);req(all(a['min']<=x<=a['max'] for a,x in zip(dims,v)),'point outside declared axis range');f.add_scatter(x=labels,y=[100*(x-a['min'])/(a['max']-a['min']) for a,x in zip(dims,v)],mode='lines+markers',name=r['label'],customdata=[fmt(x)+' '+a.get('unit','') for x,a in zip(v,dims)],hovertemplate='%{x}: %{customdata}<extra>%{fullData.name}</extra>',line=dict(color=PALETTE[j%len(PALETTE)],width=2))
  f.update_yaxes(range=[0,100],title='各维声明范围内的位置 (%)');f.update_xaxes(type='category',tickangle=-20)
 elif k=='calendar_heatmap':
  from datetime import date,timedelta
  dates=d['dates'];v=nums(d['values'],True);same(dates,v);ds=[date.fromisoformat(x) for x in dates];req(len(set(ds))==len(ds) and len(ds)<=366,'unique dates, up to 366');start=min(ds)-timedelta(days=min(ds).weekday());n=(max(ds)-start).days//7+1;z=[[None]*n for _ in range(7)];tips=[['']*n for _ in range(7)]
  for x,y in zip(ds,v):j=(x-start).days//7;i=x.weekday();z[i][j]=y;tips[i][j]=x.isoformat()
  f.add_heatmap(x=[(start+timedelta(weeks=i)).isoformat() for i in range(n)],y=['周一','周二','周三','周四','周五','周六','周日'],z=z,customdata=tips,colorscale=[[0,'#f2f5f0'],[1,'#00645f']],hoverongaps=False,hovertemplate='%{customdata}<br>%{z}'+unit+'<extra></extra>',colorbar=dict(title=unit));f.update_yaxes(autorange='reversed');f.update_xaxes(nticks=7,type='category')
 elif k=='gantt':
  from datetime import date
  items=d['items'];req(items,'gantt requires items');starts=[];dur=[];labels=[]
  for i in items:
   a=date.fromisoformat(i['start']);b=date.fromisoformat(i['end']);req(b>a,'gantt end after start');starts.append(a.isoformat());dur.append((b-a).days*86400000);labels.append(i['label'])
  f.add_bar(y=labels,x=dur,base=starts,orientation='h',marker_color=PALETTE[0],customdata=[[i['start'],i['end']] for i in items],hovertemplate='%{y}<br>%{customdata[0]} 至 %{customdata[1]}<extra></extra>');f.update_xaxes(type='date');f.update_yaxes(autorange='reversed')
 else:raise ValueError('unknown chart '+k)
 f.update_layout(template='plotly_white',autosize=True,colorway=PALETTE,paper_bgcolor='#fffefa',plot_bgcolor='#fffefa',font=dict(family='Noto Sans CJK SC, PingFang SC, Microsoft YaHei, sans-serif',size=12,color='#172a35'),margin=dict(l=42,r=36,t=24,b=55),legend=dict(orientation='h',yanchor='top',y=-.20,x=0,font=dict(size=11)),hoverlabel=dict(namelength=-1),showlegend=(len(f.data)>1 or k in {'donut','sankey'}),uirevision=False)
 f.update_xaxes(automargin=True,showgrid=False,zerolinecolor='#c9d5ce');f.update_yaxes(automargin=True,gridcolor='#e6ebe7',zerolinecolor='#c9d5ce')
 if k in {'line','area','stacked_area','indexed_line'} and d.get('domain') is None:f.update_yaxes(rangemode='tozero')
 if d.get('domain') is not None:
  req(k in {'line','area','band_line','indexed_line'},'explicit domain only for trend axes');lo,hi=d['domain'];req(num(lo) and num(hi) and lo<hi,'invalid axis domain')
  vals=[x for trace in f.data if getattr(trace,'y',None) is not None for x in trace.y if num(x)];req(all(lo<=x<=hi for x in vals),'domain excludes observed values');req(lo==0 or d.get('axis_note'),'nonzero explicit axis needs note');f.update_yaxes(range=[lo,hi])
 if x_title:f.update_xaxes(title=x_title)
 if y_title and k not in {'bar','lollipop','dumbbell','bullet','interval','gantt','heatmap','correlation','histogram','ecdf'}:f.update_yaxes(title=y_title)
 return f
CHARTS={r['id'] for r in REG if r['implementation']=='plotly'}
def native(k,d):
 if k=='kpi':return stats(d['items'])
 if k=='pairs':return pairs(d['items'])
 if k=='timeline':return timeline(d['items'])
 if k=='flow':return flow(d['steps'])
 if k=='causal_dag':return dag(d)
 if k=='tree':return '<div class="cv-tree">'+tree(d['root'])+'</div>'
 if k=='architecture':
  req(d['layers'],'layers required');return '<div class="cv-layers">'+''.join('<div class="cv-layer"><b>'+e(l['label'])+'</b>'+''.join('<span>'+e(i)+'</span>' for i in textlist(l['items']))+'</div>' for l in d['layers'])+'</div>'
 if k=='fishbone':
  req(d['effect'] and d['branches'] and len(d['branches'])<=8,'effect and 1–8 branches required');out=['<svg viewBox="0 0 700 230" class="cv-dag-svg" role="img" aria-label="候选原因鱼骨图，详情见下">','<path d="M25 115 H665" stroke="#81a69a" stroke-width="3"/><path d="M665 115 l-12 -7 v14 z" fill="#81a69a"/>']
  for i,b in enumerate(d['branches']):
   x=120+int(i/2)*min(125,440/max(1,math.ceil(len(d['branches'])/2)));top=i%2==0;yy=40 if top else 190;out.append(f'<path d="M{x-35} {yy} L{x+45} 115" stroke="#81a69a" stroke-width="2" stroke-dasharray="5 4"/><text x="{x-35}" y="{yy-8 if top else yy+22}" text-anchor="middle">{e(b["label"])}</text>')
  out.append('<text x="675" y="102" text-anchor="end">待解释结果</text></svg>');return '<div class="cv-conclusion"><b>待解释结果：</b>'+e(d['effect'])+'</div>'+''.join(out)+''.join('<div class="cv-evidence"><b>'+e(b['label'])+'</b><div>'+ ' · '.join(e(s) for s in textlist(b['causes']))+'</div><div class="cv-status">'+e(b['status'])+'</div></div>' for b in d['branches'])
 if k=='checklist':return '<ul class="cv-checklist">'+''.join(f'<li><i>{i+1:02d}</i>{e(t)}</li>' for i,t in enumerate(textlist(d['items'])))+'</ul>'
 if k=='table':return table(d['headers'],d['rows'])
 if k in {'experiment_matrix','decision_matrix','maturity'}:return matrix(d)
 if k=='case_compare':return cells(d['items'])
 if k=='evidence_chain':
  req(d['items'],'evidence required');return ''.join(f'<div class="cv-evidence"><b>{e(i["label"])}</b><p>{e(i["observation"])}</p><div><strong>支持：</strong>{e(i["supports"])}</div><div class="cv-small">边界：{e(i["limit"])} ｜ {e(i["source"])}</div></div>' for i in d['items'])
 if k=='demand_card':
  return f'<div class="cv-conclusion">{e(d["need"])}</div>'+stats(d['metrics'])+cells([dict(label='谁 / 场景',detail=d['context']),dict(label='现实行为与负担',detail=d['behavior']),dict(label='已有满足与缺口',detail=d['gap']),dict(label='价值与置信边界',detail=d['judgment'])])
 if k=='trend_card':return '<div class="cv-conclusion">'+e(d['claim'])+'</div>'+stats(d['metrics'])+cells([dict(label='外部变化',detail=d['external']),dict(label='目标响应',detail=d['response']),dict(label='竞争解释',detail=d['rival']),dict(label='复核条件',detail=d['test'])])
 if k=='roadmap':return timeline(d['items'])+'<div class="cv-note">'+e(d['dependency'])+'</div>'
 if k=='region_map':
  fs=d['regions'];req(fs and d.get('geometry_basis'),'geometry and its basis required');polys=[];vals=[]
  for a in fs:
   pts=a['polygon'];req(len(pts)>=3 and all(isinstance(q,list) and len(q)==2 and all(num(x) for x in q) for q in pts),'bad polygon');req(a['value'] is None or num(a['value']),'bad map value');polys+=pts
   if a['value'] is not None:vals.append(a['value'])
  req(vals,'at least one observed value');lo,hi=min(vals),max(vals);minx,maxx=min(x[0] for x in polys),max(x[0] for x in polys);miny,maxy=min(x[1] for x in polys),max(x[1] for x in polys);scale=min(650/(maxx-minx or 1),285/(maxy-miny or 1));out=['<svg viewBox="0 0 700 335" class="cv-dag-svg" role="img" aria-label="区域数据图，数据见表">']
  for a in fs:
   pts=[(25+(x-minx)*scale,305-(y-miny)*scale) for x,y in a['polygon']];v=a['value'];alpha=.1 if v is None else .14+.76*(v-lo)/(hi-lo or 1);fill='#deded9' if v is None else f'rgba(0,100,95,{alpha})';out.append('<polygon points="'+' '.join(f'{x:.2f},{y:.2f}' for x,y in pts)+'" fill="'+fill+'" stroke="#fffefa" stroke-width="2"><title>'+e(a['label']+' '+str(v if v is not None else '未知'))+'</title></polygon>');cx=sum(x for x,y in pts)/len(pts);cy=sum(y for x,y in pts)/len(pts);out.append(f'<text x="{cx}" y="{cy}" text-anchor="middle" style="fill:#172a35;stroke:#fffefa;stroke-width:3;paint-order:stroke">{e(a["label"])}</text>')
  out.append('</svg>');return ''.join(out)+table(['区域',d.get('unit','值')],[[a['label'],'未知' if a['value'] is None else a['value']] for a in fs])+'<p class="cv-small">'+e(d['geometry_basis'])+'</p>'
 if k=='network':
  ns=d['nodes'];edges=d['edges'];ids={n['id']:n for n in ns};req(len(ids)==len(ns) and ns and all(num(n['x']) and num(n['y']) and 0<=n['x']<=1 and 0<=n['y']<=1 for n in ns),'node coordinate required');req(all(a['from'] in ids and a['to'] in ids and a['from']!=a['to'] and a.get('label') for a in edges),'edge invalid');out=['<svg viewBox="0 0 700 360" class="cv-dag-svg" role="img" aria-label="关系网络，不表示因果">'];pos=lambda i:(70+560*ids[i]['x'],35+290*ids[i]['y'])
  for a in edges:
   x,y=pos(a['from']);u,v=pos(a['to']);out.append(f'<line x1="{x}" y1="{y}" x2="{u}" y2="{v}" stroke="#a8c3b8" stroke-width="2"/>')
  for n in ns:
   x,y=pos(n['id']);out.append(f'<circle cx="{x}" cy="{y}" r="14" fill="#00645f" stroke="white" stroke-width="2"/><text x="{x}" y="{y-20}" text-anchor="middle">{e(n["label"])}</text>')
  out.append('</svg>');return ''.join(out)+table(['对象A','关系','对象B'],[[ids[a['from']]['label'],a['label'],ids[a['to']]['label']] for a in edges])
 if k in {'image_compare','annotated_image'}:
  import base64
  from io import BytesIO
  from PIL import Image
  def checked(i):
   src=i['src'];req(isinstance(src,str) and re.fullmatch(r'data:image/(png|jpeg|webp);base64,[A-Za-z0-9+/=]+',src),'only embedded PNG/JPEG/WebP; no arbitrary markup or URL');raw=base64.b64decode(src.split(',',1)[1],validate=True);req(len(raw)<=8_000_000,'image too large');im=Image.open(BytesIO(raw));req(im.width*im.height<=20_000_000,'image dimensions too large');im.verify();return src
  if k=='image_compare':
   req(len(d['items'])>=2,'two images required');return '<div class="cv-grid">'+''.join(f'<div class="cv-cell"><b>{e(i["label"])}</b><img src="{checked(i)}" alt="{e(i["alt"])}" style="width:100%;height:auto;display:block;margin:8px 0"><p class="cv-small">{e(i["detail"])}</p></div>' for i in d['items'])+'</div>'
  src=checked(d['image']);pts=d['markers'];req(pts and all(num(p['x']) and num(p['y']) and 0<=p['x']<=100 and 0<=p['y']<=100 and p.get('label') for p in pts),'marker coordinates percent required');return '<div style="position:relative;max-width:100%;margin:10px 0"><img src="'+src+'" alt="'+e(d['image']['alt'])+'" style="display:block;width:100%;height:auto">'+''.join(f'<span title="{e(p["label"])}" style="position:absolute;top:{p["y"]}%;left:{p["x"]}%;transform:translate(-50%,-50%);background:#00645f;color:white;border:2px solid white;box-shadow:0 0 0 1px #00645f;border-radius:50%;width:24px;height:24px;text-align:center;font-weight:700;line-height:20px">{j+1}</span>' for j,p in enumerate(pts))+'</div>'+table(['标记','观察'],[[j+1,p['label']] for j,p in enumerate(pts)])
 if k=='resource':
  req(d['items'] and d['unit'],'resource unit required');v=nums([i['value'] for i in d['items']],True);req(sum(v)>0,'resource total positive');return table(['项目',d['unit'],'占比','依据'],[[i['label'],fmt(i['value']),f'{i["value"]/sum(v)*100:.1f}%',i['basis']] for i in d['items']])+ '<div style="display:flex;height:22px;border-radius:6px;overflow:hidden;margin-top:14px">'+''.join(f'<span title="{e(i["label"])}" style="flex:{x};background:{PALETTE[j%len(PALETTE)]}"></span>' for j,(i,x) in enumerate(zip(d['items'],v)))+'</div>'
 raise ValueError('unknown native '+k)
def validate(c,sources):
 req(isinstance(c,dict) and c.get('kind') in KINDS,'unknown component type')
 for k in ('id','title','caption'):req(isinstance(c.get(k),str) and c[k].strip(),f'{k} required')
 req(bool(re.fullmatch(r'[A-Za-z0-9_-]+',c['id'])),'unsafe component id');req(c.get('status') in {'observed','synthetic','hypothesis','planned'},'explicit status required');req(isinstance(c.get('data'),dict),'data required');refs=c.get('refs');req(isinstance(refs,list) and all(isinstance(x,str) and x in sources for x in refs),'unresolved source ID');req(c['status']!='observed' or bool(refs),'observed data requires references');req(c['status']!='synthetic' or not refs,'synthetic example must not cite research as source')
 req(c['kind'] not in {'causal_dag','fishbone'} or c['status']!='observed' or all(i.get('status') for i in c['data'].get('edges',c['data'].get('branches',[]))),'edge status required')
 return True
def redact_image_data(x):
 if isinstance(x,dict):return {k:redact_image_data(v) for k,v in x.items()}
 if isinstance(x,list):return [redact_image_data(v) for v in x]
 if isinstance(x,str) and x.startswith('data:image/'):return '[嵌入图片；完整原始数据见 JSON 输入]'
 return x
class Renderer:
 def __init__(self,sources):self.sources=sources;self.plots={};self.ids=set()
 def component(self,c,raw=True):
  validate(c,self.sources);cid=c['id'];req(cid not in self.ids,'duplicate component id '+cid);self.ids.add(cid);k=c['kind'];d=c['data'];status={'observed':'历史研究证据（原口径）','synthetic':'演示数据 · 非研究结论','hypothesis':'待验证假设','planned':'计划 / 待执行'}[c['status']]
  if k in CHARTS:
   fig=chart(k,d);self.plots[cid]=fig.to_plotly_json();height= max(380,155*len(d['series'])) if k=='small_multiples' else 320
   content=f'<div class="cv-plot" style="height:{height}px" data-plot="{e(cid)}" role="img" aria-label="{e(c["title"])}"></div><noscript>启用 JavaScript 查看交互图表；数据见下方。</noscript>'
  else:content=native(k,d)
  if d.get('axis_note'):content+='<p class="cv-small">'+e(d['axis_note'])+'</p>'
  if k=='small_multiples' and d.get('reference'):content+='<p class="cv-small">共同参考：'+e(d['reference']['label'])+' · '+e(d['reference']['basis'])+'</p>'
  refs=[]
  for r in c['refs']:
   s=self.sources[r];url=s.get('url','');name=s.get('label',r);refs.append(f'<a href="{e(url)}" target="_blank" rel="noopener noreferrer">{e(name)}</a>' if url.startswith(('https://','http://')) else e(name))
  return f'<figure class="cv-component" id="{e(cid)}" data-kind="{e(k)}"><div class="cv-example {"mock" if c["status"]=="synthetic" else ""}">{e(KINDS[k]["name"])} · {status}</div><h4>{e(c["title"])}</h4>{content}<figcaption>{e(c["caption"])}</figcaption>'+('<div class="cv-source">来源：'+' · '.join(dict.fromkeys(refs))+'</div>' if refs else '')+ (f'<details><summary>数据与口径</summary><pre class="cv-raw">{e(json.dumps(redact_image_data(d),ensure_ascii=False,indent=2))}</pre></details>' if raw else '')+'</figure>'
 def page(self,title,subtitle,body):
  css=(BASE/'assets/group_report.css').read_text(encoding='utf-8')+'\n'+(BASE/'assets/components.css').read_text(encoding='utf-8');payload=json.dumps(self.plots,cls=PlotlyJSONEncoder,ensure_ascii=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026');js=get_plotlyjs() if self.plots else ''
  return f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)}</title><style>{css}</style></head><body><header><div class="inside"><div class="topline"><b>VERA · 专家群共用研究表达</b><i>Insight Visualization / 1.1</i></div><h1>{e(title)}</h1><p class="dek">{e(subtitle)}</p></div></header><main>{body}</main><footer><div class="inside cv-foot">共用可视化候选组件库 · 保留数据口径及证据状态 · 非研究结论自动审批</div></footer><script>{js}</script><script type="application/json" id="cv-plots">{payload}</script><script>'+'''const plots=JSON.parse(document.getElementById('cv-plots').textContent);const renderPlot=el=>{if(el.dataset.drawn||!plots[el.dataset.plot]||el.offsetWidth===0)return;el.dataset.drawn='1';const p=plots[el.dataset.plot];Plotly.newPlot(el,p.data,p.layout,{responsive:true,displaylogo:false,scrollZoom:false,modeBarButtonsToRemove:['lasso2d','select2d','autoScale2d']}).catch(err=>{el.dataset.error=String(err);el.textContent='图表渲染失败，请查看下方数据。'})};const observer=new IntersectionObserver(entries=>entries.forEach(x=>{if(x.isIntersecting){renderPlot(x.target);observer.unobserve(x.target)}}),{rootMargin:'300px'});document.querySelectorAll('[data-plot]').forEach(el=>observer.observe(el));window.addEventListener('beforeprint',()=>document.querySelectorAll('[data-plot]').forEach(renderPlot));function filter(){const q=(document.querySelector('#search')?.value||'').toLowerCase();const cat=document.querySelector('.cv-nav button[aria-pressed="true"]')?.dataset.group||'all';document.querySelectorAll('[data-group-card]').forEach(el=>{el.classList.toggle('cv-hidden',!(cat==='all'||el.dataset.groupCard===cat)||!el.textContent.toLowerCase().includes(q));if(!el.classList.contains('cv-hidden'))el.querySelectorAll('[data-plot]').forEach(x=>observer.observe(x));});document.querySelectorAll('[data-group-section]').forEach(el=>el.classList.toggle('cv-hidden',!el.querySelector('[data-group-card]:not(.cv-hidden)')));const count=document.querySelector('#visible-count');if(count)count.textContent=document.querySelectorAll('[data-group-card]:not(.cv-hidden)').length;}document.querySelectorAll('.cv-nav button').forEach(b=>b.addEventListener('click',()=>{document.querySelectorAll('.cv-nav button').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));filter()}));document.querySelector('#search')?.addEventListener('input',filter);</script></body></html>'''
def render_report(d):
 req(isinstance(d.get('sources'),dict),'sources required');r=Renderer(d['sources']);groups=d['groups'];req(isinstance(groups,list) and groups,'groups required');req(all(isinstance(g.get('id'),str) and re.fullmatch(r'[A-Za-z0-9_-]+',g['id']) and isinstance(g.get('title'),str) and isinstance(g.get('components'),list) and g['components'] for g in groups),'invalid group');req(len({g['id'] for g in groups})==len(groups),'duplicate group id');body='';gallery=d.get('gallery',False)
 if gallery:
  body+='<div class="cv-note"><b>使用说明：</b>所有演示数据均为构造的教学样例，不是行业事实。按研究问题选择组件，而不是按图表数量选择。实际研究必须绑定真实来源。</div>'+stats([dict(value=len(KINDS),label='已实现组件'),dict(value=len(CHARTS),label='交互统计图表'),dict(value=len(KINDS)-len(CHARTS),label='研究与关系组件')])
  body+='<div class="cv-nav"><button data-group="all" aria-pressed="true">全部</button>'+''.join(f'<button data-group="{e(g["id"])}" aria-pressed="false">{e(g["title"])}</button>' for g in groups)+'<input id="search" placeholder="搜索组件、适用条件…" aria-label="搜索组件"></div><p class="cv-small">当前显示 <span id="visible-count">'+str(sum(len(g['components']) for g in groups))+'</span> 项</p>'
 else:body+='<nav>'+''.join(f'<a href="#{e(g["id"])}">{e(g["title"])}</a>' for g in groups)+'</nav>'
 for g in groups:
  body+=f'<section id="{e(g["id"])}" '+('data-group-section' if gallery else '')+f'><div class="eyebrow">{e(g["id"])}</div><h2>{e(g["title"])}</h2><p class="intro">{e(g.get("intro",""))}</p>'
  if g.get('metrics'):body+=stats(g['metrics'])
  body+='<div class="cv-grid">'
  for c in g['components']:
   meta=KINDS[c['kind']];body+=f'<article data-group-card="{e(g["id"])}" class="{"cv-full" if c.get("wide") else ""}">'+r.component(c)
   if gallery:body+=f'<p class="cv-small"><b>适用：</b>{e(meta["use"])}<br><b>禁用条件：</b>{e(meta["guard"])}</p>'
   body+='</article>'
  body+='</div>'
  if g.get('conclusion'):body+=f'<div class="cv-conclusion"><b>研究判断：</b>{e(g["conclusion"])}</div>'
  if g.get('boundary'):body+=f'<p class="cv-basis"><b>适用边界：</b>{e(g["boundary"])}</p>'
  if g.get('details'):body+='<details><summary>完整研究证据、竞争解释与后续核验</summary>'+''.join(f'<p><b>{e(i["label"])}：</b>{e(i["detail"])}</p>' for i in g['details'])+'</details>'
  body+='</section>'
 return r.page(d['title'],d.get('subtitle',''),body)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--input',required=True);p.add_argument('--output',required=True);a=p.parse_args();d=json.loads(Path(a.input).read_text(encoding='utf-8'));Path(a.output).write_text(render_report(d),encoding='utf-8');print(a.output)
