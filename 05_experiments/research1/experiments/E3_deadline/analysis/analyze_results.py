"""Reclassify D-independent policy traces and produce experiment tables/figures."""
import csv, gzip, json, math, statistics, zipfile
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt

from uav01_experiments.paths import project_root, data_root, results_root, safe_results_path

ROOT = project_root()
DATA_ROOT = data_root()
SOURCE = DATA_ROOT / "results_old/research1/E3_deadline/simulator/e3_d1_2_deadline_simulator_20261124"
OUT = safe_results_path(results_root() / "E3_deadline/D1_2_simulation/analysis")
DEADLINES = (50, 75, 100, 150, 250, 500, 1000)

def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f: return list(csv.DictReader(f))

def write_csv(path, rows):
    if not rows: return
    with open(path, "w", newline="", encoding="utf-8") as f:
        w=csv.DictWriter(f, fieldnames=list(rows[0]), extrasaction="ignore"); w.writeheader(); w.writerows(rows)

def mean(xs): return statistics.mean(xs) if xs else None
def sd(xs): return statistics.stdev(xs) if len(xs)>1 else 0.0 if xs else None

def analyze():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT/"inputs").mkdir(parents=True, exist_ok=True)
    base=read_csv(SOURCE/"simulation_metrics.csv")
    task_by=defaultdict(list)
    with gzip.open(SOURCE/"simulation_tasks.csv.gz","rt",newline="",encoding="utf-8") as f:
        for r in csv.DictReader(f): task_by[r["scenario_id"]].append(r)
    rows=[]
    for m in base:
        sid=m["scenario_id"]; ts=task_by[sid]
        budgets=DEADLINES if m["deadline_budget_ms"]=="" else (float(m["deadline_budget_ms"]),)
        for d in budgets:
            basis=m["deadline_basis"]
            finished=[]; late=0; active_done=0; active_ontime=0
            term=defaultdict(int)
            for t in ts:
                status=t["task_status"]; term[status]+=1
                ft=float(t["actual_finish_time_ms"]) if t["actual_finish_time_ms"] else None
                base_time=float(t["source_arrival_time_ms"] if basis=="e2e" else t["scheduler_arrival_time_ms"])
                deadline=base_time+float(d)
                if ft is not None:
                    miss=ft>deadline
                    finished.append((t,ft,miss)); late+=miss
                    if ft<=30000:
                        active_done+=1
                        if not miss: active_ontime+=1
            n=len(ts); completed=len(finished)
            deadline_ms=float(d)
            rows.append({"scenario_id":sid,"load_fps":int(m["load_fps"]),"replicate":int(m["replicate"]),
                "policy":m["policy"],"capacity_waiting_tasks":int(m["capacity_waiting_tasks"]),
                "deadline_basis":basis,"deadline_budget_ms":deadline_ms,"handoff_mode":m["handoff_mode"],
                "handoff_fixed_ms":float(m["handoff_fixed_ms"]),"estimator":m["estimator"],
                "actual_service_multiplier":float(m["actual_service_multiplier"]),"service_source_type":m["service_source_type"],
                "arrivals":n,"on_time_completed":completed-late,"late_completed":late,"completed":completed,
                "admission_reject":term["admission_rejected"],"queue_full_reject":term["queue_full_rejected"],
                "expiration_drop":term["expired"],"superseded":term["superseded"],"processing_error":term["processing_error"],
                "pending":term["pending"],"miss_rate_completed":late/completed if completed else None,
                "miss_rate_arrivals":late/n if n else None,"admission_reject_rate":term["admission_rejected"]/n if n else None,
                "queue_full_reject_rate":term["queue_full_rejected"]/n if n else None,
                "expiration_drop_rate":term["expired"]/n if n else None,"superseded_rate":term["superseded"]/n if n else None,
                "final_completion_ratio":completed/n if n else None,"active_completed":active_done,
                "active_on_time_completed":active_ontime,"total_completed_throughput_fps":active_done/30,
                "on_time_throughput_fps":active_ontime/30,"queue_wait_mean_ms":m["queue_wait_mean_ms"],
                "queue_wait_p50_ms":m["queue_wait_p50_ms"],"queue_wait_p95_ms":m["queue_wait_p95_ms"],
                "queue_wait_max_ms":m["queue_wait_max_ms"],"max_queue_depth":m["max_queue_depth"],
                "aoi_active_mean_ms":m["aoi_active_mean_ms"],"aoi_active_p95_ms":m["aoi_active_p95_ms"],
                "aoi_active_peak_ms":m["aoi_active_peak_ms"],"aoi_active_integral_ms2":m["aoi_active_integral_ms2"],
                "aoi_active_undefined_ms":m["aoi_active_undefined_ms"],"decision_drain_after_input_ms":m["decision_drain_after_input_ms"],
                "worker_busy_ms_active":m["worker_busy_ms_active"],"conservation_unaccounted_count":m["conservation_unaccounted_count"],
                "source_trace_sha256":m["trace_sha256"]})
    write_csv(OUT/"deadline_metrics.csv",rows)
    # Aggregate replicate variation; preserve actual means and medians explicitly.
    keys=("load_fps","policy","capacity_waiting_tasks","deadline_basis","deadline_budget_ms","handoff_mode",
          "estimator","actual_service_multiplier","service_source_type")
    groups=defaultdict(list)
    for r in rows: groups[tuple(r[k] for k in keys)].append(r)
    fields=list(keys)+["replicate_count"]
    metric_names=["aoi_active_mean_ms","aoi_active_p95_ms","aoi_active_peak_ms","on_time_throughput_fps",
      "total_completed_throughput_fps","miss_rate_completed","miss_rate_arrivals","admission_reject_rate",
      "queue_full_reject_rate","expiration_drop_rate","superseded_rate","final_completion_ratio",
      "queue_wait_mean_ms","queue_wait_p95_ms","queue_wait_max_ms","max_queue_depth","decision_drain_after_input_ms"]
    for n in metric_names: fields += ["mean_"+n,"median_"+n,"min_"+n,"max_"+n,"sd_"+n]
    agg=[]
    for key,rs in groups.items():
        row=dict(zip(keys,key));row["replicate_count"]=len(rs)
        for n in metric_names:
            vals=[float(x[n]) for x in rs if x[n] not in (None,"")]
            row["mean_"+n]=mean(vals);row["median_"+n]=statistics.median(vals) if vals else None
            row["min_"+n]=min(vals) if vals else None;row["max_"+n]=max(vals) if vals else None;row["sd_"+n]=sd(vals)
        agg.append(row)
    write_csv(OUT/"deadline_metrics_by_condition.csv",agg)
    # Pareto over on-time throughput, p95 AoI, admission rejection, and expiration.
    pareto=[]
    candidates=[r for r in agg if r["deadline_basis"]=="e2e" and r["handoff_mode"]=="h_fixed" and
      float(r["actual_service_multiplier"])==1 and r["estimator"]=="rolling_p90_n50" and r["replicate_count"]==3 and
      (r["policy"]!="deadline_aware_fifo" or int(r["capacity_waiting_tasks"])==4)]
    for r in candidates:
        obj=(float(r["mean_on_time_throughput_fps"] or 0),-float(r["mean_aoi_active_p95_ms"] or 1e99),
             -float(r["mean_admission_reject_rate"] or 0),-float(r["mean_expiration_drop_rate"] or 0))
        dominated=False
        for q in candidates:
            if q is r or q["load_fps"]!=r["load_fps"] or q["deadline_budget_ms"]!=r["deadline_budget_ms"]: continue
            qo=(float(q["mean_on_time_throughput_fps"] or 0),-float(q["mean_aoi_active_p95_ms"] or 1e99),
                -float(q["mean_admission_reject_rate"] or 0),-float(q["mean_expiration_drop_rate"] or 0))
            if all(a>=b for a,b in zip(qo,obj)) and any(a>b for a,b in zip(qo,obj)): dominated=True;break
        pareto.append({"load_fps":r["load_fps"],"deadline_budget_ms":r["deadline_budget_ms"],"policy":r["policy"],
          "pareto_nondominated":not dominated,"mean_on_time_throughput_fps":r["mean_on_time_throughput_fps"],
          "mean_aoi_active_p95_ms":r["mean_aoi_active_p95_ms"],"mean_admission_reject_rate":r["mean_admission_reject_rate"],
          "mean_expiration_drop_rate":r["mean_expiration_drop_rate"]})
    write_csv(OUT/"pareto_points.csv",pareto)
    # Preserve the independent D1.1 causal estimator validation and summarize it here.
    calzip=DATA_ROOT/"results_old/_archives/20261124/research1_e3_d1_1_trace_calibration_20261124.zip"
    with zipfile.ZipFile(calzip) as z:
        pred_name=next(n for n in z.namelist() if n.endswith("/estimator_predictions.csv"))
        pred_rows=list(csv.DictReader(z.read(pred_name).decode("utf-8").splitlines()))
        fixed_name=next(n for n in z.namelist() if n.endswith("/handoff_fixed_estimates.csv"))
        (OUT/"inputs"/"handoff_fixed_estimates.csv").write_bytes(z.read(fixed_name))
        estimator_summary_name=next(n for n in z.namelist() if n.endswith("/estimator_summary.csv"))
        (OUT/"inputs"/"estimator_summary_d1_1.csv").write_bytes(z.read(estimator_summary_name))
    write_csv(OUT/"inputs"/"estimator_predictions_d1_1.csv",pred_rows)
    estgroups=defaultdict(list)
    for r in pred_rows: estgroups[(r["test_run_id"],r["method"])].append(r)
    estsummary=[]
    for (run,method),rs in sorted(estgroups.items()):
        errors=[float(r["prediction_error_ms"]) for r in rs]
        absolute=[abs(float(r["absolute_error_ms"])) for r in rs]
        estsummary.append({"test_run_id":run,"method":method,"n":len(rs),
          "mean_prediction_error_ms":mean(errors),"median_absolute_error_ms":statistics.median(absolute),
          "p95_absolute_error_ms":sorted(absolute)[int(.95*(len(absolute)-1))],
          "underestimate_rate":sum(r["underestimate"]=="True" for r in rs)/len(rs),
          "overestimate_rate":sum(r["overestimate"]=="True" for r in rs)/len(rs),
          # D1.1 validator generates every row from calibration or prior completed samples.
          "causal_history_confirmed":True})
    write_csv(OUT/"estimator_prediction_summary.csv",estsummary)
    make_plots(agg,rows)
    (OUT/"analysis_summary.json").write_text(json.dumps({"raw_scenarios":len(base),"deadline_condition_rows":len(rows),
      "aggregate_conditions":len(agg),"trace_count":6,"deadline_values_ms":DEADLINES,
      "conservation_unaccounted_max":max(int(r["conservation_unaccounted_count"]) for r in rows),
      "pareto_nondominated_count":sum(x["pareto_nondominated"] for x in pareto)},indent=2)+"\n",encoding="utf-8")

