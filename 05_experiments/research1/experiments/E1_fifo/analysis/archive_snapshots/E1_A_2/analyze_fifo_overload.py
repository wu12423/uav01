"""Recompute FIFO overload metrics, integrity stages, and report figures from raw runs."""
import csv
import importlib
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = Path(__file__).resolve().parents[1]
PROJECT = Path(__file__).resolve().parents[5]
import sys
sys.path.insert(0, str(PROJECT))
aoi_metrics = importlib.import_module("00_baseline.experiment.metrics").aoi_metrics


def read_csv(path):
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def read_json(path, fallback=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else (fallback or {})


def number(row, key):
    value = row.get(key)
    return float(value) if value not in (None, "") else None


def quantile(values, fraction):
    values = sorted(values)
    if not values:
        return None
    position = (len(values) - 1) * fraction
    low = math.floor(position)
    high = math.ceil(position)
    return values[low] + (values[high] - values[low]) * (position - low)


def stats(values):
    return {"p50": quantile(values, .5), "p95": quantile(values, .95),
            "max": max(values) if values else None}


def replicate_stats(values):
    """Name replicate aggregates according to the statistic actually computed."""
    values = [float(value) for value in values if value is not None and math.isfinite(float(value))]
    return {"mean": statistics.mean(values) if values else None,
            "median": quantile(values, .5),
            "min": min(values) if values else None,
            "max": max(values) if values else None,
            "stddev": statistics.stdev(values) if len(values) > 1 else None}


def write_csv(path, rows, fields=None):
    if fields is None:
        fields = list(rows[0]) if rows else []
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def run_dirs():
    result = []
    for phase in ("short", "formal"):
        parent = OUT / phase
        if parent.exists():
            result.extend(sorted(p for p in parent.iterdir() if p.is_dir()))
    return result


def analyze_run(path):
    cfg = read_json(path / "config.json")
    status = read_json(path / "run_status.json")
    replay = read_json(path / "replay_state.json")
    scheduler = read_json(path / "scheduler_state.json")
    inputs = read_csv(path / "inputs.csv")
    receives = read_csv(path / "perception_received.csv")
    perceptions = read_csv(path / "perception.csv")
    scheduler_events = read_csv(path / "scheduler_events.csv")
    publish_events = read_csv(path / "detection_publish_events.csv")
    callbacks = read_csv(path / "detection_received.csv")
    decisions = read_csv(path / "decisions.csv")
    validation = read_json(path / "validation.json")
    error = read_json(path / "perception_error.json")

    input_map = {int(r["frame_id"]): r for r in inputs if r.get("frame_id")}
    receive_map = {int(r["frame_id"]): r for r in receives if r.get("frame_id")}
    perception_map = {int(r["frame_id"]): r for r in perceptions if r.get("frame_id")}
    decision_map = {int(r["frame_id"]): r for r in decisions if r.get("frame_id")}
    event_by_name = defaultdict(dict)
    for row in scheduler_events:
        fid = row.get("frame_id")
        if fid not in (None, ""):
            event_by_name[int(fid)][row["event"]] = row

    input_publish_ns = [int(r["publish_monotonic_ns"]) for r in inputs
                        if r.get("publish_monotonic_ns")]
    first_input = min(input_publish_ns) if input_publish_ns else None
    last_input = max(input_publish_ns) if input_publish_ns else None
    start = replay.get("observation_start_monotonic_ns")
    if start is None:
        start = first_input
    overflow_events = [r for r in scheduler_events if r.get("event") == "queue_overflow"]
    overflow_ns = min((int(r["time_monotonic_ns"]) for r in overflow_events), default=None)
    complete_window = replay.get("status") == "complete"
    if complete_window:
        end = int(replay["observation_end_monotonic_ns"])
        duration = (end - int(start)) / 1e9
        end_kind = "planned_observation_end"
    elif overflow_ns is not None:
        end = overflow_ns
        duration = (end - int(start)) / 1e9
        end_kind = "first_fifo_overflow"
    else:
        event_ends = [int(r["time_monotonic_ns"]) for r in scheduler_events
                      if r.get("time_monotonic_ns")]
        end = max(event_ends + input_publish_ns) if event_ends or input_publish_ns else start
        duration = (end - int(start)) / 1e9 if start is not None else 0
        end_kind = "last_observed_event"

    def in_active(ns):
        return ns is not None and start is not None and int(start) <= int(ns) <= int(end)

    event_types = ("scheduler_arrival", "enqueue", "dequeue", "task_complete",
                   "perception_publish", "queue_overflow", "processing_error")
    total_event_count = {name: sum(r.get("event") == name for r in scheduler_events)
                         for name in event_types}
    active_event_count = {name: sum(r.get("event") == name and in_active(r.get("time_monotonic_ns"))
                                    for r in scheduler_events) for name in event_types}

    active_input_ids = {fid for fid, r in input_map.items()
                        if in_active(r.get("publish_monotonic_ns"))}
    active_receive_ids = {fid for fid, r in receive_map.items()
                          if in_active(r.get("receive_monotonic_ns"))}
    active_arrival_ids = {int(r["frame_id"]) for r in scheduler_events
                          if r.get("event") == "scheduler_arrival" and in_active(r.get("time_monotonic_ns"))}
    active_enqueue_ids = {int(r["frame_id"]) for r in scheduler_events
                          if r.get("event") == "enqueue" and in_active(r.get("time_monotonic_ns"))}
    active_dequeue_ids = {int(r["frame_id"]) for r in scheduler_events
                          if r.get("event") == "dequeue" and in_active(r.get("time_monotonic_ns"))}
    active_perception_ids = {fid for fid, r in perception_map.items()
                             if in_active(r.get("perception_publish_call_monotonic_ns"))}
    active_detection_calls = {int(r["frame_id"]) for r in publish_events
                              if r.get("event") == "publish_call" and in_active(r.get("time_monotonic_ns"))}
    active_detection_returns = {int(r["frame_id"]) for r in publish_events
                                if r.get("event") == "publish_return" and in_active(r.get("time_monotonic_ns"))}
    callback_entries = [r for r in callbacks if r.get("event") == "callback_entry"
                        and in_active(r.get("callback_entry_monotonic_ns"))]
    callback_exits = [r for r in callbacks if r.get("event") == "callback_exit"
                      and in_active(r.get("callback_entry_monotonic_ns"))]
    parsed_exits = [r for r in callback_exits if r.get("parse_status") == "success"]
    active_decisions = {fid for fid, r in decision_map.items()
                        if in_active(r.get("decision_output_monotonic_ns"))}

    # Paired scheduler events provide accepted-frame waiting and service times, including drain tasks.
    waits_all, waits_active = [], []
    services_all, services_active = [], []
    frame_times = {}
    depth_events = []
    for r in scheduler_events:
        if r.get("event") in ("enqueue", "dequeue"):
            depth_events.append((int(r["time_monotonic_ns"]), r["event"],
                                 int(r.get("queue_depth") or 0)))
        if r.get("frame_id") not in (None, ""):
            by_event = event_by_name[int(r["frame_id"])]
            if r["event"] == "dequeue":
                frame_times.setdefault(int(r["frame_id"]), {})["dequeue"] = r
            elif r["event"] == "enqueue":
                frame_times.setdefault(int(r["frame_id"]), {})["enqueue"] = r
            elif r["event"] == "task_complete":
                frame_times.setdefault(int(r["frame_id"]), {})["complete"] = r
    for fid, events in frame_times.items():
        if "enqueue" in events and "dequeue" in events:
            wait = (int(events["dequeue"]["time_monotonic_ns"]) -
                    int(events["enqueue"]["time_monotonic_ns"])) / 1e6
            waits_all.append(wait)
            if in_active(events["dequeue"]["time_monotonic_ns"]):
                waits_active.append(wait)
        if "dequeue" in events and "complete" in events:
            service = (int(events["complete"]["time_monotonic_ns"]) -
                       int(events["dequeue"]["time_monotonic_ns"])) / 1e6
            services_all.append(service)
            if in_active(events["complete"]["time_monotonic_ns"]):
                services_active.append(service)

    yolo_ms = [(int(r["yolo_end_monotonic_ns"]) - int(r["yolo_start_monotonic_ns"])) / 1e6
               for r in perceptions if r.get("yolo_start_monotonic_ns") and
               r.get("yolo_end_monotonic_ns")]
    active_yolo = [(int(r["yolo_end_monotonic_ns"]) - int(r["yolo_start_monotonic_ns"])) / 1e6
                   for r in perceptions if r.get("yolo_start_monotonic_ns") and
                   in_active(r.get("yolo_end_monotonic_ns"))]
    decision_latency = []
    aoi_updates = []
    for fid, row in decision_map.items():
        source = input_map.get(fid)
        if not source or not source.get("inject_monotonic_ns"):
            continue
        output_ns = row.get("decision_output_monotonic_ns")
        if output_ns:
            age = (int(output_ns) - int(source["inject_monotonic_ns"])) / 1e6
            if in_active(output_ns):
                decision_latency.append(age)
                aoi_updates.append((int(output_ns) / 1e9,
                                   int(source["inject_monotonic_ns"]) / 1e9))
    weighted_aoi = (aoi_metrics(aoi_updates, int(start) / 1e9, int(end) / 1e9)
                    if start is not None and end is not None and end >= start else {})

    all_call_ids = {int(r["frame_id"]) for r in publish_events if r.get("event") == "publish_call"}
    all_return_ids = {int(r["frame_id"]) for r in publish_events if r.get("event") == "publish_return"}
    callback_frame_ids = {int(r["frame_id"]) for r in callbacks
                          if r.get("event") == "callback_exit" and
                          r.get("frame_id") not in (None, "")}
    parsed_ids = {int(r["frame_id"]) for r in callbacks
                  if r.get("event") == "callback_exit" and r.get("parse_status") == "success" and
                  r.get("frame_id") not in (None, "")}
    decision_ids = set(decision_map)
    all_enqueue_ids = {int(r["frame_id"]) for r in scheduler_events if r.get("event") == "enqueue"}
    all_dequeue_ids = {int(r["frame_id"]) for r in scheduler_events if r.get("event") == "dequeue"}
    all_arrival_ids = {int(r["frame_id"]) for r in scheduler_events if r.get("event") == "scheduler_arrival"}
    all_perception_ids = set(perception_map)
    integrity = {
        "run": path.name, "run_state": status.get("state"), "built_in_validation": validation,
        "input_count": len(input_map), "perception_receive_count": len(receive_map),
        "scheduler_arrival_count": len(all_arrival_ids), "enqueue_count": len(all_enqueue_ids),
        "dequeue_count": len(all_dequeue_ids), "perception_complete_count": len(all_perception_ids),
        "detection_publish_call_count": len(all_call_ids), "detection_publish_return_count": len(all_return_ids),
        "callback_entry_count": sum(r.get("event") == "callback_entry" for r in callbacks),
        "callback_exit_count": sum(r.get("event") == "callback_exit" for r in callbacks),
        "parse_success_count": len(parsed_ids), "decision_count": len(decision_ids),
        "input_not_received_ids": sorted(set(input_map) - set(receive_map)),
        "received_without_scheduler_arrival_ids": sorted(set(receive_map) - all_arrival_ids),
        "arrival_without_enqueue_ids": sorted(all_arrival_ids - all_enqueue_ids),
        "enqueue_without_dequeue_ids": sorted(all_enqueue_ids - all_dequeue_ids),
        "dequeue_without_perception_complete_ids": sorted(all_dequeue_ids - all_perception_ids),
        "perception_without_detection_publish_return_ids": sorted(all_perception_ids - all_return_ids),
        "detection_publish_return_without_correlated_callback_exit_ids": sorted(all_return_ids - callback_frame_ids),
        "callback_parse_success_without_decision_ids": sorted(parsed_ids - decision_ids),
        "overflow_event_count": total_event_count["queue_overflow"],
        "scheduler_drop_count": scheduler.get("scheduler_drop_count"),
        "processing_error_count": scheduler.get("processing_error_count"),
        "perception_error": error}

    active_publish_ns = [int(r["publish_monotonic_ns"]) for r in inputs
                         if in_active(r.get("publish_monotonic_ns"))]
    input_span = ((max(active_publish_ns) - min(active_publish_ns)) / 1e9
                  if len(active_publish_ns) > 1 else None)
    actual_input_fps = ((len(active_input_ids) - 1) / input_span
                        if input_span and input_span > 0 else None)
    def rate(count):
        return count / duration if duration and duration > 0 else None
    queue_slope = None
    active_depths = sorted((t, d, ev) for t, ev, d in depth_events if in_active(t))
    if len(active_depths) > 1:
        xs = [(t - int(start)) / 1e9 for t, _, _ in active_depths]
        ys = [d for _, d, _ in active_depths]
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
        denom = sum((x - mx) ** 2 for x in xs)
        queue_slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / denom if denom else 0
    last_input_ns = max((int(r["publish_monotonic_ns"]) for r in inputs
                         if r.get("publish_monotonic_ns")), default=None)
    empty_ns = scheduler.get("queue_drained_monotonic_ns")
    drain_after_last_input_ms = ((int(empty_ns) - last_input_ns) / 1e6
                                 if empty_ns and last_input_ns else None)

    row = {
        "run": path.name, "phase": "formal" if "formal" in path.parts else "short",
        "requested_fps": cfg.get("fps"), "run_state": status.get("state"),
        "input_duration_requested_sec": cfg.get("duration"),
        "active_observed_duration_sec": duration, "active_end_basis": end_kind,
        "input_count_total": len(input_map), "actual_input_fps_active": actual_input_fps,
        "perception_receive_count_active": len(active_receive_ids),
        "perception_receive_fps_active": rate(len(active_receive_ids)),
        "scheduler_arrival_count_active": len(active_arrival_ids),
        "scheduler_arrival_fps_active": rate(len(active_arrival_ids)),
        "enqueue_count_active": len(active_enqueue_ids), "enqueue_fps_active": rate(len(active_enqueue_ids)),
        "dequeue_count_active": len(active_dequeue_ids), "dequeue_fps_active": rate(len(active_dequeue_ids)),
        "perception_complete_count_active": len(active_perception_ids),
        "perception_complete_fps_active": rate(len(active_perception_ids)),
        "detection_publish_call_count_active": len(active_detection_calls),
        "detection_publish_return_count_active": len(active_detection_returns),
        "decision_callback_entry_count_active": len(callback_entries),
        "decision_callback_exit_count_active": len(callback_exits),
        "json_parse_success_count_active": len(parsed_exits),
        "decision_complete_count_active": len(active_decisions),
        "decision_complete_fps_active": rate(len(active_decisions)),
        "image_subscriber_missing_count_active": len(active_input_ids - active_receive_ids),
        "max_queue_depth": scheduler.get("max_queue_depth"),
        "queue_depth_slope_frames_per_sec": queue_slope,
        "queue_wait_p50_ms_all": quantile(waits_all, .5),
        "queue_wait_p95_ms_all": quantile(waits_all, .95),
        "queue_wait_max_ms_all": max(waits_all) if waits_all else None,
        "queue_wait_p50_ms_active": quantile(waits_active, .5),
        "queue_wait_p95_ms_active": quantile(waits_active, .95),
        "queue_wait_max_ms_active": max(waits_active) if waits_active else None,
        "worker_service_p50_ms_all": quantile(services_all, .5),
        "worker_service_p95_ms_all": quantile(services_all, .95),
        "worker_service_p50_ms_active": quantile(services_active, .5),
        "worker_service_p95_ms_active": quantile(services_active, .95),
        "yolo_p50_ms_all": quantile(yolo_ms, .5), "yolo_p95_ms_all": quantile(yolo_ms, .95),
        "yolo_p50_ms_active": quantile(active_yolo, .5), "yolo_p95_ms_active": quantile(active_yolo, .95),
        "decision_latency_p50_ms_active": quantile(decision_latency, .5),
        "decision_latency_p95_ms_active": quantile(decision_latency, .95),
        "decision_aoi_time_mean_ms_active": weighted_aoi.get("aoi_time_mean_ms"),
        "decision_aoi_time_p95_ms_active": weighted_aoi.get("aoi_time_p95_ms"),
        "decision_aoi_peak_ms_active": weighted_aoi.get("aoi_peak_ms"),
        "worker_busy_time_sec": scheduler.get("worker_busy_time_sec"),
        "worker_idle_time_sec": scheduler.get("worker_idle_time_sec"),
        "fifo_overflow_count": scheduler.get("queue_overflow_count"),
        "scheduler_drop_count": scheduler.get("scheduler_drop_count"),
        "processing_error_count": scheduler.get("processing_error_count"),
        "accepted_task_count": scheduler.get("processed_count", 0) + scheduler.get("processing_error_count", 0),
        "unaccepted_overflow_frame_id": error.get("frame_id") if error.get("status") == "queue_overflow" else "",
        "input_stop_to_queue_empty_ms": drain_after_last_input_ms,
        "queue_empty_monotonic_ns": empty_ns,
        "source_frame_complete_count_total": len(perception_map),
        "decision_count_total_including_drain": len(decision_map),
    }
    return row, integrity, {"path": path, "start": start, "end": end, "depth_events": depth_events,
                            "waits": waits_all, "services": services_all,
                            "scheduler_events": scheduler_events, "overflow_ns": overflow_ns,
                            "drain_ms": drain_after_last_input_ms}


def save_plot_queue(traces, output_path, formal=False):
    if formal:
        fig, axes = plt.subplots(3, 1, figsize=(10, 8), sharex=False, constrained_layout=True)
        for ax, fps in zip(axes, (90, 105, 120)):
            group = [t for t in traces if t["meta"]["phase"] == "formal" and
                     t["meta"]["requested_fps"] == fps]
            for trace in group:
                start = trace["meta"]["start"]
                events = sorted((t, d, ev) for t, ev, d in trace["depth_events"])
                x = [0.0]
                y = [0]
                for t, depth, event in events:
                    x.append((t - int(start)) / 1e9)
                    y.append(depth)
                ax.step(x, y, where="post", label=trace["meta"]["path"].name, alpha=.85)
                if trace["overflow_ns"]:
                    ax.axvline((trace["overflow_ns"] - int(start)) / 1e9, color="red", ls="--", alpha=.35)
            ax.axhline(512, color="black", ls=":", label="FIFO capacity 512")
            ax.set_title(f"{fps} FPS formal (red dashed = overflow)")
            ax.set_ylabel("Queue depth")
            ax.grid(alpha=.25)
            ax.legend(fontsize=7, ncol=4)
        axes[-1].set_xlabel("Seconds from observation start")
        fig.savefig(output_path, dpi=180)
        plt.close(fig)
    else:
        fig, axes = plt.subplots(5, 1, figsize=(9, 10), sharex=True, constrained_layout=True)
        for ax, fps in zip(axes, (60, 75, 90, 105, 120)):
            trace = next(t for t in traces if t["meta"]["phase"] == "short" and
                         t["meta"]["requested_fps"] == fps)
            start = int(trace["meta"]["start"])
            events = sorted((t, d, ev) for t, ev, d in trace["depth_events"])
            x, y = [0.0], [0]
            for t, depth, event in events:
                x.append((t - start) / 1e9)
                y.append(depth)
            ax.step(x, y, where="post", label=f"{fps} FPS")
            ax.axhline(512, color="black", ls=":")
            ax.set_ylabel("Depth")
            ax.set_title(f"{fps} FPS short probe")
            ax.grid(alpha=.25)
            ax.legend(fontsize=8)
        axes[-1].set_xlabel("Seconds")
        fig.savefig(output_path, dpi=180)
        plt.close(fig)


def main():
    outdir = OUT / "analysis"
    figdir = OUT / "figures"
    figdir.mkdir(exist_ok=True)
    rows, integrity, traces = [], [], []
    for path in run_dirs():
        row, check, trace = analyze_run(path)
        rows.append(row)
        integrity.append(check)
        trace["meta"] = {"phase": row["phase"], "requested_fps": row["requested_fps"],
                          "path": path, "start": trace["start"]}
        traces.append(trace)
    rows.sort(key=lambda r: (r["phase"], r["requested_fps"], r["run"]))
    write_csv(outdir / "metrics_per_run.csv", rows)
    write_csv(outdir / "frame_integrity.csv", integrity)
    (outdir / "frame_integrity.json").write_text(
        json.dumps(integrity, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Per-requested-rate aggregates preserve each replicate and expose variance.
    grouped = defaultdict(list)
    for row in rows:
        grouped[(row["phase"], row["requested_fps"])].append(row)
    aggregate = []
    for (phase, fps), values in sorted(grouped.items()):
        input_fps = replicate_stats([r["actual_input_fps_active"] for r in values])
        decision_fps = replicate_stats([r["decision_complete_fps_active"] for r in values])
        queue_max = replicate_stats([r["max_queue_depth"] for r in values])
        aoi_mean = replicate_stats([r["decision_aoi_time_mean_ms_active"] for r in values])
        aoi_p95 = replicate_stats([r["decision_aoi_time_p95_ms_active"] for r in values])
        base = {"phase": phase, "requested_fps": fps, "replicates": len(values),
                "completed_runs": sum(r["run_state"] == "completed" for r in values),
                **{f"{name}_actual_input_fps": value for name, value in input_fps.items()},
                **{f"{name}_decision_fps": value for name, value in decision_fps.items()},
                **{f"{name}_queue_max": value for name, value in queue_max.items()},
                "total_overflow": sum(r["fifo_overflow_count"] or 0 for r in values),
                "total_scheduler_drops": sum(r["scheduler_drop_count"] or 0 for r in values),
                "total_processing_errors": sum(r["processing_error_count"] or 0 for r in values),
                **{f"{name}_run_aoi_mean_ms": value for name, value in aoi_mean.items()},
                **{f"{name}_run_aoi_p95_ms": value for name, value in aoi_p95.items()}}
        aggregate.append(base)
    write_csv(outdir / "metrics_by_fps.csv", aggregate)

    save_plot_queue([t for t in traces if t["meta"]["phase"] == "short"],
                    figdir / "queue_depth_time_short.png")
    save_plot_queue(traces, figdir / "queue_depth_time_formal.png", formal=True)

    # Actual input vs decision throughput.
    fig, ax = plt.subplots(figsize=(8, 5), constrained_layout=True)
    for phase, marker in (("short", "o"), ("formal", "s")):
        values = [r for r in rows if r["phase"] == phase and r["actual_input_fps_active"] is not None
                  and r["decision_complete_fps_active"] is not None]
        ax.scatter([r["actual_input_fps_active"] for r in values],
                   [r["decision_complete_fps_active"] for r in values], marker=marker, label=phase)
        for r in values:
            ax.annotate(f"{r['requested_fps']:.0f}/{r['run'][-2:]}",
                        (r["actual_input_fps_active"], r["decision_complete_fps_active"]), fontsize=6)
    max_x = max((r["actual_input_fps_active"] or 0 for r in rows), default=120)
    ax.plot([0, max_x], [0, max_x], "k--", alpha=.4, label="input = decision")
    ax.set(xlabel="Actual replay input FPS", ylabel="Decision completion FPS in observed active window",
           title="Input rate vs decision throughput")
    ax.grid(alpha=.25); ax.legend()
    fig.savefig(figdir / "input_fps_decision_fps.png", dpi=180); plt.close(fig)

    # AoI against actual input rate; show time-weighted mean and P95.
    fig, ax = plt.subplots(figsize=(8, 5), constrained_layout=True)
    for phase, marker in (("short", "o"), ("formal", "s")):
        values = [r for r in rows if r["phase"] == phase and r["actual_input_fps_active"] is not None
                  and r["decision_aoi_time_mean_ms_active"] is not None]
        xs = [r["actual_input_fps_active"] for r in values]
        ax.scatter(xs, [r["decision_aoi_time_mean_ms_active"] for r in values], marker=marker,
                   label=f"{phase} time-weighted mean")
        ax.scatter(xs, [r["decision_aoi_time_p95_ms_active"] for r in values], marker=marker, facecolors="none",
                   label=f"{phase} time-weighted P95")
    ax.set(xlabel="Actual replay input FPS", ylabel="AoI (ms)", title="Input rate vs decision-side AoI")
    ax.grid(alpha=.25); ax.legend(fontsize=8)
    fig.savefig(figdir / "input_fps_aoi.png", dpi=180); plt.close(fig)

    # Queue waiting distributions, all accepted tasks including drain, by requested rate.
    groups, labels = [], []
    for fps in (60, 75, 90, 105, 120):
        vals = [t["waits"] for t in traces if t["meta"]["phase"] == "short" and
                t["meta"]["requested_fps"] == fps and t["waits"]]
        if vals:
            groups.append([v for group in vals for v in group]); labels.append(f"{fps} short")
    for fps in (90, 105, 120):
        vals = [t["waits"] for t in traces if t["meta"]["phase"] == "formal" and
                t["meta"]["requested_fps"] == fps and t["waits"]]
        if vals:
            groups.append([v for group in vals for v in group]); labels.append(f"{fps} formal")
    fig, ax = plt.subplots(figsize=(10, 5), constrained_layout=True)
    ax.boxplot(groups, tick_labels=labels, showfliers=False, whis=(5, 95))
    ax.set(ylabel="FIFO queue wait (ms)", title="FIFO queue waiting time distribution (accepted tasks)")
    ax.grid(axis="y", alpha=.25)
    fig.savefig(figdir / "queue_wait_distribution.png", dpi=180); plt.close(fig)

    # Worker service durations from dequeue to task_complete.
    groups, labels = [], []
    for phase, fpss in (("short", (60, 75, 90, 105, 120)), ("formal", (90, 105, 120))):
        for fps in fpss:
            vals = [t["services"] for t in traces if t["meta"]["phase"] == phase and
                    t["meta"]["requested_fps"] == fps and t["services"]]
            if vals:
                groups.append([v for group in vals for v in group]); labels.append(f"{fps} {phase}")
    fig, ax = plt.subplots(figsize=(10, 5), constrained_layout=True)
    ax.boxplot(groups, tick_labels=labels, showfliers=False, whis=(5, 95))
    ax.set(ylabel="Worker service time (ms)", title="Worker service time: dequeue to task completion")
    ax.grid(axis="y", alpha=.25)
    fig.savefig(figdir / "worker_service_distribution.png", dpi=180); plt.close(fig)

    # Drain time; hatch failed overflow tests because replay ended early.
    fig, ax = plt.subplots(figsize=(11, 5), constrained_layout=True)
    ordered = sorted(rows, key=lambda r: (r["phase"], r["requested_fps"], r["run"]))
    vals = [r["input_stop_to_queue_empty_ms"] for r in ordered]
    bars = ax.bar(range(len(ordered)), [v if v is not None else 0 for v in vals])
    for bar, row in zip(bars, ordered):
        if row["run_state"] != "completed":
            bar.set_hatch("//")
    ax.set_xticks(range(len(ordered)), [f"{r['requested_fps']:.0f}\n{r['run'][-2:]}" for r in ordered], fontsize=7)
    ax.set(ylabel="Last input publish to FIFO empty (ms)", title="FIFO drain time (hatched = overflow run stopped early)")
    ax.grid(axis="y", alpha=.25)
    fig.savefig(figdir / "fifo_drain_time.png", dpi=180); plt.close(fig)

    # Persist compact machine-readable validation summary.
    summary = {"run_count": len(rows), "completed_runs": sum(r["run_state"] == "completed" for r in rows),
               "overflow_runs": sum((r["fifo_overflow_count"] or 0) > 0 for r in rows),
               "total_fifo_overflow_events": sum(r["fifo_overflow_count"] or 0 for r in rows),
               "total_scheduler_drops": sum(r["scheduler_drop_count"] or 0 for r in rows),
               "total_processing_errors": sum(r["processing_error_count"] or 0 for r in rows),
               "metrics_by_fps": aggregate}
    (outdir / "overall_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                                                  encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
