import csv, json, random, subprocess, sys, time
from pathlib import Path
root=Path(__file__).resolve().parent
repo=Path('/home/wu')
python='/home/wu/miniforge3/envs/dnn01/bin/python'
video='06_resources/samples/baseline_video.mp4'; model='10_thirdparty/ultralytics/yolo26n.pt'
plans=[]
for fps in (105,120):
 for cap in (1,4,16,512):
  for rep in (1,2,3): plans.append((fps,cap,rep,'fifo_worker'))
 for rep in (1,2,3): plans.append((fps,1,rep,'latest_only'))
rng=random.Random(20261125); rng.shuffle(plans)
with (root/'formal_run_order.tsv').open('w') as f:
 w=csv.writer(f,delimiter='\t');w.writerow(['order','fps','capacity','replicate','policy','run_tag'])
 for i,(fps,cap,rep,mode) in enumerate(plans,1):
  tag=f'{fps}fps_{"latest" if mode=="latest_only" else "fifoK"+str(cap)}_r{rep}'
  w.writerow([i,fps,cap,rep,mode,tag])
results=[]
for i,(fps,cap,rep,mode) in enumerate(plans,1):
 tag=f'{fps}fps_{"latest" if mode=="latest_only" else "fifoK"+str(cap)}_r{rep}'
 out=root/'formal'/tag
 cmd=[python,'-m','00_baseline.scripts.run_ros_experiment','run','--video',video,'--model',model,
      '--image-size','320','--device','cpu','--confidence','.25','--target-class','person','--threshold','.2',
      '--perception-mode',mode,'--scheduler-capacity',str(cap),'--image-pub-queue','1','--image-sub-queue','1',
      '--detection-pub-queue','1','--decision-sub-queue','10','--decision-pub-queue','1',
      '--fps',str(fps),'--duration','30','--loop-video','--resource-interval','.5','--output',str(out)]
 if mode=='fifo_worker':cmd.append('--continue-on-scheduler-overflow')
 (root/'logs'/f'{tag}.command.txt').write_text(' '.join(cmd)+'\n')
 print(f'[{i}/{len(plans)}] START {tag}',flush=True)
 start=time.time()
 with (root/'logs'/f'{tag}.log').open('w') as log:
  p=subprocess.run(cmd,cwd=repo,stdout=log,stderr=subprocess.STDOUT,env=None)
 state={}
 try: state=json.loads((out/'run_status.json').read_text())
 except Exception as e: state={'state':'missing','error':str(e)}
 record={'order':i,'tag':tag,'fps':fps,'capacity':cap,'replicate':rep,'policy':mode,
         'exit_code':p.returncode,'status':state.get('state'),'error':state.get('error'),
         'elapsed_sec':round(time.time()-start,2)}
 results.append(record)
 with (root/'formal_exit_codes.tsv').open('a') as f:
  if i==1:f.write('order\ttag\texit_code\tstatus\terror\telapsed_sec\n')
  f.write(f"{i}\t{tag}\t{p.returncode}\t{record['status']}\t{record['error'] or ''}\t{record['elapsed_sec']}\n")
 print(f'[{i}/{len(plans)}] END {tag}: {p.returncode} {record["status"]} ({record["elapsed_sec"]}s)',flush=True)
(root/'runner_summary.json').write_text(json.dumps(results,indent=2)+'\n')
