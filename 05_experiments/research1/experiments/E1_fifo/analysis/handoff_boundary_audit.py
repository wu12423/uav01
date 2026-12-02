"""Join historic perception and decision monotonic timestamps per frame."""
import csv, json, statistics, hashlib, shutil
from collections import defaultdict
from pathlib import Path
import matplotlib.pyplot as plt

from uav01_experiments.paths import project_root, data_root, results_root, safe_results_path

ROOT=project_root()
DATA_ROOT=data_root()
OUT=safe_results_path(results_root()/"E1_fifo/handoff_boundary_audit")
BASE=DATA_ROOT/"results_old/research1"

def read(path):
    with Path(path).open(newline="",encoding="utf-8") as f:return list(csv.DictReader(f))

def percentile(xs,q):
    if not xs:return None
    a=sorted(xs);p=(len(a)-1)*q;i=int(p);j=min(i+1,len(a)-1)
    return a[i]+(a[j]-a[i])*(p-i)

def ns(row,key):
    v=row.get(key,"")
    return int(v) if v not in (None,"") else None

def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()

def paths():
    found=[]
    specs=[("e1a1_formal_p2",BASE/"E1_scheduling/handoff/e1a_1_detection_handoff_20261124/formal_P2"),
           ("e1a2_overload_formal",BASE/"E1_scheduling/fifo_overload/e1a_2_fifo_overload_20261124/formal"),
           ("e2_strategy_formal",BASE/"E2_latest_only/latest_only/e2_latest_only_20261124/formal"),
           ("e1a_fifo_pre_received_ledger",BASE/"E1_scheduling/fifo_early/e1a_fifo_20261123"),
           ("e0_5_pre_received_ledger",BASE/"E0_baseline/capacity_sweep/e0_5_capacity_sweep_20261123")]
    for label,root in specs:
        found.extend((label,p.parent) for p in root.glob("**/perception.csv")
                     if (p.parent/"detection_received.csv").exists() or (p.parent/"decisions.csv").exists())
    for name in ("P0","P1","P2","P3"):
        p=BASE/"E1_scheduling/handoff/e1a_1_detection_handoff_20261124"/name
        if (p/"perception.csv").exists() and (p/"detection_received.csv").exists():found.append((f"e1a1_{name}_diagnostic",p))
    return found

def strategy(cfg,run_group,folder):
    mode=cfg.get("perception_mode","unknown");k=cfg.get("scheduler_capacity","")
    if mode=="latest_only":return "latest_only_k1"
    if mode=="fifo_worker":return f"fifo_k{k}"
    # E1-A.1 queue-size diagnostic groups are named P0-P3.
    return folder.name

def summarize(rows,keys):
    groups=defaultdict(list)
    for r in rows:groups[tuple(r[k] for k in keys)].append(r)
    out=[]
    metrics=["dequeue_to_publish_call_ms","publish_call_to_return_ms","publish_call_to_decision_entry_ms",
      "publish_return_to_decision_entry_ms","decision_entry_to_exit_ms","perception_complete_to_decision_exit_ms"]
    for key,rs in groups.items():
        row=dict(zip(keys,key));row["matched_frame_count"]=len(rs)
        for m in metrics:
            xs=[float(r[m]) for r in rs if r[m]!=""]
            row[m+"_n"]=len(xs);row[m+"_p50"]=percentile(xs,.5);row[m+"_p90"]=percentile(xs,.9)
            row[m+"_p95"]=percentile(xs,.95);row[m+"_negative_fraction"]=sum(x<0 for x in xs)/len(xs) if xs else None
        out.append(row)
    return out

