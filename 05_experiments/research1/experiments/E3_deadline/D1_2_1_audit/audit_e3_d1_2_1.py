"""Audit E3-D1.2 statistics without mutating its original result directory."""
import csv, json, math, statistics, shutil
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D  # noqa: F401

from uav01_experiments.paths import project_root, data_root, results_root, safe_results_path

ROOT=project_root()
DATA_ROOT=data_root()
OLD=DATA_ROOT/"results_old/research1/E3_deadline/simulator/e3_d1_2_deadline_simulator_20261124"
OUT=safe_results_path(results_root()/"E3_deadline/D1_2_1_audit/model_audit")

def read(path):
    with Path(path).open(newline="",encoding="utf-8") as f:return list(csv.DictReader(f))
def write(path,rows,fields=None):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if not rows:return
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=fields or list(rows[0]),extrasaction="ignore");w.writeheader();w.writerows(rows)
def median(vals):return statistics.median(vals) if vals else None
def dominated(candidate,others,objectives):
    for other in others:
        if other is candidate:continue
        ge=all(other[o]>=candidate[o] for o in objectives)
        gt=any(other[o]>candidate[o] for o in objectives)
        if ge and gt:return True
    return False

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    shutil.copy2(OLD/"pareto_points.csv",OUT/"pareto_points_before.csv")
    old_metrics=read(OLD/"deadline_metrics.csv")
    corrected=[]
    for source in old_metrics:
        r=dict(source)
        n=int(r["arrivals"]); late=int(r["late_completed"]); done=int(r["completed"])
        r["deadline_miss_rate_completed"]=late/done if done else ""
        r["late_completion_fraction_of_arrivals"]=late/n if n else ""
        # The previous arrival-based field was a late-completion fraction, never a total failure rate.
        r.pop("miss_rate_completed",None);r.pop("miss_rate_arrivals",None)
        rejects=int(r["admission_reject"]);full=int(r["queue_full_reject"])
        expired=int(r["expiration_drop"]);superceded=int(r["superseded"])
        discarded=rejects+full+expired+superceded
        r["total_discard_count"]=discarded
        r["total_discard_rate"]=discarded/n if n else ""
        r["non_completed_count"]=n-done # separate from late-completed tasks
        corrected.append(r)
    write(OUT/"deadline_metrics.csv",corrected)
    # Corrected per-condition summary with named mean/median and variability.
    grouping=("load_fps","policy","capacity_waiting_tasks","deadline_basis","deadline_budget_ms","handoff_mode",
      "estimator","actual_service_multiplier","service_source_type")
    grouped=defaultdict(list)
    for r in corrected:grouped[tuple(r[k] for k in grouping)].append(r)
    numeric=("deadline_miss_rate_completed","late_completion_fraction_of_arrivals","admission_reject_rate",
      "queue_full_reject_rate","expiration_drop_rate","superseded_rate","total_discard_rate",
      "final_completion_ratio","on_time_throughput_fps","total_completed_throughput_fps",
      "aoi_active_mean_ms","aoi_active_p95_ms","aoi_active_peak_ms","queue_wait_p95_ms")
    agg=[]
    for key,rs in grouped.items():
        row=dict(zip(grouping,key));row["replicate_count"]=len(rs)
        for name in numeric:
            vs=[float(r[name]) for r in rs if r.get(name) not in (None,"")]
            row[f"mean_{name}"]=statistics.mean(vs) if vs else ""
            row[f"median_{name}"]=median(vs);row[f"min_{name}"]=min(vs) if vs else ""
            row[f"max_{name}"]=max(vs) if vs else ""
            row[f"sd_{name}"]=statistics.stdev(vs) if len(vs)>1 else (0 if vs else "")
        agg.append(row)
    write(OUT/"deadline_metrics_by_condition.csv",agg)
    # Candidate set is the main E2E/H-fixed/Rolling-P90/unit-scale strategy comparison.
    eligible=[r for r in agg if r["deadline_basis"]=="e2e" and r["handoff_mode"]=="h_fixed" and
      float(r["actual_service_multiplier"])==1 and r["estimator"]=="rolling_p90_n50" and int(r["replicate_count"])==3 and
      (r["policy"]!="deadline_aware_fifo" or int(r["capacity_waiting_tasks"])==4)]
    prev={(int(r["load_fps"]),float(r["deadline_budget_ms"]),r["policy"]):r["pareto_nondominated"]=="True"
          for r in read(OLD/"pareto_points.csv")}
    pareto_rows=[]
    for r in eligible:
        peers=[q for q in eligible if q["load_fps"]==r["load_fps"] and q["deadline_budget_ms"]==r["deadline_budget_ms"]]
        row={"load_fps":int(r["load_fps"]),"deadline_budget_ms":float(r["deadline_budget_ms"]),
          "policy":r["policy"],"capacity_waiting_tasks":r["capacity_waiting_tasks"],
          "mean_on_time_throughput_fps":float(r["mean_on_time_throughput_fps"]),
          "mean_aoi_active_p95_ms":float(r["mean_aoi_active_p95_ms"]),
          "mean_total_discard_rate":float(r["mean_total_discard_rate"]),
          "mean_admission_reject_rate":float(r["mean_admission_reject_rate"]),
          "mean_queue_full_reject_rate":float(r["mean_queue_full_reject_rate"]),
          "mean_expiration_drop_rate":float(r["mean_expiration_drop_rate"]),
          "mean_superseded_rate":float(r["mean_superseded_rate"])}
        obj2=(row["mean_on_time_throughput_fps"],-row["mean_aoi_active_p95_ms"])
        obj3=(*obj2,-row["mean_total_discard_rate"])
        def is_dominated(obj, dimensions):
            for other in peers:
                o2=(float(other["mean_on_time_throughput_fps"]),-float(other["mean_aoi_active_p95_ms"]))
                oo=(*o2,-float(other["mean_total_discard_rate"]))
                candidate=oo if dimensions==3 else o2
                if all(a>=b for a,b in zip(candidate,obj)) and any(a>b for a,b in zip(candidate,obj)):
                    return True
            return False
        row["pareto_nondominated_2d"]=not is_dominated(obj2,2)
        row["pareto_nondominated_3d_discard"]=not is_dominated(obj3,3)
        row["previous_pareto_nondominated"]=prev.get((row["load_fps"],row["deadline_budget_ms"],row["policy"]),False)
        row["pareto_nondominated"]=row["pareto_nondominated_3d_discard"]
        row["previous_to_3d_status_change"]=("newly_nondominated" if row["pareto_nondominated"] and not row["previous_pareto_nondominated"]
          else "no_longer_nondominated" if row["previous_pareto_nondominated"] and not row["pareto_nondominated"] else "unchanged")
        pareto_rows.append(row)
    write(OUT/"pareto_points.csv",pareto_rows)
    write(OUT/"pareto_points_2d.csv",pareto_rows)
    write(OUT/"pareto_points_3d_discard.csv",pareto_rows)
    write(OUT/"pareto_frontier_comparison.csv",pareto_rows)
    make_pareto_plots(pareto_rows)
    counts={}
    for view,key in (("previous_4d","previous_pareto_nondominated"),("2d_throughput_aoi","pareto_nondominated_2d"),
                     ("3d_add_discard","pareto_nondominated_3d_discard")):
        counts[view]={"nondominated":sum(r[key] for r in pareto_rows),"total":len(pareto_rows)}
    changes=defaultdict(int)
    for r in pareto_rows:changes[r["previous_to_3d_status_change"]]+=1
    changes_by_policy={}
    for pol in sorted({r["policy"] for r in pareto_rows}):
        subset=[r for r in pareto_rows if r["policy"]==pol]
        changes_by_policy[pol]={"previous_frontier":sum(r["previous_pareto_nondominated"] for r in subset),
          "new_2d_frontier":sum(r["pareto_nondominated_2d"] for r in subset),
          "new_3d_frontier":sum(r["pareto_nondominated_3d_discard"] for r in subset),
          "newly_nondominated_vs_previous":sum(r["previous_to_3d_status_change"]=="newly_nondominated" for r in subset)}
    (OUT/"pareto_audit_summary.json").write_text(json.dumps({"frontier_counts":counts,"old_frontier_definition":"on-time throughput, P95 AoI, admission reject, expiration drop; did not include queue-full reject or supersede",
      "new_view_2":"maximize on-time throughput and minimize P95 AoI",
      "new_view_3":"maximize on-time throughput; minimize P95 AoI and total discard rate",
      "old_to_new_3d_status_changes":dict(changes),"changes_by_policy":changes_by_policy},indent=2)+"\n")
    print(json.dumps({"deadline_rows":len(corrected),"aggregate_rows":len(agg),"pareto_rows":len(pareto_rows),"frontier_counts":counts,"status_changes":dict(changes)},indent=2))

