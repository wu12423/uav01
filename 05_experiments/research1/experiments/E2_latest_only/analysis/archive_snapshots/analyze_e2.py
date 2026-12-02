import csv,json,math,statistics
from collections import Counter,defaultdict
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parent; FORMAL=ROOT/'formal'; ANA=ROOT/'analysis'; FIG=ROOT/'figures'
ANA.mkdir(exist_ok=True);FIG.mkdir(exist_ok=True)
def readcsv(p):
 with p.open(newline='',encoding='utf-8') as f:return list(csv.DictReader(f))
def readj(p):return json.loads(p.read_text())
def q(vals,p):
 vals=sorted(vals)
 if not vals:return None
 x=(len(vals)-1)*p;l=math.floor(x);h=math.ceil(x);return vals[l]+(vals[h]-vals[l])*(x-l)
def desc(vals):
 vals=[float(v) for v in vals if v is not None and math.isfinite(float(v))]
 return {f: (statistics.mean(vals) if f=='mean' and vals else q(vals,.5) if f=='median' else min(vals) if f=='min' and vals else max(vals) if f=='max' and vals else statistics.stdev(vals) if f=='stddev' and len(vals)>1 else None) for f in ['mean','median','min','max','stddev']}
rows=[]; perframe={}; actions={}; validates=[]
for d in sorted(FORMAL.iterdir()):
 if not d.is_dir():continue
 s=readj(d/'summary.json');cfg=readj(d/'config.json');state=readj(d/'scheduler_state.json');replay=readj(d/'replay_state.json');events=readcsv(d/'scheduler_events.csv');decisions=readcsv(d/'decisions.csv')
 latest=cfg['perception_mode']=='latest_only';fps=int(cfg['fps']);cap=1 if latest else int(cfg['scheduler_capacity']);pol='latest_only' if latest else f'bounded_fifo_k{cap}'
 completed=sum(e['event'] in ('task_complete','latest_task_complete') and e.get('status')=='completed' for e in events)
 errors=sum(e['event']=='processing_error' for e in events)
 not_accepting=sum(e['event']=='not_accepting' for e in events)
 superseded=[e for e in events if e['event']=='latest_replace_old'];overflow=sum(e['event']=='queue_overflow' for e in events)
 arrival=sum(e['event']=='scheduler_arrival' for e in events)
 terminal=[int(e['time_monotonic_ns']) for e in events if e['event'] in ('task_complete','latest_task_complete') and e.get('time_monotonic_ns')]
 end=int(replay['observation_end_monotonic_ns']);drain=max(0,(max(terminal)-end)/1e6) if terminal else None
 byid={int(x['frame_id']):x for x in decisions}
 perframe[d.name]=byid
 actions[d.name]=Counter(x.get('action','') for x in decisions)
 rec={'run':d.name,'fps':fps,'policy':pol,'capacity':cap,'replicate':int(d.name.rsplit('_r',1)[1]),
  'actual_input_fps':s.get('input_fps'),'perception_received_fps':s.get('perception_received_fps'),'decision_fps':s.get('decision_fps'),
  'decision_count_active':s.get('decision_count_in_window'),'final_decision_count':s.get('decision_count'),
  'drain_decision_count':s.get('drain_decision_count'),'arrival_count':arrival,'completed_count':completed,
  'processing_error_count':errors,'overflow_count':overflow,'not_accepting_count':not_accepting,'superseded_count':len(superseded),
  'replacement_ratio':len(superseded)/arrival if arrival else None,
  'reject_new_ratio':overflow/arrival if arrival else None,
  'final_processed_ratio':completed/arrival if arrival else None,
  'unaccounted_arrivals':arrival-completed-len(superseded)-errors if latest else None,
  'aoi_time_mean_ms':s.get('aoi_time_mean_ms'),'aoi_time_p95_ms':s.get('aoi_time_p95_ms'),'aoi_peak_ms':s.get('aoi_peak_ms'),
  'decision_latency_p50_ms':s.get('decision_end_to_end_latency_in_window_p50_ms'),
  'decision_latency_p95_ms':s.get('decision_end_to_end_latency_in_window_p95_ms'),
  'queue_wait_p50_ms':s.get('scheduler_queue_wait_p50_ms'),'queue_wait_p95_ms':s.get('scheduler_queue_wait_p95_ms'),
  'queue_wait_max_ms':max((float(x['queue_wait_ms']) for x in readcsv(d/'perception.csv') if x.get('queue_wait_ms')),default=None),
  'max_queue_depth':state.get('max_queue_depth'),'worker_busy_sec':state.get('worker_busy_time_sec'),
  'worker_idle_sec':state.get('worker_idle_time_sec'),'drain_after_window_ms':drain,
  'target_visible_ratio':s.get('target_visible_count',0)/s.get('decision_count',1) if s.get('decision_count') else None,
  'action_left':actions[d.name].get('LEFT',0),'action_right':actions[d.name].get('RIGHT',0),'action_hold':actions[d.name].get('HOLD',0),
  'input_received_missing':s.get('input_to_scheduler_arrival_missing_count'),
  'decision_handoff_missing':s.get('detection_handoff',{}).get('counts',{}).get('detection_publish_return_count',0)-s.get('detection_handoff',{}).get('counts',{}).get('decision_callback_entry_count',0),
  'validation_valid':s.get('validation',{}).get('valid'),'run_state':s.get('run_state'),
  'code_sha256':cfg.get('code_sha256',{}).get('experiment/fifo_scheduler.py')}
 rows.append(rec);validates.append({'run':d.name,'valid':rec['validation_valid'],'run_state':rec['run_state'],'arrival_count':arrival,'completed_count':completed,'superseded_count':len(superseded),'processing_error_count':errors,'unaccounted':rec['unaccounted_arrivals'],'overflow_count':overflow,'not_accepting_count':not_accepting,'queue_max':state.get('max_queue_depth'),'remaining':state.get('remaining_task_count'),'shutdown_complete':state.get('shutdown_complete')})
 # Full list of superseded source frame IDs with timestamps.
 if latest:
  enqueue_ledger={e.get('frame_id'):e for e in events if e.get('event')=='latest_enqueue'}
  with (d/'superseded_frames.csv').open('w',newline='',encoding='utf-8') as f:
   fields=['frame_id','incoming_frame_id','replaced_frame_id','enqueue_time','enqueue_monotonic_ns','replace_time','replace_monotonic_ns','queue_depth','worker_id','replacement_reason']
   w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
   for e in superseded:
    old=enqueue_ledger.get(e.get('replaced_frame_id'),{})
    w.writerow({'frame_id':e.get('replaced_frame_id',''),'incoming_frame_id':e.get('incoming_frame_id',''),
                'replaced_frame_id':e.get('replaced_frame_id',''),'enqueue_time':old.get('enqueue_time',''),
                'enqueue_monotonic_ns':old.get('time_monotonic_ns',''),'replace_time':e.get('replace_time',''),
                'replace_monotonic_ns':e.get('time_monotonic_ns',''),'queue_depth':e.get('queue_depth',''),
                'worker_id':e.get('worker_id',''),'replacement_reason':e.get('replacement_reason','')})

