#!/usr/bin/env python3
"""Build E3-D1.1 trace/calibration artifacts from completed ROS runs."""
import csv, hashlib, json, math, statistics, sys, platform, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent
RUNS = [OUT / f"service_run_{i}" for i in (1, 2, 3)]


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024), b""): h.update(chunk)
    return h.hexdigest()


def pctl(xs, q):
    if not xs: return None
    vals=sorted(xs); pos=(len(vals)-1)*q; lo=int(pos); hi=min(lo+1,len(vals)-1)
    return vals[lo]+(vals[hi]-vals[lo])*(pos-lo)


def write_csv(path, rows, fields):
    with path.open("w", newline="", encoding="utf-8") as f:
        w=csv.DictWriter(f, fieldnames=fields, extrasaction="ignore"); w.writeheader(); w.writerows(rows)


def fnum(row,key):
    val=row.get(key)
    return float(val) if val not in (None,"") else None

def inum(row,key):
    val=row.get(key)
    return int(val) if val not in (None,"") else None

arrival_rows=[]; service_sets=[]; quality_runs=[]
for idx, run_dir in enumerate(RUNS,1):
    run_id=f"service_run_{idx}"
    inputs=read_csv(run_dir/"inputs.csv")
    arrivals=read_csv(run_dir/"perception_received.csv")
    sched_events=read_csv(run_dir/"scheduler_events.csv")
    perceptions=read_csv(run_dir/"perception.csv")
    decisions=read_csv(run_dir/"decisions.csv")
    frames=read_csv(run_dir/"frames.csv")
    im={r["frame_id"]:r for r in inputs}
    ar={r["frame_id"]:r for r in arrivals}
    pe={r["frame_id"]:r for r in perceptions}
    de={r["frame_id"]:r for r in decisions}
    fr={r["frame_id"]:r for r in frames}
    duplicates={"inputs":len(inputs)-len(im),"scheduler_arrivals":len(arrivals)-len(ar),
                "perception":len(perceptions)-len(pe),"decisions":len(decisions)-len(de)}
    missing_scheduler=sorted(set(im)-set(ar),key=int)
    missing_service=sorted(set(ar)-set(pe),key=int)
    missing_input=sorted(set(pe)-set(im),key=int)
    missing_decision=sorted(set(im)-set(de),key=int)
    no_source=[fid for fid,r in im.items() if r.get("source_frame_index","")=="" or r.get("video_loop_index","")==""]
    ts_errors=[]; bad_service=[]; out=[]
    for fid, inp in sorted(im.items(),key=lambda z:int(z[0])):
        a=ar.get(fid,{}); p=pe.get(fid,{}); d=de.get(fid,{})
        src=inum(inp,"inject_monotonic_ns")
        sch=inum(p,"scheduler_arrival_monotonic_ns")
        deq=inum(p,"dequeue_monotonic_ns")
        start=inum(p,"dequeue_monotonic_ns")
        infstart=inum(p,"inference_start_monotonic_ns")
        complete=inum(p,"callback_complete_monotonic_ns")
        pub=inum(p,"perception_publish_call_monotonic_ns")
        cb=inum(d,"decision_receive_monotonic_ns")
        dout=inum(d,"decision_output_monotonic_ns")
        vals=[src,sch,deq,complete,pub,cb,dout]
        if any(x is None for x in vals): ts_errors.append(f"{fid}: missing monotonic boundary")
        elif not (src<=sch<=deq<=complete and pub<=cb<=dout and src<=sch):
            ts_errors.append(f"{fid}: invalid event ordering")
        service=fnum(p,"worker_busy_time_ms")
        detector=fnum(p,"detector_call_ms")
        if service is None or service<=0: bad_service.append(fid)
        key=(run_id,inum(inp,"source_frame_index"),inum(inp,"video_loop_index"))
        row={"run_id":run_id,"frame_id_run_local":fid,"source_frame_index":key[1],"video_loop_index":key[2],
             "source_arrival_time_monotonic_ns":src,"scheduler_arrival_time_monotonic_ns":sch,
             "worker_start_time_monotonic_ns":start,"inference_start_time_monotonic_ns":infstart,
             "worker_complete_time_monotonic_ns":complete,"perception_publish_time_monotonic_ns":pub,
             "decision_callback_time_monotonic_ns":cb,"decision_output_time_monotonic_ns":dout,
             "worker_busy_time_ms":service,"detector_call_ms":detector,
             "source_video_time_sec":fnum(inp,"video_time_sec"),"processing_status":p.get("processing_status","")}
        arrival_rows.append({k:v for k,v in row.items() if k not in ("worker_start_time_monotonic_ns","inference_start_time_monotonic_ns","worker_complete_time_monotonic_ns","perception_publish_time_monotonic_ns","decision_callback_time_monotonic_ns","decision_output_time_monotonic_ns","worker_busy_time_ms","detector_call_ms","processing_status")})
        if p: out.append(row)
    services=[r for r in out if r["worker_busy_time_ms"] is not None]
    times=[r["scheduler_arrival_time_monotonic_ns"] for r in arrival_rows if r["run_id"]==run_id]
    svc=[r["worker_busy_time_ms"] for r in services]
    q=json.load((run_dir/"summary.json").open())
    state=json.load((run_dir/"scheduler_state.json").open()) if (run_dir/"scheduler_state.json").exists() else {}
    event_counts={}
    for ev in sched_events: event_counts[ev["event"]]=event_counts.get(ev["event"],0)+1
    service_sets.append(services)
    quality_runs.append({"run_id":run_id,"run_status":json.load((run_dir/"run_status.json").open()).get("state"),
        "summary_status":q.get("status"),"input_count":len(inputs),"scheduler_arrival_count":len(arrivals),
        "worker_complete_count":len(perceptions),"decision_count":len(decisions),
        "missing_scheduler_arrival_count":len(missing_scheduler),"missing_service_count":len(missing_service),
        "missing_input_for_service_count":len(missing_input),"missing_decision_count":len(missing_decision),
        "duplicate_ids":duplicates,"missing_source_identity_count":len(no_source),"timestamp_order_errors":ts_errors[:20],
        "timestamp_order_error_count":len(ts_errors),"invalid_or_missing_service_count":len(bad_service),
        "service_coverage_of_scheduler_arrivals":len(services)/len(arrivals) if arrivals else None,
        "queue_overflow_count":q.get("queue_overflow_count"),"scheduler_drop_count":q.get("scheduler_drop_count"),
        "scheduler_conservation_unaccounted_count":q.get("scheduler_conservation_unaccounted_count"),
        "max_queue_depth":q.get("scheduler_max_queue_depth"),"queue_final_depth":q.get("scheduler_current_queue_depth"),
        "queue_drain_time_ms":q.get("worker_drain_duration_ms"),
        "scheduler_event_task_complete_count":event_counts.get("task_complete",0),
        "processing_error_count":event_counts.get("processing_error",0),
        "pending_count":len(q.get("scheduler_unfinished_frame_ids",[])),
        "independent_conservation_unaccounted":len(arrivals)-event_counts.get("task_complete",0)-q.get("queue_overflow_count",0)-event_counts.get("processing_error",0)-len(q.get("scheduler_unfinished_frame_ids",[])),
        "service_worker_busy_p50_ms":statistics.median(svc) if svc else None,"service_worker_busy_p90_ms":pctl(svc,.9),
        "service_worker_busy_p95_ms":pctl(svc,.95),"service_worker_busy_mean_ms":statistics.mean(svc) if svc else None,
        "detector_p50_ms":statistics.median([r["detector_call_ms"] for r in services if r["detector_call_ms"] is not None]),
        "detector_p95_ms":pctl([r["detector_call_ms"] for r in services if r["detector_call_ms"] is not None],.95),
        "worker_started_and_stopped":bool(state.get("worker_start_monotonic_ns") and state.get("worker_stop_monotonic_ns")),
        "worker_shutdown_complete":state.get("shutdown_complete"),"worker_alive_after_drain":state.get("worker_alive"),
        "worker_remaining_after_drain":state.get("remaining_task_count"),
        "input_monotonic_strictly_increasing":all(times[i]<times[i+1] for i in range(len(times)-1)),
        "source_identity_unique_per_run":len({(r["source_frame_index"],r["video_loop_index"]) for r in arrival_rows if r["run_id"]==run_id})==len([r for r in arrival_rows if r["run_id"]==run_id]),
        "service_outlier_iqr_ids":[]})
    # Keep full service rows, including no source identity only as quality failure (never silently fabricate).
    service_file=OUT/f"service_trace_{idx}.csv"
    fields=list(services[0]) if services else []
    write_csv(service_file,services,fields)
    vals=[r["worker_busy_time_ms"] for r in services]
    if vals:
        q1,q3=pctl(vals,.25),pctl(vals,.75); low=max(0,q1-3*(q3-q1)); high=q3+3*(q3-q1)
        outlier=[r["frame_id_run_local"] for r in services if not low<=r["worker_busy_time_ms"]<=high]
        quality_runs[-1]["service_outlier_iqr_ids"]=outlier
        quality_runs[-1]["service_outlier_iqr_count"]=len(outlier)