def make_pareto_plots(rows):
    out=OUT/"pareto";out.mkdir(parents=True,exist_ok=True)
    colors={"fifo_k1":"#1f77b4","fifo_k4":"#ff7f0e","fifo_k16":"#2ca02c","fifo_k512":"#d62728","latest_only":"#9467bd","deadline_aware_fifo":"#111111"}
    labels={"fifo_k1":"FIFO K=1","fifo_k4":"FIFO K=4","fifo_k16":"FIFO K=16","fifo_k512":"FIFO K=512","latest_only":"Latest-only","deadline_aware_fifo":"Deadline-aware K=4"}
    for load in (105,120):
        rs=[r for r in rows if r["load_fps"]==load]
        fig,ax=plt.subplots(figsize=(8.4,5.2))
        for policy in colors:
            q=[r for r in rs if r["policy"]==policy]
            if not q:continue
            ax.scatter([r["mean_aoi_active_p95_ms"] for r in q],[r["mean_on_time_throughput_fps"] for r in q],
              c=colors[policy],label=labels[policy],alpha=.5,s=23)
            front=[r for r in q if r["pareto_nondominated_2d"]]
            if front:ax.scatter([r["mean_aoi_active_p95_ms"] for r in front],[r["mean_on_time_throughput_fps"] for r in front],
              facecolors="none",edgecolors=colors[policy],s=85,linewidths=1.3)
        ax.set_xlabel("Time-weighted P95 AoI (ms; minimize)");ax.set_ylabel("On-time throughput (tasks/s; maximize)")
        ax.set_title(f"2-objective Pareto view ({load} FPS; circles = 2D non-dominated)");ax.legend(fontsize=8);fig.tight_layout();fig.savefig(out/f"pareto_2d_{load}fps.png");plt.close(fig)
        fig=plt.figure(figsize=(9,6));ax=fig.add_subplot(111,projection="3d")
        for policy in colors:
            q=[r for r in rs if r["policy"]==policy]
            if not q:continue
            ax.scatter([r["mean_aoi_active_p95_ms"] for r in q],[r["mean_on_time_throughput_fps"] for r in q],
              [r["mean_total_discard_rate"] for r in q],c=colors[policy],label=labels[policy],alpha=.55,s=21)
            front=[r for r in q if r["pareto_nondominated_3d_discard"]]
            if front:ax.scatter([r["mean_aoi_active_p95_ms"] for r in front],[r["mean_on_time_throughput_fps"] for r in front],
              [r["mean_total_discard_rate"] for r in front],facecolors="none",edgecolors=colors[policy],s=85,linewidths=1.3)
        ax.set_xlabel("P95 AoI (ms; min)");ax.set_ylabel("On-time throughput (tasks/s; max)");ax.set_zlabel("Total discard rate (min)")
        ax.set_title(f"3-objective Pareto view incl. all discards ({load} FPS)");ax.legend(fontsize=7);fig.tight_layout();fig.savefig(out/f"pareto_3d_discard_{load}fps.png");plt.close(fig)

if __name__=="__main__":main()