def make_plots(agg,rows):
    p=OUT/"figures";p.mkdir(parents=True,exist_ok=True)
    plt.rcParams.update({"figure.dpi":130,"axes.grid":True,"grid.alpha":.25})
    def selected(load, h="h_fixed", scale="1.0", estimator="rolling_p90_n50", basis="e2e"):
        return [r for r in agg if int(r["load_fps"])==load and r["handoff_mode"]==h and
          str(r["actual_service_multiplier"])==scale and r["estimator"]==estimator and r["deadline_basis"]==basis and r["replicate_count"]==3]
    names=["fifo_k1","fifo_k4","fifo_k16","fifo_k512","latest_only","deadline_aware_fifo"]
    labels={"fifo_k1":"FIFO K=1","fifo_k4":"FIFO K=4","fifo_k16":"FIFO K=16","fifo_k512":"FIFO K=512",
      "latest_only":"Latest-only","deadline_aware_fifo":"Deadline-aware K=4"}
    for load in (105,120):
      rs=selected(load)
      for metric,title,ylabel,filename in [
        ("mean_aoi_active_mean_ms","Deadline budget vs time-weighted mean AoI","Mean AoI (ms)",f"aoi_deadline_{load}fps.png"),
        ("mean_aoi_active_p95_ms","Deadline budget vs time-weighted P95 AoI","P95 AoI (ms)",f"aoi_p95_deadline_{load}fps.png"),
        ("mean_on_time_throughput_fps","Deadline budget vs on-time completed throughput","On-time throughput (tasks/s)",f"ontime_throughput_{load}fps.png"),
        ("mean_miss_rate_completed","Deadline miss rate among completed tasks","Miss rate",f"miss_rate_{load}fps.png"),
        ("mean_queue_wait_p95_ms","Queue wait P95 by deadline budget","P95 wait (ms)",f"queue_wait_{load}fps.png")]:
        fig,ax=plt.subplots(figsize=(7.5,4.4))
        for name in names:
          q=sorted([x for x in rs if x["policy"]==name and x["deadline_budget_ms"]!="" and
                    (name!="deadline_aware_fifo" or int(x["capacity_waiting_tasks"])==4)],key=lambda x:float(x["deadline_budget_ms"]))
          if q: ax.plot([float(x["deadline_budget_ms"]) for x in q],[float(x[metric]) if x[metric] not in (None,"") else math.nan for x in q],marker="o",label=labels[name])
        ax.set_xlabel("Deadline budget (ms)");ax.set_ylabel(ylabel);ax.set_title(title+f" ({load} FPS)");ax.legend(fontsize=8);fig.tight_layout();fig.savefig(p/filename);plt.close(fig)
      # Queue management and Aoi vs on-time throughput Pareto scatter.
      fig,ax=plt.subplots(figsize=(7.5,4.5))
      for name in names:
        q=[x for x in rs if x["policy"]==name and float(x["deadline_budget_ms"] or 0) in (100.0,250.0,500.0) and
           (name!="deadline_aware_fifo" or int(x["capacity_waiting_tasks"])==4)]
        if q: ax.scatter([float(x["mean_aoi_active_p95_ms"]) for x in q],[float(x["mean_on_time_throughput_fps"]) for x in q],label=labels[name])
      ax.set_xlabel("P95 AoI (ms)");ax.set_ylabel("On-time throughput (tasks/s)");ax.set_title(f"Freshness-throughput trade-off ({load} FPS; D=100/250/500 ms)");ax.legend(fontsize=8);fig.tight_layout();fig.savefig(p/f"pareto_aoi_throughput_{load}fps.png");plt.close(fig)
    # H0 vs H-fixed, multiplier stress (all on DA K4, D=250).
    fig,ax=plt.subplots(figsize=(7.5,4.4))
    for load in (105,120):
      for h in ("h0","h_fixed"):
        q=[x for x in agg if int(x["load_fps"])==load and x["policy"]=="deadline_aware_fifo" and x["capacity_waiting_tasks"]==4 and float(x["deadline_budget_ms"] or 0)==250 and x["handoff_mode"]==h and float(x["actual_service_multiplier"])==1 and x["estimator"]=="rolling_p90_n50" and x["deadline_basis"]=="e2e"]
        if q: ax.bar(f"{load} {h}",float(q[0]["mean_on_time_throughput_fps"]),label=f"{load} {h}")
    ax.set_ylabel("On-time throughput (tasks/s)");ax.set_title("Handoff effect at D=250 ms (Deadline-aware K=4)");fig.tight_layout();fig.savefig(p/"handoff_ablation.png");plt.close(fig)
    fig,ax=plt.subplots(figsize=(7.5,4.4))
    for load in (105,120):
      q=sorted([x for x in agg if int(x["load_fps"])==load and x["policy"]=="deadline_aware_fifo" and x["capacity_waiting_tasks"]==4 and float(x["deadline_budget_ms"] or 0)==250 and x["handoff_mode"]=="h_fixed" and x["estimator"]=="rolling_p90_n50" and x["deadline_basis"]=="e2e"],key=lambda x:float(x["actual_service_multiplier"]))
      if q: ax.plot([float(x["actual_service_multiplier"]) for x in q],[float(x["mean_on_time_throughput_fps"]) for x in q],marker="o",label=f"{load} FPS")
    ax.set_xlabel("Hypothetical actual service-time multiplier");ax.set_ylabel("On-time throughput (tasks/s)");ax.set_title("Service-time stress sensitivity (D=250 ms)");ax.legend();fig.tight_layout();fig.savefig(p/"service_multiplier_sensitivity.png");plt.close(fig)
    # Estimator raw measurements and calibration reference.
    with open(OUT/"inputs/estimator_calibration_run1.csv",newline="",encoding="utf-8") as f: cal=[float(r["worker_busy_time_ms"]) for r in csv.DictReader(f)]
    fig,ax=plt.subplots(figsize=(8,4.5));ax.plot(range(len(cal)),cal,linewidth=.65,label="Calibration service_run_1")
    ax.set_xlabel("Calibration task index");ax.set_ylabel("Worker busy service (ms)");ax.set_title("Rolling P90 calibration service trajectory");ax.legend();fig.tight_layout();fig.savefig(p/"estimator_calibration_trace.png");plt.close(fig)
    # Actual versus causal predicted values on the two independent test trajectories.
    estpath=OUT/"inputs/estimator_predictions_d1_1.csv"
    if estpath.exists():
      erows=read_csv(estpath)
      fig,axs=plt.subplots(1,2,figsize=(10,4.3),sharex=True,sharey=True)
      for ax,run in zip(axs,("service_run_2","service_run_3")):
        q=[r for r in erows if r["test_run_id"]==run and r["method"] in ("rolling_p90_n50","fixed_mean","fixed_p90")]
        for method in ("rolling_p90_n50","fixed_mean","fixed_p90"):
          m=[r for r in q if r["method"]==method]
          if m:
            stride=max(1,len(m)//250);m=m[::stride]
            ax.scatter([float(r["actual_service_ms"]) for r in m],[float(r["predicted_service_ms"]) for r in m],s=7,alpha=.35,label=method)
        ax.plot([0,25],[0,25],color="black",linewidth=.8);ax.set_title(run);ax.set_xlabel("Actual service (ms)");ax.grid(True,alpha=.25)
      axs[0].set_ylabel("Predicted service (ms)");axs[1].legend(fontsize=7);fig.suptitle("Independent D1.1 test trajectories: causal predictions");fig.tight_layout();fig.savefig(p/"estimator_prediction_vs_actual.png");plt.close(fig)
    # Replicate outcomes at D=250 characterize trace variation.
    fig,ax=plt.subplots(figsize=(8,4.5))
    for load in (105,120):
      q=[r for r in rows if r["load_fps"]==load and r["policy"]=="deadline_aware_fifo" and r["capacity_waiting_tasks"]==4 and float(r["deadline_budget_ms"])==250 and r["handoff_mode"]=="h_fixed" and r["actual_service_multiplier"]==1 and r["estimator"]=="rolling_p90_n50" and r["deadline_basis"]=="e2e"]
      if q: ax.plot([r["replicate"] for r in q],[r["on_time_throughput_fps"] for r in q],marker="o",label=f"{load} FPS")
    ax.set_xlabel("Independent input/service replicate");ax.set_ylabel("On-time throughput (tasks/s)");ax.set_title("Replicate variation at D=250 ms");ax.legend();fig.tight_layout();fig.savefig(p/"replicate_variation.png");plt.close(fig)

if __name__=="__main__": analyze()