write_csv(OUT/"arrival_trace.csv",arrival_rows,list(arrival_rows[0]) if arrival_rows else [])

# Causal estimator benchmark: service_run_1 is calibration only; runs 2 and 3 are test.
cal=[r["worker_busy_time_ms"] for r in service_sets[0] if r["worker_busy_time_ms"] is not None]
methods=[("fixed_mean",None,None),("fixed_p90",None,None),("ewma_alpha_0_1",None,.1),
         ("rolling_mean_n50",50,None),("rolling_p90_n20",20,None),
         ("rolling_p90_n50",50,None),("rolling_p90_n100",100,None)]
pred_rows=[]; eval_summary=[]
for testset in service_sets[1:]:
    run_id=testset[0]["run_id"] if testset else "unknown"
    for method,n,alpha in methods:
        history=list(cal[-n:]) if n else list(cal)
        ewma=statistics.mean(cal)
        for ix,row in enumerate(testset):
            actual=row["worker_busy_time_ms"]
            if method=="fixed_mean": pred=statistics.mean(cal)
            elif method=="fixed_p90": pred=pctl(cal,.9)
            elif method=="ewma_alpha_0_1": pred=ewma
            elif method=="rolling_mean_n50": pred=statistics.mean(history[-50:])
            elif method.startswith("rolling_p90"): pred=pctl(history,.9)
            err=pred-actual
            pred_rows.append({"test_run_id":run_id,"method":method,"sequence_index":ix,
                "frame_id_run_local":row["frame_id_run_local"],"source_frame_index":row["source_frame_index"],
                "video_loop_index":row["video_loop_index"],"prediction_time_worker_start_ns":row["worker_start_time_monotonic_ns"],
                "predicted_service_ms":pred,"actual_service_ms":actual,"prediction_error_ms":err,
                "absolute_error_ms":abs(err),"underestimate":err<0,"overestimate":err>0,
                "history_count_before_prediction":len(history) if method.startswith("rolling") else len(cal)})
            # The observation becomes available only after this task has completed.
            history.append(actual)
            if n: history=history[-n:]
            if method=="ewma_alpha_0_1": ewma=(alpha*actual)+(1-alpha)*ewma
        prs=[x for x in pred_rows if x["test_run_id"]==run_id and x["method"]==method]
        for segment in range(3):
            part=prs[segment*len(prs)//3:(segment+1)*len(prs)//3]
            eval_summary.append({"test_run_id":run_id,"method":method,"segment":segment+1,
                "n":len(part),"actual_mean_ms":statistics.mean(x["actual_service_ms"] for x in part),
                "predicted_mean_ms":statistics.mean(x["predicted_service_ms"] for x in part),
                "mean_error_ms":statistics.mean(x["prediction_error_ms"] for x in part),
                "mae_ms":statistics.mean(x["absolute_error_ms"] for x in part),
                "underestimate_ratio":sum(x["underestimate"] for x in part)/len(part),
                "overestimate_ratio":sum(x["overestimate"] for x in part)/len(part)})
write_csv(OUT/"estimator_predictions.csv",pred_rows,list(pred_rows[0]) if pred_rows else [])
write_csv(OUT/"estimator_by_segment.csv",eval_summary,list(eval_summary[0]) if eval_summary else [])
estimator_summary=[]
for test_run in sorted({r["test_run_id"] for r in pred_rows}):
    for method,_,_ in methods:
        xs=[r for r in pred_rows if r["test_run_id"]==test_run and r["method"]==method]
        errs=[r["prediction_error_ms"] for r in xs]; abses=[r["absolute_error_ms"] for r in xs]
        estimator_summary.append({"test_run_id":test_run,"method":method,"n":len(xs),
            "mean_actual_ms":statistics.mean(r["actual_service_ms"] for r in xs),
            "mean_predicted_ms":statistics.mean(r["predicted_service_ms"] for r in xs),
            "mean_error_ms":statistics.mean(errs),"mean_absolute_error_ms":statistics.mean(abses),
            "p50_absolute_error_ms":statistics.median(abses),"p95_absolute_error_ms":pctl(abses,.95),
            "underestimate_ratio":sum(e<0 for e in errs)/len(errs),
            "overestimate_ratio":sum(e>0 for e in errs)/len(errs),"exact_ratio":sum(e==0 for e in errs)/len(errs)})
write_csv(OUT/"estimator_summary.csv",estimator_summary,list(estimator_summary[0]) if estimator_summary else [])

# Historical independent handoff records: report stages separately and by run load/policy.
handoff_rows=[]
roots=[ROOT/"06_resources/results/baseline/e1a_1_detection_handoff_20261124",
       ROOT/"06_resources/results/baseline/e2_latest_only_20261124/formal"]
for root in roots:
    for hp in root.rglob("handoff_frames.csv"):
        cp=hp.parent/"config.json"
        if not cp.exists(): continue
        cfg=json.load(cp.open())
        dmap={r["frame_id"]:r for r in read_csv(hp.parent/"decisions.csv")} if (hp.parent/"decisions.csv").exists() else {}
        pmap={r["frame_id"]:r for r in read_csv(hp.parent/"perception.csv")} if (hp.parent/"perception.csv").exists() else {}
        for r in read_csv(hp):
            if r.get("publish_to_callback_wait_ms") in (None,""): continue
            wait=float(r["publish_to_callback_wait_ms"])
            d=dmap.get(r.get("frame_id"),{})
            pframe=pmap.get(r.get("frame_id"),{})
            entry=int(d["decision_receive_monotonic_ns"]) if d.get("decision_receive_monotonic_ns") else None
            output=int(d["decision_output_monotonic_ns"]) if d.get("decision_output_monotonic_ns") else None
            dur=(output-entry)/1e6 if entry is not None and output is not None else None
            pub=int(pframe["perception_publish_call_monotonic_ns"]) if pframe.get("perception_publish_call_monotonic_ns") else None
            total=(output-pub)/1e6 if pub is not None and output is not None else None
            handoff_rows.append({"source_run":hp.parent.name,"fps":cfg.get("fps"),"policy":cfg.get("perception_mode"),
                "queue_capacity":cfg.get("scheduler_capacity"),"frame_id_run_local":r.get("frame_id"),
                "publish_to_callback_entry_ms":wait,"callback_entry_to_decision_output_ms":dur,
                "perception_publish_to_decision_output_ms":total,"parse_status":r.get("parse_status"),"decision_status":r.get("decision_status")})
write_csv(OUT/"handoff_trace.csv",handoff_rows,list(handoff_rows[0]) if handoff_rows else [])
handoff_stats=[]
keys=sorted({(r["source_run"],r["fps"],r["policy"],r["queue_capacity"]) for r in handoff_rows},key=lambda x:(str(x[1]),str(x[2]),str(x[0])))
for key in keys:
    rs=[r for r in handoff_rows if (r["source_run"],r["fps"],r["policy"],r["queue_capacity"])==key]
    for stage,col in [("publish_to_callback_entry","publish_to_callback_entry_ms"),("callback_entry_to_decision_output","callback_entry_to_decision_output_ms"),("perception_publish_to_decision_output","perception_publish_to_decision_output_ms")]:
        xs=[r[col] for r in rs if r[col] is not None]
        if xs: handoff_stats.append({"source_run":key[0],"fps":key[1],"policy":key[2],"queue_capacity":key[3],"stage":stage,
            "n":len(xs),"mean_ms":statistics.mean(xs),"p50_ms":statistics.median(xs),"p90_ms":pctl(xs,.9),"p95_ms":pctl(xs,.95),"max_ms":max(xs)})
write_csv(OUT/"handoff_statistics.csv",handoff_stats,list(handoff_stats[0]) if handoff_stats else [])
fixed_h=[]
for fps in (105.0,120.0):
    xs=[float(r["perception_publish_to_decision_output_ms"]) for r in handoff_rows
        if r["fps"] is not None and float(r["fps"])==fps and r["perception_publish_to_decision_output_ms"] is not None]
    fixed_h.append({"load_fps":fps,"calibration_source":"pooled historical E1-A.2/E1-B1/E2 handoff rows at same load; all policies pooled",
        "sample_count":len(xs),"fixed_h_p50_ms":statistics.median(xs) if xs else None,
        "fixed_h_p90_ms":pctl(xs,.9) if xs else None,"fixed_h_p95_ms":pctl(xs,.95) if xs else None,
        "ablation_h_zero_ms":0,"strategy_specific":False})
write_csv(OUT/"handoff_fixed_estimates.csv",fixed_h,list(fixed_h[0]))

# Per-run environment evidence; resources.csv is per-process; host before/after temperature not recorded.
host={"created_utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"python":sys.version,"platform":platform.platform(),
      "host_loadavg_now":None,"thermal_zone_snapshots_now":[]}
try:
    host["host_loadavg_now"]=Path("/proc/loadavg").read_text().strip()
except OSError: pass
for t in Path("/sys/class/thermal").glob("thermal_zone*/temp"):
    try: host["thermal_zone_snapshots_now"].append({"path":str(t),"value":t.read_text().strip()})
    except OSError: pass
(OUT/"host_environment_snapshot_after_runs.json").write_text(json.dumps(host,indent=2)+"\n",encoding="utf-8")

# File hashes and config identity.
quality={"schema_version":1,"runs":quality_runs,
 "trajectory_count":len(RUNS),"independent_runs":len(RUNS)==3,
 "all_run_status_completed":all(r["run_status"]=="completed" and r["summary_status"]=="valid_logs" for r in quality_runs),
 "all_scheduler_arrivals_completed":all(r["scheduler_arrival_count"]==r["worker_complete_count"] for r in quality_runs),
 "all_inputs_arrived_at_scheduler":all(r["input_count"]==r["scheduler_arrival_count"] for r in quality_runs),
 "all_decisions_completed_after_drain":all(r["worker_complete_count"]==r["decision_count"] for r in quality_runs),
 "all_independent_conservation_zero":all(r["independent_conservation_unaccounted"]==0 for r in quality_runs),
 "all_source_keys_present_unique":all(r["missing_source_identity_count"]==0 and r["source_identity_unique_per_run"] for r in quality_runs),
 "all_timestamps_ordered":all(r["timestamp_order_error_count"]==0 for r in quality_runs),
 "all_workers_stopped_and_drained":all(r["worker_started_and_stopped"] and r["worker_shutdown_complete"] and not r["worker_alive_after_drain"] and r["worker_remaining_after_drain"]==0 for r in quality_runs),
 "unexplained_missing_tasks":sum(r["missing_scheduler_arrival_count"]+r["missing_service_count"]+r["missing_input_for_service_count"] for r in quality_runs),
 "note":"IQR outliers are flagged only; no service samples are removed or imputed. Host thermal/load before/after was not captured by ROS runner; post-run snapshot is not a substitute.",
 "files_sha256":{}}
for p in sorted(OUT.glob("*.csv")):
    quality["files_sha256"][p.name]=sha(p)
for run_dir in RUNS:
    for name in ["inputs.csv","perception_received.csv","perception.csv","decisions.csv","frames.csv","resources.csv","config.json","summary.json"]:
        path=run_dir/name
        if path.exists(): quality["files_sha256"][f"{run_dir.name}/{name}"]=sha(path)
(OUT/"trace_quality_report.json").write_text(json.dumps(quality,indent=2,allow_nan=False)+"\n",encoding="utf-8")

config={"date":"2026-11-24","worker_calibration":{"model":"YOLO26n","image_size":320,"device":"cpu","mode":"fifo_worker","worker_count":1,
 "video":"06_resources/samples/baseline_video.mp4","video_sha256":sha(ROOT/"06_resources/samples/baseline_video.mp4"),"requested_fps":60,"duration_sec":30,
 "loop_video":True,"scheduler_capacity_waiting_tasks":4096,"overflow_continue_flag":True,"ros_queues":{"image_pub":1,"image_sub":1,"detection_pub":1,"decision_sub":10,"decision_pub":1},
 "resource_interval_sec":0.5,"repeat_count":3,"run_ids":[p.name for p in RUNS]},
 "time_semantics":{"source_arrival_time":"inputs.inject_monotonic_ns","scheduler_arrival_time":"perception.scheduler_arrival_monotonic_ns","worker_start_time":"perception.dequeue_monotonic_ns","worker_complete_time":"perception.callback_complete_monotonic_ns","perception_publish_time":"perception.perception_publish_call_monotonic_ns","decision_callback_time":"decisions.decision_receive_monotonic_ns","decision_output_time":"decisions.decision_output_monotonic_ns","deadline_scheduler":"scheduler_arrival + D","deadline_end_to_end":"source_arrival + D"},
 "code_sha256_by_run":{p.name:json.load((p/"config.json").open()).get("code_sha256") for p in RUNS},
 "all_runs_same_code_sha256":len({json.dumps(json.load((p/"config.json").open()).get("code_sha256"),sort_keys=True) for p in RUNS})==1,
 "estimator_split":{"calibration_run":"service_run_1","test_runs":["service_run_2","service_run_3"],"rolling_window_sizes":[20,50,100],"ewma_alpha":0.1,"updates":"after each observed completed service; current/future service excluded"},
 "command_template":"source /opt/ros/noetic/setup.bash && /home/wu/miniforge3/envs/dnn01/bin/python -m 00_baseline.scripts.run_ros_experiment run ... --perception-mode fifo_worker --scheduler-capacity 4096 --fps 60 --duration 30 --loop-video --output <unique run dir>"}
(OUT/"calibration_config.json").write_text(json.dumps(config,indent=2,allow_nan=False)+"\n",encoding="utf-8")
print(json.dumps({"quality":quality,"handoff_groups":len(handoff_stats),"estimator_rows":len(pred_rows),"estimator_summary_rows":len(estimator_summary)},indent=2))
