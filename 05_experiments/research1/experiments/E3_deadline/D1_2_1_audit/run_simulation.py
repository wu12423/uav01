"""CLI for repeatable Deadline/FIFO/Latest offline simulation runs."""

import argparse
import csv
import gzip
import hashlib
import itertools
import json
import random
import statistics
from pathlib import Path

from uav01_collaboration.simulator import DiscreteEventSimulator
from uav01_experiments.research1.experiments.E3_deadline.common.trace_loader import (
    build_sim_inputs, load_calibration_service_values, load_task_specs,
)

from uav01_experiments.paths import project_root, data_root, results_root, safe_results_path

PROJECT_ROOT = project_root()
DATA_ROOT = data_root()
OUTPUT = results_root() / "E3_deadline/D1_2_1_audit/simulation"
DEADLINES = (50, 75, 100, 150, 250, 500, 1000)
POLICIES = (("fifo_k1", 1), ("fifo_k4", 4), ("fifo_k16", 16),
            ("fifo_k512", 512), ("latest_only", 1), ("deadline_aware_fifo", 4))


class GzipCsvSink:
    def __init__(self, path, fields):
        self.stream = gzip.open(path, "wt", newline="", encoding="utf-8", compresslevel=6)
        self.writer = csv.DictWriter(self.stream, fieldnames=fields, extrasaction="ignore")
        self.writer.writeheader()

    def __call__(self, row):
        self.writer.writerow(row)

    def close(self):
        self.stream.close()


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_all(args):
    out = safe_results_path(args.output)
    if out.exists() and any(out.iterdir()) and not args.overwrite:
        raise FileExistsError(f"simulation output directory is not empty: {out}; use a fresh directory")
    out.mkdir(parents=True, exist_ok=True)
    trace_dir = out / "inputs"
    manifest_path = trace_dir / "trace_manifest.json"
    if args.build_inputs or not manifest_path.exists():
        build_sim_inputs(trace_dir)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    calibration_path = trace_dir / manifest["estimator_calibration"]["file"]
    calibration = load_calibration_service_values(calibration_path)
    traces = []
    for run in manifest["runs"]:
        traces.append((run, load_task_specs(trace_dir / run["sim_input_file"])))
    active_end_ms = 30000.0
    metrics_path = out / "simulation_metrics.csv"
    if metrics_path.exists() and not args.overwrite:
        raise FileExistsError(f"simulation output already exists: {metrics_path}; use a fresh directory")
    task_sink = GzipCsvSink(out / "simulation_tasks.csv.gz", [
        "scenario_id", "task_id", "run_id", "source_frame_index", "video_loop_index",
        "source_arrival_time_ms", "scheduler_arrival_time_ms", "absolute_deadline_ms",
        "actual_service_time_ms", "estimated_at_admission_ms", "estimated_at_start_ms",
        "predicted_finish_at_admission_ms", "actual_finish_time_ms", "service_start_time_ms",
        "service_complete_time_ms", "handoff_complete_time_ms", "queue_wait_ms", "task_status",
        "deadline_miss", "prediction_error_ms", "service_source", "service_sample_id"])
    event_sink = GzipCsvSink(out / "simulation_events.csv.gz", [
        "scenario_id", "event_sequence", "time_ms", "event", "task_id", "run_id",
        "source_frame_index", "video_loop_index", "task_status", "queue_depth", "worker_task_id",
        "estimated_service_time_ms", "predicted_finish_time_ms", "actual_service_time_ms",
        "reason", "related_task_id"])
    metrics_fields = ["scenario_id", "load_fps", "replicate", "policy", "capacity_waiting_tasks",
        "deadline_basis", "deadline_budget_ms", "handoff_mode", "handoff_fixed_ms", "estimator",
        "actual_service_multiplier", "service_source_type", "scheduler_arrival_count",
        "on_time_completed_count", "late_completed_count", "completed_count", "admission_reject_count",
        "queue_full_reject_count", "expiration_drop_count", "superseded_count", "processing_error_count",
        "pending_count", "deadline_miss_rate_completed", "deadline_miss_rate_arrivals",
        "late_completion_fraction_of_arrivals", "admission_reject_rate",
        "queue_full_reject_rate", "expiration_drop_rate", "superseded_rate", "final_completion_ratio",
        "total_discard_count", "total_discard_rate",
        "active_completed_count", "active_on_time_completed_count", "total_completed_throughput_fps",
        "on_time_throughput_fps", "queue_wait_mean_ms", "queue_wait_p50_ms", "queue_wait_p95_ms",
        "queue_wait_max_ms", "max_queue_depth", "worker_busy_ms_total", "worker_busy_ms_active",
        "worker_idle_ms_active", "worker_drain_after_input_ms", "decision_drain_after_input_ms",
        "aoi_active_mean_ms", "aoi_active_p95_ms", "aoi_active_peak_ms", "aoi_active_integral_ms2",
        "aoi_active_coverage_ms", "aoi_active_undefined_ms", "aoi_drain_mean_ms", "aoi_drain_p95_ms",
        "aoi_drain_peak_ms", "aoi_drain_coverage_ms", "aoi_drain_undefined_ms",
        "conservation_accounted_count", "conservation_unaccounted_count", "trace_sha256"]
    mode = "w" if args.overwrite else "x"
    count = 0
    def write_ablation(mwriter, specs, meta, load_fps, replicate, deadline_ms,
                       handoff_ms, handoff_mode, policy_name, capacity,
                       estimator_name, service_scale, deadline_basis, scenario_id):
        nonlocal count
        def task_write(row): task_sink({"scenario_id": scenario_id, **row})
        def event_write(row): event_sink({"scenario_id": scenario_id, **row})
        sim = DiscreteEventSimulator(specs, calibration, policy_name, capacity,
            deadline_ms, deadline_basis, handoff_ms, handoff_mode, estimator_name,
            service_scale, active_end_ms, event_write, task_write)
        values, _ = sim.run()
        values.update({"scenario_id":scenario_id,"load_fps":load_fps,"replicate":replicate,
            "service_source_type":"observed_high_load" if load_fps==105 else "synthetic_empirical_bootstrap",
            "trace_sha256":meta["sim_input_sha256"]})
        mwriter.writerow(values)
        count += 1

    try:
        with metrics_path.open(mode, newline="", encoding="utf-8") as mstream:
            mwriter = csv.DictWriter(mstream, fieldnames=metrics_fields, extrasaction="ignore")
            mwriter.writeheader()
            for meta, base_specs in traces:
                load_fps = int(meta["fps"])
                replicate = int(meta["run_id"][-1])
                if args.load_fps and load_fps != args.load_fps: continue
                if args.replicate and replicate != args.replicate: continue
                service_type = "observed_high_load" if load_fps == 105 else "synthetic_empirical_bootstrap"
                for policy_name, capacity in POLICIES:
                    if args.max_scenarios and count >= args.max_scenarios: break
                    deadline_values = DEADLINES if policy_name == "deadline_aware_fifo" else (None,)
                    for deadline_ms in deadline_values:
                        if deadline_ms is not None and args.deadline_ms and deadline_ms != args.deadline_ms: continue
                        estimator_names = ["rolling_p90_n50"]
                        if policy_name == "deadline_aware_fifo":
                            if args.deadline_ms is None or deadline_ms == 100:
                                estimator_names.append("fixed_mean")
                        for estimator_name in estimator_names:
                            # Main H comparison at scale 1; service multipliers use H-fixed only.
                            conditions = [("h0", 0.0, 1.0), ("h_fixed", {105:25.459,120:25.685}[load_fps], 1.0)]
                            conditions.extend(("h_fixed", {105:25.459,120:25.685}[load_fps], scale)
                                             for scale in (1.1, 1.2))
                            if estimator_name == "fixed_mean":
                                conditions = [("h_fixed", {105:25.459,120:25.685}[load_fps], 1.0)]
                            # Avoid accidental duplicate main H-fixed condition in the sensitivity list.
                            seen = set()
                            for handoff_mode, handoff_ms, service_scale in conditions:
                                key = (handoff_mode, handoff_ms, service_scale)
                                if key in seen:
                                    continue
                                seen.add(key)
                                sim_deadline = deadline_ms if deadline_ms is not None else 1_000_000_000.0
                                deadline_tag = f"D{deadline_ms}" if deadline_ms is not None else "D_independent"
                                scenario_id = f"{load_fps}fps_r{replicate}_{policy_name}_{deadline_tag}_{handoff_mode}_{estimator_name}_S{service_scale:.1f}"
                                def task_write(row, sid=scenario_id):
                                    task_sink({"scenario_id": sid, **row})
                                def event_write(row, sid=scenario_id):
                                    event_sink({"scenario_id": sid, **row})
                                sim = DiscreteEventSimulator(base_specs, calibration,
                                    policy_name, capacity, sim_deadline, "e2e", handoff_ms,
                                    handoff_mode, estimator_name, service_scale,
                                    active_end_ms, event_write, task_write)
                                metrics, _ = sim.run()
                                metrics.update({"scenario_id":scenario_id,"load_fps":load_fps,
                                    "replicate":replicate,"service_source_type":service_type,
                                    "trace_sha256":meta["sim_input_sha256"]})
                                if deadline_ms is None:
                                    metrics["deadline_budget_ms"] = ""
                                mwriter.writerow(metrics)
                                count += 1
                                if policy_name == "deadline_aware_fifo" and capacity == 4 and estimator_name == "rolling_p90_n50" and deadline_ms is not None:
                                    # K=1 and Scheduler-deadline ablations are isolated from main E2E results.
                                    if handoff_mode == "h_fixed" and service_scale == 1.0:
                                        k1_id = f"{load_fps}fps_r{replicate}_deadline_aware_fifoK1_D{deadline_ms}_h_fixed_rolling_p90_n50_S1.0_e2e"
                                        write_ablation(mwriter, base_specs, meta, load_fps, replicate,
                                            deadline_ms, handoff_ms, handoff_mode,
                                            "deadline_aware_fifo", 1, estimator_name, 1.0,
                                            "e2e", k1_id)
                                        sch_id = f"{load_fps}fps_r{replicate}_deadline_aware_fifoK4_D{deadline_ms}_h_fixed_rolling_p90_n50_S1.0_scheduler"
                                        write_ablation(mwriter, base_specs, meta, load_fps, replicate,
                                            deadline_ms, handoff_ms, handoff_mode, policy_name,
                                            capacity, estimator_name, 1.0, "scheduler", sch_id)
                                if args.progress_every and count % args.progress_every == 0:
                                    print(f"completed_scenarios={count}", flush=True)
                                if args.max_scenarios and count >= args.max_scenarios: break
                            if args.max_scenarios and count >= args.max_scenarios: break
                        if args.max_scenarios and count >= args.max_scenarios: break
                    if args.max_scenarios and count >= args.max_scenarios: break
    finally:
        task_sink.close()
        event_sink.close()
    (out / "simulation_run_manifest.json").write_text(json.dumps({
        "scenario_count": count, "deadline_ms": DEADLINES, "active_window_ms": active_end_ms,
        "policies": POLICIES, "handoff": {"h0_ms":0,"h_fixed_ms_by_load":{"105":25.459,"120":25.685}},
        "deadline_basis": "e2e", "estimator_main": "rolling_p90_n50",
        "estimator_control": "fixed_mean on Deadline-aware FIFO K=4",
        "service_multipliers": [1.0,1.1,1.2], "random_seed": 120000,
        "input_manifest_sha256": sha256(manifest_path), "metrics_sha256": sha256(metrics_path),
        "task_log_sha256": sha256(out/"simulation_tasks.csv.gz"),
        "event_log_sha256": sha256(out/"simulation_events.csv.gz")}, indent=2) + "\n", encoding="utf-8")
    print(f"completed_scenarios={count}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default=str(OUTPUT))
    parser.add_argument("--build-inputs", action="store_true")
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--progress-every", type=int, default=100)
    parser.add_argument("--load-fps", type=int, choices=(105,120))
    parser.add_argument("--replicate", type=int, choices=(1,2,3))
    parser.add_argument("--deadline-ms", type=int, choices=DEADLINES)
    parser.add_argument("--max-scenarios", type=int)
    args = parser.parse_args()
    run_all(args)


if __name__ == "__main__":
    main()