# Run-level metrics + unambiguous group summaries.
fields=list(rows[0])
with (ANA/'metrics_per_run.csv').open('w',newline='',encoding='utf-8') as f:
 w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
groups=defaultdict(list)
for r in rows:groups[(r['fps'],r['policy'],r['capacity'])].append(r)
metric_cols=[k for k,v in rows[0].items() if isinstance(v,(int,float)) and k not in ('fps','capacity','replicate')]
gout=[]
for (fps,pol,cap),rs in sorted(groups.items()):
 g={'fps':fps,'policy':pol,'capacity':cap,'replicate_count':len(rs),'all_valid':all(r['validation_valid'] for r in rs)}
 for col in metric_cols:
  for stat,val in desc([r[col] for r in rs]).items():g[f'{stat}_{col}']=val
 gout.append(g)
with (ANA/'metrics_by_policy.csv').open('w',newline='',encoding='utf-8') as f:
 w=csv.DictWriter(f,fieldnames=list(gout[0]));w.writeheader();w.writerows(gout)
# Action output and common-frame agreement, paired by replicate ID across each strategy pair.
com=[]; actrows=[]
for fps in (105,120):
 latest_tag=lambda rep:f'{fps}fps_latest_r{rep}'
 for rep in (1,2,3):
  lt=latest_tag(rep); latest=perframe[lt]
  for k in (1,4,16,512):
   ft=f'{fps}fps_fifoK{k}_r{rep}'; fifo=perframe[ft]; common=sorted(set(latest)&set(fifo))
   agree=sum(latest[i].get('action')==fifo[i].get('action') and latest[i].get('status')==fifo[i].get('status') for i in common)
   com.append({'fps':fps,'replicate':rep,'fifo_capacity':k,'common_frame_count':len(common),'same_action_and_status_count':agree,
               'agreement_ratio':agree/len(common) if common else None})
