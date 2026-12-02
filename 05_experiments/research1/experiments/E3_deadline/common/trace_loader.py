"""Build and validate repeatable simulator traces from calibrated/history CSVs."""

import csv
import hashlib
import json
import random
import statistics
import zipfile
from pathlib import Path

from uav01_collaboration.task import TaskSpec

from uav01_experiments.paths import project_root, data_root

PROJECT_ROOT = project_root()
DATA_ROOT = data_root()
CALIBRATION_ZIP = DATA_ROOT / "results_old/_archives/20261124/research1_e3_d1_1_trace_calibration_20261124.zip"
HISTORICAL_ROOT = DATA_ROOT / "results_old/research1/E1_scheduling/fifo_overload/e1a_2_fifo_overload_20261124/formal"


def read_csv(path):
    with Path(path).open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def write_csv(path, rows, fields=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or (list(rows[0]) if rows else [])
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_calibration_services():
    with zipfile.ZipFile(CALIBRATION_ZIP) as archive:
        name = next(x for x in archive.namelist() if x.endswith("/service_trace_1.csv"))
        rows = list(csv.DictReader(archive.read(name).decode("utf-8").splitlines()))
    return [float(row["worker_busy_time_ms"]) for row in rows]


def _historical_run(fps, replicate):
    run_id = f"{int(fps)}fps_r{replicate}"
    folder = HISTORICAL_ROOT / run_id
    config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    inputs = read_csv(folder / "inputs.csv")
    scheduler_events = read_csv(folder / "scheduler_events.csv")
    perceptions = read_csv(folder / "perception.csv")
    input_map = {row["frame_id"]: row for row in inputs}
    arrival_map = {row["frame_id"]: row for row in scheduler_events if row["event"] == "scheduler_arrival"}
    service_map = {row["frame_id"]: row for row in perceptions}
    if len(arrival_map) != sum(row["event"] == "scheduler_arrival" for row in scheduler_events):
        raise ValueError(f"duplicate scheduler arrival in {run_id}")
    if not inputs:
        raise ValueError(f"empty replay trace {run_id}")
    origin = min(int(row["inject_monotonic_ns"]) for row in inputs)
    tasks = []
    missing_source = 0
    for fid, event in sorted(arrival_map.items(), key=lambda item: int(item[1]["time_monotonic_ns"])):
        if fid not in input_map:
            raise ValueError(f"Scheduler arrival without input in {run_id}: {fid}")
        source = input_map[fid]
        if source.get("source_frame_index") in (None, "") or source.get("video_loop_index") in (None, ""):
            missing_source += 1
        tasks.append({"task_id": f"{run_id}:{fid}", "run_id": run_id,
            "source_frame_index": int(source["source_frame_index"]),
            "video_loop_index": int(source["video_loop_index"]),
            "frame_id_run_local": fid,
            "source_arrival_time_ms": (int(source["inject_monotonic_ns"]) - origin) / 1e6,
            "scheduler_arrival_time_ms": (int(event["time_monotonic_ns"]) - origin) / 1e6,
            "actual_service_time_ms": None, "service_source": "", "service_sample_id": "",
            "source_video_time_sec": source.get("video_time_sec", "")})
    for row in tasks:
        fid = row["frame_id_run_local"]
        if fid in service_map and service_map[fid].get("worker_busy_time_ms") not in (None, ""):
            row["actual_service_time_ms"] = float(service_map[fid]["worker_busy_time_ms"])
            row["service_source"] = "observed_e1a2_105" if fps == 105 else "empirical_pool_e1a2_120"
            row["service_sample_id"] = f"{run_id}:{fid}" if fps == 105 else ""
    return tasks, {"run_id": run_id, "fps": fps, "config": config,
                   "input_count": len(inputs), "scheduler_arrival_count": len(tasks),
                   "service_count": sum(x["actual_service_time_ms"] is not None for x in tasks),
                   "source_identity_missing": missing_source,
                   "source_input_path": str(folder / "inputs.csv"),
                   "source_input_sha256": sha256(folder / "inputs.csv"),
                   "source_perception_path": str(folder / "perception.csv"),
                   "source_perception_sha256": sha256(folder / "perception.csv"),
                   "source_scheduler_events_sha256": sha256(folder / "scheduler_events.csv")}


def build_sim_inputs(output_dir):
    """Produce exact 105 FPS traces and source-conditioned 120 FPS bootstrap traces."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    run_data = {}
    metadata = []
    for fps in (105, 120):
        for replicate in (1, 2, 3):
            tasks, meta = _historical_run(fps, replicate)
            run_data[(fps, replicate)] = tasks
            metadata.append(meta)

    pool_by_source = {}
    pool_all = []
    sample_metadata = []
    for replicate in (1, 2, 3):
        tasks = run_data[(120, replicate)]
        for task in tasks:
            if task["actual_service_time_ms"] is None:
                continue
            value = task["actual_service_time_ms"]
            pool_all.append(value)
            pool_by_source.setdefault(task["source_frame_index"], []).append((value, task["service_sample_id"]))
            sample_metadata.append({"load_fps": 120, "source_run": task["run_id"],
                "source_frame_index": task["source_frame_index"], "video_loop_index": task["video_loop_index"],
                "frame_id_run_local": task["frame_id_run_local"], "worker_busy_time_ms": value})
    if not pool_all:
        raise ValueError("no measured 120 FPS service samples")

    trace_meta = {"schema_version": 1, "time_unit": "virtual milliseconds",
        "task_key": ["run_id", "source_frame_index", "video_loop_index"],
        "calibration_zip": str(CALIBRATION_ZIP), "calibration_zip_sha256": sha256(CALIBRATION_ZIP),
        "historical_directory": str(HISTORICAL_ROOT), "runs": [],
        "120fps_service_bootstrap": {"source": "E1-A.2 120fps completed FIFO service samples only",
            "sample_count": len(pool_all), "source_conditioned_by_source_frame": True,
            "replacement": "sampling with replacement, deterministic per replicate; not measured per-task trace",
            "fallback_global_sample_count": 0}}
    for meta in metadata:
        fps = meta["fps"]
        rep = int(meta["run_id"][-1])
        tasks = run_data[(fps, rep)]
        if fps == 105:
            if meta["input_count"] != meta["scheduler_arrival_count"] or meta["service_count"] != meta["scheduler_arrival_count"]:
                raise ValueError(f"105 FPS trace is incomplete: {meta['run_id']}")
        else:
            rng = random.Random(120_000 + rep)
            fallbacks = 0
            for task in tasks:
                candidates = pool_by_source.get(task["source_frame_index"])
                if not candidates:
                    candidates = [(value, "global_pool") for value in pool_all]
                    fallbacks += 1
                value, sample_id = rng.choice(candidates)
                task["actual_service_time_ms"] = value
                task["service_source"] = "synthetic_source_conditioned_bootstrap_from_e1a2_120"
                task["service_sample_id"] = sample_id
            trace_meta["120fps_service_bootstrap"]["fallback_global_sample_count"] += fallbacks
            trace_meta["120fps_service_bootstrap"]["replicate_seeds"] = {f"120fps_r{i}": 120_000 + i for i in (1, 2, 3)}
            meta["service_source"] = "synthetic bootstrap from measured completed 120FPS E1-A.2 samples"
            meta["service_count"] = sum(t["actual_service_time_ms"] is not None for t in tasks)
        meta["ingress_gap_count"] = meta["input_count"] - meta["scheduler_arrival_count"]
        meta["service_coverage"] = meta["service_count"] / meta["scheduler_arrival_count"] if meta["scheduler_arrival_count"] else None
        meta["service_time_mean_ms"] = statistics.mean(t["actual_service_time_ms"] for t in tasks)
        meta["service_time_p95_ms"] = sorted(t["actual_service_time_ms"] for t in tasks)[int(.95 * (len(tasks) - 1))]
        filename = f"sim_input_{int(fps)}fps_r{rep}.csv"
        write_csv(output_dir / filename, tasks)
        meta["sim_input_file"] = filename
        meta["sim_input_sha256"] = sha256(output_dir / filename)
        trace_meta["runs"].append(meta)

    write_csv(output_dir / "observed_e1a2_120_service_samples.csv", sample_metadata)
    calibration = load_calibration_services()
    write_csv(output_dir / "estimator_calibration_run1.csv",
              [{"sample_index": i, "worker_busy_time_ms": value} for i, value in enumerate(calibration)])
    trace_meta["estimator_calibration"] = {"source": "E3-D1.1 service_run_1",
        "sample_count": len(calibration), "file": "estimator_calibration_run1.csv",
        "sha256": sha256(output_dir / "estimator_calibration_run1.csv"),
        "zip_entry_sha256": "169c1d0b25be8b2eb7bbe22ecfef0909eff1345b18569b21c7e8ed41711ea77b"}
    trace_meta["observed_120_service_pool_file"] = "observed_e1a2_120_service_samples.csv"
    trace_meta["observed_120_service_pool_sha256"] = sha256(output_dir / "observed_e1a2_120_service_samples.csv")
    (output_dir / "trace_manifest.json").write_text(json.dumps(trace_meta, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return trace_meta


def load_task_specs(path):
    rows = read_csv(path)
    specs = []
    for row in rows:
        service = float(row["actual_service_time_ms"])
        if service <= 0:
            raise ValueError(f"invalid actual service time for {row['task_id']}")
        specs.append(TaskSpec(task_id=row["task_id"], run_id=row["run_id"],
            source_frame_index=int(row["source_frame_index"]), video_loop_index=int(row["video_loop_index"]),
            source_arrival_time_ms=float(row["source_arrival_time_ms"]),
            scheduler_arrival_time_ms=float(row["scheduler_arrival_time_ms"]),
            actual_service_time_ms=service, service_source=row["service_source"],
            service_sample_id=row.get("service_sample_id", "")))
    return specs


def load_calibration_service_values(path):
    return [float(row["worker_busy_time_ms"]) for row in read_csv(path)]

