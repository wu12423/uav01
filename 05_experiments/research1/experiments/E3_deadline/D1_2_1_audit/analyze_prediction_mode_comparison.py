"""Summarize paired Frozen/Refreshed comparisons on three observed 105 FPS runs."""
import csv,statistics,gzip,json
from collections import defaultdict
from pathlib import Path
import matplotlib.pyplot as plt

from uav01_experiments.paths import project_root, data_root, results_root, safe_results_path

ROOT=project_root()
DATA_ROOT=data_root()
OUT=safe_results_path(results_root()/"E3_deadline/D1_2_1_audit/frozen_refreshed")

def read(p):
    with Path(p).open(newline="",encoding="utf-8") as f:return list(csv.DictReader(f))
def write(p,rows):
    if not rows:return
    with Path(p).open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),extrasaction="ignore");w.writeheader();w.writerows(rows)
def avg(xs):return statistics.mean(xs) if xs else None
def sd(xs):return statistics.stdev(xs) if len(xs)>1 else 0.0 if xs else None

def main():
    rows=read(OUT/"frozen_refreshed_metrics.csv")
    groups=defaultdict(list)
    for r in rows:groups[(int(float(r["deadline_budget_ms"])),r["queued_prediction_mode"])].append(r)
    metrics=("admission_reject_rate","expiration_drop_rate","queue_full_reject_rate","on_time_throughput_fps",
      "aoi_active_p95_ms","final_completion_ratio","late_completion_fraction_of_arrivals","deadline_miss_rate_completed")
    summary=[]
    for (d,mode),rs in sorted(groups.items()):
        row={"load_fps":105,"deadline_budget_ms":d,"queued_prediction_mode":mode,"replicate_count":len(rs)}
        for m in metrics:
            vals=[float(r[m]) for r in rs if r.get(m) not in (None,"")]
            row[f"mean_{m}"]=avg(vals);row[f"sd_{m}"]=sd(vals);row[f"min_{m}"]=min(vals) if vals else None;row[f"max_{m}"]=max(vals) if vals else None
        summary.append(row)
    write(OUT/"frozen_refreshed_summary.csv",summary)
    paired=[]
    for d in (50,75,100):
        frozen={int(r["replicate"]):r for r in rows if int(float(r["deadline_budget_ms"]))==d and r["queued_prediction_mode"]=="frozen"}
        refreshed={int(r["replicate"]):r for r in rows if int(float(r["deadline_budget_ms"]))==d and r["queued_prediction_mode"]=="refreshed"}
        for rep in sorted(set(frozen)&set(refreshed)):
            row={"load_fps":105,"deadline_budget_ms":d,"replicate":rep}
            for m in metrics:
                a=float(frozen[rep][m]);b=float(refreshed[rep][m]);row[f"frozen_{m}"]=a;row[f"refreshed_{m}"]=b;row[f"delta_refreshed_minus_frozen_{m}"]=b-a
            paired.append(row)
    write(OUT/"frozen_refreshed_paired_deltas.csv",paired)
    scenarios={r["scenario_id"]:r for r in rows}
    task_counts={}
    with gzip.open(OUT/"frozen_refreshed_tasks.csv.gz","rt",newline="",encoding="utf-8") as f:
        for t in csv.DictReader(f):task_counts[t["scenario_id"]]=task_counts.get(t["scenario_id"],0)+1
    checks=[]
    for r in rows:
        sid=r["scenario_id"];checks.append({"scenario_id":sid,"task_rows":task_counts.get(sid,0),
          "scheduler_arrivals":int(r["scheduler_arrival_count"]),"task_conservation_unaccounted":int(r["conservation_unaccounted_count"]),
          "observed_105_service_trace":r["service_source_type"]=="observed_high_load",
          "passed":task_counts.get(sid,0)==int(r["scheduler_arrival_count"]) and int(r["conservation_unaccounted_count"])==0 and r["service_source_type"]=="observed_high_load"})
    pairs=[]
    for d in (50,75,100):
        for rep in (1,2,3):
            a=next(r for r in rows if int(float(r["deadline_budget_ms"]))==d and int(r["replicate"])==rep and r["queued_prediction_mode"]=="frozen")
            b=next(r for r in rows if int(float(r["deadline_budget_ms"]))==d and int(r["replicate"])==rep and r["queued_prediction_mode"]=="refreshed")
            pairs.append({"deadline_budget_ms":d,"replicate":rep,"frozen_trace_sha256":a["source_trace_sha256"],
              "refreshed_trace_sha256":b["source_trace_sha256"],"same_trace":a["source_trace_sha256"]==b["source_trace_sha256"]})
    (OUT/"frozen_refreshed_integrity.json").write_text(json.dumps({"scenario_count":len(rows),"all_scenario_checks_pass":all(c["passed"] for c in checks),
      "task_row_and_arrival_counts_match":all(c["task_rows"]==c["scheduler_arrivals"] for c in checks),
      "all_task_conservation_checks_zero":all(c["task_conservation_unaccounted"]==0 for c in checks),
      "all_same_trace_pairs":all(p["same_trace"] for p in pairs),"scenario_checks":checks,"paired_trace_checks":pairs},indent=2)+"\n")
    figdir=OUT/"figures";figdir.mkdir(parents=True,exist_ok=True)
    plotmetrics=[("admission_reject_rate","Admission reject rate"),("expiration_drop_rate","Expiration drop rate"),
      ("on_time_throughput_fps","On-time throughput (tasks/s)"),("aoi_active_p95_ms","P95 AoI (ms)"),
      ("final_completion_ratio","Final completion ratio")]
    fig,axs=plt.subplots(2,3,figsize=(12,7));axs=axs.flat
    for ax,(m,label) in zip(axs,plotmetrics):
        for mode in ("frozen","refreshed"):
            q=sorted((r for r in summary if r["queued_prediction_mode"]==mode),key=lambda x:x["deadline_budget_ms"])
            ax.plot([r["deadline_budget_ms"] for r in q],[r[f"mean_{m}"] for r in q],marker="o",label=mode)
        ax.set_xlabel("Deadline (ms)");ax.set_ylabel(label);ax.grid(True,alpha=.25)
    axs[0].legend();axs[-1].axis("off");fig.suptitle("Frozen vs Refreshed queued service estimates (105 FPS, 3 observed runs, H=0)");fig.tight_layout()
    fig.savefig(figdir/"frozen_refreshed_comparison.png");plt.close(fig)
    print(f"conditions={len(summary)} paired_runs={len(paired)}")

if __name__=="__main__":main()