for r in rows:
 actrows.append({k:r[k] for k in ['run','fps','policy','capacity','target_visible_ratio','action_left','action_right','action_hold','final_decision_count']})
with (ANA/'common_frame_decision_agreement.csv').open('w',newline='',encoding='utf-8') as f:
 w=csv.DictWriter(f,fieldnames=list(com[0]));w.writeheader();w.writerows(com)
with (ANA/'algorithm_output_distribution.csv').open('w',newline='',encoding='utf-8') as f:
 w=csv.DictWriter(f,fieldnames=list(actrows[0]));w.writeheader();w.writerows(actrows)
# Integrity validation.
integrity={'formal_run_count':len(rows),'valid_run_count':sum(r['validation_valid'] is True for r in rows),
 'completed_run_count':sum(r['run_state']=='completed' for r in rows),'all_latest_conservation_zero':all(v['unaccounted']==0 for v in validates if v['unaccounted'] is not None),
 'latest_conservation_unaccounted_total':sum(v['unaccounted'] or 0 for v in validates if v['unaccounted'] is not None),
 'all_fifo_conservation_zero':all(v['arrival_count']-v['completed_count']-v['overflow_count']-v['not_accepting_count']-v['processing_error_count']==0 for v in validates if 'fifoK' in v['run']),
 'fifo_conservation_unaccounted_total':sum(v['arrival_count']-v['completed_count']-v['overflow_count']-v['not_accepting_count']-v['processing_error_count'] for v in validates if 'fifoK' in v['run']),
 'latest_overflow_total':sum(v['overflow_count'] for v in validates if 'latest' in v['run']),
 'latest_superseded_total':sum(v['superseded_count'] for v in validates if 'latest' in v['run']),
 'fifo_overflow_total':sum(v['overflow_count'] for v in validates if 'fifoK' in v['run']),
 'processing_error_total':sum(v['processing_error_count'] for v in validates),
 'common_frame_decision_pairs':sum(x['common_frame_count'] for x in com),
 'common_frame_decision_agreement_ratio':sum(x['same_action_and_status_count'] for x in com)/sum(x['common_frame_count'] for x in com) if sum(x['common_frame_count'] for x in com) else None,
 'all_common_frame_decisions_consistent':all(x['same_action_and_status_count']==x['common_frame_count'] for x in com),
 'maximum_handoff_missing':max((abs(r['decision_handoff_missing'] or 0) for r in rows),default=0),
 'input_to_scheduler_missing_total':sum(r['input_received_missing'] or 0 for r in rows),
 'queue_depth_limit_ok':all((v['queue_max'] or 0)<=1 for v in validates if 'latest' in v['run']),
 'no_remaining_latest_tasks':all((v['remaining'] or 0)==0 and v['shutdown_complete'] for v in validates if 'latest' in v['run']),
 'no_remaining_fifo_tasks':all((v['remaining'] or 0)==0 and v['shutdown_complete'] for v in validates if 'fifoK' in v['run']),
 'runs':validates}
(ANA/'integrity_validation.json').write_text(json.dumps(integrity,indent=2)+'\n')
# Summary JSON
summary={'experiment':'E2 Latest-only vs Bounded FIFO','formal_run_count':len(rows),'valid_run_count':integrity['valid_run_count'],
 'policy_groups':gout,'integrity':{k:v for k,v in integrity.items() if k!='runs'},
 'common_frame_decision_agreement':com}
