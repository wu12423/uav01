"""Run Frozen versus Refreshed queue prediction on measured 105 FPS traces."""
import csv, gzip, json, hashlib
from pathlib import Path

from uav01_collaboration.simulator import DiscreteEventSimulator
from uav01_experiments.research1.experiments.E3_deadline.common.trace_loader import (
    load_calibration_service_values, load_task_specs,
)

from uav01_experiments.paths import project_root, data_root, results_root, safe_results_path

PROJECT_ROOT=project_root()
DATA_ROOT=data_root()
SOURCE=DATA_ROOT/"results_old/research1/E3_deadline/simulator/e3_d1_2_deadline_simulator_20261124"
OUTPUT=safe_results_path(results_root()/"E3_deadline/D1_2_1_audit/frozen_refreshed")
DEADLINES=(50,75,100)

def main():
    OUTPUT.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((SOURCE/"inputs/trace_manifest.json").read_text())
    calibration=load_calibration_service_values(SOURCE/"inputs/estimator_calibration_run1.csv")
    metrics=[]; count=0
    with gzip.open(OUTPUT/"frozen_refreshed_tasks.csv.gz","wt",newline="",encoding="utf-8") as tf, \
         gzip.open(OUTPUT/"frozen_refreshed_events.csv.gz","wt",newline="",encoding="utf-8") as ef:
        tw=csv.DictWriter(tf,fieldnames=["scenario_id","queued_prediction_mode","deadline_budget_ms","load_fps","replicate",
          "task_id","run_id","source_frame_index","video_loop_index","source_arrival_time_ms","scheduler_arrival_time_ms",
          "actual_service_time_ms","estimated_at_admission_ms","estimated_at_start_ms","predicted_finish_at_admission_ms",
          "absolute_deadline_ms","actual_finish_time_ms","service_start_time_ms","service_complete_time_ms","handoff_complete_time_ms",
          "queue_wait_ms","task_status","deadline_miss","prediction_error_ms","service_source","service_sample_id"])
        ew=csv.DictWriter(ef,fieldnames=["scenario_id","queued_prediction_mode","event_sequence","time_ms","event","task_id",
          "run_id","source_frame_index","video_loop_index","task_status","queue_depth","worker_task_id",
          "estimated_service_time_ms","predicted_finish_time_ms","actual_service_time_ms","reason","related_task_id"])
        tw.writeheader(); ew.writeheader()
        for meta in manifest["runs"]:
            if int(meta["fps"])!=105: continue
            specs=load_task_specs(SOURCE/"inputs"/meta["sim_input_file"])
            for d in DEADLINES:
                for mode in ("frozen","refreshed"):
                    sid=f"105fps_r{meta['run_id'][-1]}_deadline_aware_k4_D{d}_H0_{mode}"
                    tlog=lambda row,s=sid,m=mode:{**row,"scenario_id":s,"queued_prediction_mode":m,
                      "deadline_budget_ms":d,"load_fps":105,"replicate":int(meta["run_id"][-1])}
                    elog=lambda row,s=sid,m=mode:{**row,"scenario_id":s,"queued_prediction_mode":m}
                    sim=DiscreteEventSimulator(specs,calibration,"deadline_aware_fifo",4,d,"e2e",0,"h0",
                      "rolling_p90_n50",1.0,30000.0,lambda row:ew.writerow(elog(row)),lambda row:tw.writerow(tlog(row)),
                      queued_prediction_mode=mode)
                    result,_=sim.run()
                    result.pop("deadline_miss_rate_arrivals",None)  # use the explicit late-completion name in exported audit tables
                    metrics.append({"scenario_id":sid,"load_fps":105,"replicate":int(meta["run_id"][-1]),
                      "deadline_budget_ms":d,"handoff_mode":"h0","estimator":"rolling_p90_n50",
                      "policy":"deadline_aware_fifo_k4","queued_prediction_mode":mode,
                      "service_source_type":"observed_high_load","source_trace_sha256":meta["sim_input_sha256"],**result})
                    count+=1
    with (OUTPUT/"frozen_refreshed_metrics.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(metrics[0]));w.writeheader();w.writerows(metrics)
    def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    from uav01_collaboration import simulator, policies, service_estimator
    sources={"simulator.py":sha(Path(simulator.__file__)),"policies.py":sha(Path(policies.__file__)),
      "service_estimator.py":sha(Path(service_estimator.__file__)),
      "run_prediction_mode_comparison.py":sha(Path(__file__))}
    (OUTPUT/"run_manifest.json").write_text(json.dumps({"scenarios":count,"deadline_ms":DEADLINES,
      "queue_prediction_modes":["frozen","refreshed"],"loads_fps":[105],"replicates":[1,2,3],
      "policy":"Deadline-aware FIFO K=4","handoff":"H=0","estimator":"Rolling P90 N=50",
      "input_manifest_sha256":sha(SOURCE/"inputs/trace_manifest.json"),
      "estimator_calibration_sha256":sha(SOURCE/"inputs/estimator_calibration_run1.csv"),
      "simulation_code_sha256":sources,
      "refresh_trigger":"each scheduler task arrival; update waiting tasks from only completed history before scoring incoming task",
      "same_inputs_and_service_trajectories":True},indent=2)+"\n")
    print(f"completed_scenarios={count}")

if __name__=="__main__": main()