def main():
    OUT.mkdir(parents=True,exist_ok=True); frame_rows=[]; run_quality=[]
    for group,folder in paths():
        try:cfg=json.loads((folder/"config.json").read_text(encoding="utf-8"))
        except Exception:cfg={}
        if (folder/"config.json").exists():
            config_copy=OUT/"config_snapshots"/group/folder.name/"config.json"
            config_copy.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(folder/"config.json",config_copy)
        try:
            perceptions=read(folder/"perception.csv")
            decisions=read(folder/"decisions.csv")
            if (folder/"detection_received.csv").exists():
                callbacks=read(folder/"detection_received.csv"); callback_source="detection_received callback entry/exit"
            else:
                # Older runs logged receive and callback-complete monotonic bounds in decisions.csv only.
                callbacks=[{"event":"callback_exit","frame_id":d["frame_id"],
                  "callback_entry_monotonic_ns":d.get("decision_receive_monotonic_ns",""),
                  "callback_exit_monotonic_ns":d.get("decision_callback_complete_monotonic_ns",""),
                  "parse_status":"success","decision_status":"completed"} for d in decisions]
                callback_source="decisions.csv decision_callback_complete proxy (no exit ledger)"
            inputs=read(folder/"inputs.csv")
        except Exception as exc:
            run_quality.append({"run_group":group,"run_id":folder.name,"status":"read_error","error":str(exc)});continue
        pmap={r["frame_id"]:r for r in perceptions if r.get("frame_id")}
        cmap={r["frame_id"]:r for r in callbacks if r.get("event")=="callback_exit" and r.get("frame_id")}
        dmap={r["frame_id"]:r for r in decisions if r.get("frame_id")}
        imap={r["frame_id"]:r for r in inputs if r.get("frame_id")}
        matched=0; missing_entry=missing_exit=missing_p=0; dup_c=len(cmap)!=sum(r.get("event")=="callback_exit" and bool(r.get("frame_id")) for r in callbacks)
        fps=cfg.get("fps","");pol=strategy(cfg,group,folder);capacity=cfg.get("scheduler_capacity","")
        for fid,cb in cmap.items():
            p=pmap.get(fid);d=dmap.get(fid)
            if p is None:missing_p+=1;continue
            entry=ns(cb,"callback_entry_monotonic_ns");exit_=ns(cb,"callback_exit_monotonic_ns")
            if entry is None:missing_entry+=1
            if exit_ is None:missing_exit+=1
            # The dedicated callback ledger's entry/exit timestamps define callback bounds.
            # decisions.csv remains an independent successful-path cross-check.
            dentry=entry; dexit=exit_
            pcomplete=ns(p,"callback_complete_monotonic_ns")
            pcall=ns(p,"perception_publish_call_monotonic_ns");pret=ns(p,"perception_publish_complete_monotonic_ns")
            dequeue=ns(p,"dequeue_monotonic_ns")
            delta=lambda a,b:"" if a is None or b is None else (a-b)/1e6
            row={"run_group":group,"run_id":folder.name,"fps":fps,"policy":pol,"scheduler_capacity":capacity,
              "perception_mode":cfg.get("perception_mode",""),"frame_id_run_local":fid,
              "source_frame_index":imap.get(fid,{}).get("source_frame_index",""),
              "video_loop_index":imap.get(fid,{}).get("video_loop_index",""),
              "dequeue_to_publish_call_ms":delta(pcall,dequeue),"publish_call_to_return_ms":delta(pret,pcall),
              "publish_call_to_decision_entry_ms":delta(dentry,pcall),
              "publish_return_to_decision_entry_ms":delta(dentry,pret),
              "decision_entry_to_exit_ms":delta(dexit,dentry),
              "perception_complete_to_decision_exit_ms":delta(dexit,pcomplete),
              "perception_complete_to_decision_entry_ms":delta(dentry,pcomplete),
              "decision_received_parse_status":cb.get("parse_status",""),
              "decision_status":cb.get("decision_status",""),
              "callback_exit_timestamp_source":callback_source,
              "timestamp_source":"run-local frame_id join; input tuple retained where available"}
            frame_rows.append(row);matched+=1
        run_quality.append({"run_group":group,"run_id":folder.name,"fps":fps,"policy":pol,
          "perception_rows":len(perceptions),"decision_callback_exit_rows":len(cmap),"decision_rows":len(decisions),
          "matched_frames":matched,"callback_without_perception":missing_p,"missing_entry_timestamp":missing_entry,
          "missing_exit_timestamp":missing_exit,"duplicate_callback_frame_id":dup_c,
          "parse_failures":sum(r.get("parse_status")!="success" for r in cmap.values()),
          "callback_exit_timestamp_source":callback_source,
          "config_sha256":sha(folder/"config.json") if (folder/"config.json").exists() else "",
          "inputs_sha256":sha(folder/"inputs.csv") if (folder/"inputs.csv").exists() else "",
          "perception_sha256":sha(folder/"perception.csv"),
          "decisions_sha256":sha(folder/"decisions.csv"),
          "detection_received_sha256":sha(folder/"detection_received.csv") if (folder/"detection_received.csv").exists() else "",
          "source_config":str(Path("06_resources") / (folder / "config.json").relative_to(DATA_ROOT))})
    fields=list(frame_rows[0]) if frame_rows else []
    with (OUT/"handoff_frame_deltas.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(frame_rows)
    qfields=list(run_quality[0]) if run_quality else []
    with (OUT/"handoff_run_quality.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=qfields);w.writeheader();w.writerows(run_quality)
    summaries=summarize(frame_rows,["run_group","fps","policy","scheduler_capacity"])
    with (OUT/"handoff_boundary_summary_by_condition.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(summaries[0]) if summaries else []);w.writeheader();w.writerows(summaries)
    allsum=summarize(frame_rows,["run_group","fps","policy","scheduler_capacity"])
    # Strategy/load distribution plots for the two timing boundaries that expose overlap.
    for metric,title,filename in [
      ("perception_complete_to_decision_exit_ms","Decision callback exit minus perception callback complete","worker_complete_to_decision_exit.png"),
      ("publish_call_to_decision_entry_ms","Decision callback entry minus perception publish call","publish_to_decision_entry.png")]:
        cats=[];vals=[]
        keys=sorted({(r["run_group"],r["fps"],r["policy"]) for r in frame_rows if r["run_group"] in ("e1a2_overload_formal","e2_strategy_formal")})
        for group,fps,pol in keys:
            xs=[float(r[metric]) for r in frame_rows if (r["run_group"],r["fps"],r["policy"])==(group,fps,pol) and r[metric]!=""]
            if xs:cats.append(f"{group.replace('_formal','')}\n{fps} {pol}");vals.append(xs)
        if vals:
            fig,ax=plt.subplots(figsize=(max(12,len(vals)*.72),5.5))
            ax.boxplot(vals,tick_labels=cats,showfliers=False,whis=(5,95))
            ax.axhline(0,color="black",linewidth=.8);ax.set_ylabel("Time difference (ms)");ax.set_title(title+" (whiskers = P5–P95; fliers hidden)")
            ax.tick_params(axis="x",labelrotation=75,labelsize=7);fig.tight_layout();fig.savefig(OUT/filename);plt.close(fig)
    (OUT/"handoff_audit_summary.json").write_text(json.dumps({"candidate_runs":len(run_quality),"matched_frame_count":len(frame_rows),
      "run_quality":run_quality,"interpretation":"perception callback completion to decision callback exit is measured directly per matching run-local frame; do not equate publish-to-callback delay with post-worker H"},indent=2)+"\n",encoding="utf-8")
    print(f"candidate_runs={len(run_quality)} matched_frames={len(frame_rows)}")

if __name__=="__main__":main()