(ANA/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
# Charts, medians and min-max run ranges.
colors={'bounded_fifo_k1':'#4c78a8','bounded_fifo_k4':'#f58518','bounded_fifo_k16':'#54a24b','bounded_fifo_k512':'#b279a2','latest_only':'#e45756'}
for metric,title,ylabel,fn in [
 ('decision_fps','Decision throughput by policy','Decision FPS','capacity_decision_fps.png'),
 ('aoi_time_mean_ms','Time-weighted mean AoI by policy','AoI (ms)','capacity_aoi_mean.png'),
 ('aoi_time_p95_ms','Time-weighted P95 AoI by policy','AoI P95 (ms)','capacity_aoi_p95.png'),
 ('queue_wait_p95_ms','Queue wait P95 by policy','Queue wait (ms)','queue_wait_p95.png')]:
 fig,ax=plt.subplots(figsize=(8,5),constrained_layout=True)
 for pol,color in colors.items():
  subset=[g for g in gout if g['policy']==pol]
  if not subset:continue
  xs=[g['fps'] for g in subset];med=[g.get(f'median_{metric}') for g in subset]
  low=[g.get(f'min_{metric}') for g in subset];high=[g.get(f'max_{metric}') for g in subset]
  if any(v is None for v in med+low+high):continue
  ax.errorbar(xs,med,yerr=[[max(0,m-l) for m,l in zip(med,low)],[max(0,h-m) for m,h in zip(high,med)]],marker='o',capsize=3,label=pol.replace('bounded_fifo_','FIFO '),color=color)
 ax.set_xticks([105,120]);ax.set(xlabel='Requested input FPS',ylabel=ylabel,title=title);ax.grid(alpha=.25);ax.legend(fontsize=8)
 fig.savefig(FIG/fn,dpi=180);plt.close(fig)
# Replacement/reject proportions and drains.
fig,ax=plt.subplots(figsize=(9,5),constrained_layout=True)
for pol,color in colors.items():
 subset=[g for g in gout if g['policy']==pol]
 if not subset:continue
 xs=[g['fps'] for g in subset];metric='replacement_ratio' if pol=='latest_only' else 'reject_new_ratio'
 ax.plot(xs,[100*g[f'median_{metric}'] for g in subset],marker='o',label=pol.replace('bounded_fifo_','FIFO '),color=color)
ax.set_xticks([105,120]);ax.set(xlabel='Requested input FPS',ylabel='Superseded / reject-new (%)',title='Supersede or reject proportion');ax.grid(alpha=.25);ax.legend(fontsize=8);fig.savefig(FIG/'replacement_rejection_ratio.png',dpi=180);plt.close(fig)
fig,ax=plt.subplots(figsize=(9,5),constrained_layout=True)
for pol,color in colors.items():
 subset=[g for g in gout if g['policy']==pol]
 if not subset:continue
 ax.plot([g['fps'] for g in subset],[g['median_drain_after_window_ms'] for g in subset],marker='o',label=pol.replace('bounded_fifo_','FIFO '),color=color)
ax.set_xticks([105,120]);ax.set(xlabel='Requested input FPS',ylabel='Drain after active-window end (ms)',title='Drain time from 30 s observation end');ax.grid(alpha=.25);ax.legend(fontsize=8);fig.savefig(FIG/'drain_time.png',dpi=180);plt.close(fig)
# Algorithm output profile; target-visible is descriptive and has no ground-truth implication.
fig,(ax1,ax2)=plt.subplots(1,2,figsize=(12,5),constrained_layout=True)
for fps in (105,120):
 subset=[r for r in actrows if r['fps']==fps]
 for pol,color in colors.items():
  ss=[r for r in subset if r['policy']==pol]
  if not ss:continue
  ax1.bar([f'{fps}\n{pol.replace("bounded_fifo_","FIFO ")}'],[statistics.median(float(r['target_visible_ratio']) for r in ss)*100],color=color)
ax1.set(ylabel='Target visible among completed decisions (%)',title='Target-visible output (descriptive only)');ax1.tick_params(axis='x',rotation=45);ax1.grid(axis='y',alpha=.25)
labels=[];left=[];right=[];hold=[]
for pol in colors:
 ss=[r for r in actrows if r['policy']==pol]
 if not ss:continue
 total=sum(int(r['final_decision_count']) for r in ss)
 labels.append(pol.replace('bounded_fifo_','FIFO '));left.append(100*sum(int(r['action_left']) for r in ss)/total);right.append(100*sum(int(r['action_right']) for r in ss)/total);hold.append(100*sum(int(r['action_hold']) for r in ss)/total)
ax2.bar(labels,left,label='LEFT');ax2.bar(labels,right,bottom=left,label='RIGHT');ax2.bar(labels,hold,bottom=[a+b for a,b in zip(left,right)],label='HOLD')
ax2.set(ylabel='Action distribution (%)',title='Decision actions (all completed outputs)',ylim=(0,100));ax2.tick_params(axis='x',rotation=45);ax2.legend();ax2.grid(axis='y',alpha=.25)
fig.savefig(FIG/'algorithm_output_distribution.png',dpi=180);plt.close(fig)
print(json.dumps({k:v for k,v in integrity.items() if k!='runs'},indent=2))
