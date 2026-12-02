"""Shared task, deadline and AoI metrics for offline simulations."""

import math
import statistics


def percentile(values, q):
    if not values:
        return None
    xs = sorted(values)
    pos = (len(xs) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def aoi_time_metrics(updates, start_ms, end_ms):
    """Time-weighted AoI; older completed frames cannot move source time back."""
    if end_ms < start_ms:
        raise ValueError("invalid AoI interval")
    ordered = sorted(updates, key=lambda x: (x[0], x[1]))
    newest = None
    for output, source in ordered:
        if output <= start_ms:
            newest = source if newest is None else max(newest, source)
        else:
            break
    cursor = start_ms
    segments = []
    peak = None
    for output, source in ordered:
        if output <= start_ms:
            continue
        if output > end_ms:
            break
        if newest is not None and output > cursor:
            left_age = cursor - newest
            right_age = output - newest
            segments.append((left_age, right_age, output - cursor))
            peak = max(peak if peak is not None else 0.0, right_age)
        cursor = output
        newest = source if newest is None else max(newest, source)
        peak = max(peak if peak is not None else 0.0, output - newest)
    if newest is not None and end_ms > cursor:
        left_age = cursor - newest
        right_age = end_ms - newest
        segments.append((left_age, right_age, end_ms - cursor))
        peak = max(peak if peak is not None else 0.0, right_age)
    coverage = sum(s[2] for s in segments)
    duration = end_ms - start_ms
    if coverage <= 0:
        return {"mean_ms": None, "p95_ms": None, "peak_ms": None,
                "coverage_ms": 0.0, "undefined_ms": duration, "coverage_ratio": 0.0}
    area = sum(dt * (a0 + a1) / 2 for a0, a1, dt in segments)

    def cdf(age):
        total = 0.0
        for a0, a1, dt in segments:
            if age >= max(a0, a1):
                total += dt
            elif age > min(a0, a1) and a1 != a0:
                total += dt * (age - a0) / (a1 - a0)
        return total

    low = min(min(x[0], x[1]) for x in segments)
    high = max(max(x[0], x[1]) for x in segments)
    target = .95 * coverage
    for _ in range(72):
        mid = (low + high) / 2
        if cdf(mid) < target:
            low = mid
        else:
            high = mid
    return {"mean_ms": area / coverage, "p95_ms": high, "peak_ms": peak,
            "coverage_ms": coverage, "undefined_ms": max(0.0, duration - coverage),
            "coverage_ratio": coverage / duration if duration > 0 else None}


def task_summary(records, arrivals, active_end_ms, policy, worker, queue_max,
                 estimator_name, deadline_basis, deadline_ms, handoff_mode, handoff_ms,
                 service_scale):
    n = len(records)
    statuses = [r.terminal_status or "pending" for r in records.values()]
    count = lambda s: sum(x == s for x in statuses)
    on_time, late = count("completed_on_time"), count("completed_late")
    completed = on_time + late
    updates = [(r.actual_finish_time_ms, r.spec.source_arrival_time_ms)
               for r in records.values() if r.actual_finish_time_ms is not None]
    drain_end = max([active_end_ms] + [x[0] for x in updates])
    aoi_active = aoi_time_metrics(updates, 0.0, active_end_ms)
    aoi_drain = aoi_time_metrics(updates, active_end_ms, drain_end)
    waits = [r.queue_wait_ms for r in records.values() if r.queue_wait_ms is not None]
    active_complete = sum(r.actual_finish_time_ms is not None and r.actual_finish_time_ms <= active_end_ms
                          for r in records.values())
    active_ontime = sum(r.terminal_status == "completed_on_time" and r.actual_finish_time_ms <= active_end_ms
                        for r in records.values())
    mutually_exclusive = (on_time + late + count("admission_rejected") + count("queue_full_rejected") +
                          count("expired") + count("superseded") + count("processing_error") + count("pending"))
    total_discard = count("admission_rejected") + count("queue_full_rejected") + count("expired") + count("superseded")
    updates_per_task = []
    for record in records.values():
        if record.actual_finish_time_ms is not None:
            updates_per_task.append({"task_id": record.spec.task_id,
                "decision_aoi_ms": record.actual_finish_time_ms - record.spec.source_arrival_time_ms,
                "actual_finish_time_ms": record.actual_finish_time_ms,
                "deadline_ms": record.view.absolute_deadline_ms,
                "deadline_miss": record.terminal_status == "completed_late"})
    metrics = {
        "scheduler_arrival_count": n,
        "on_time_completed_count": on_time, "late_completed_count": late,
        "completed_count": completed, "admission_reject_count": count("admission_rejected"),
        "queue_full_reject_count": count("queue_full_rejected"), "expiration_drop_count": count("expired"),
        "superseded_count": count("superseded"), "processing_error_count": count("processing_error"),
        "pending_count": count("pending"), "deadline_miss_rate_completed": late / completed if completed else None,
        # Backwards-compatible alias; use late_completion_fraction_of_arrivals in reports.
        "deadline_miss_rate_arrivals": late / n if n else None,
        "late_completion_fraction_of_arrivals": late / n if n else None,
        "admission_reject_rate": count("admission_rejected") / n if n else None,
        "queue_full_reject_rate": count("queue_full_rejected") / n if n else None,
        "expiration_drop_rate": count("expired") / n if n else None,
        "superseded_rate": count("superseded") / n if n else None,
        "total_discard_count": total_discard, "total_discard_rate": total_discard / n if n else None,
        "final_completion_ratio": completed / n if n else None,
        "active_completed_count": active_complete, "active_on_time_completed_count": active_ontime,
        "total_completed_throughput_fps": active_complete / (active_end_ms / 1000) if active_end_ms else None,
        "on_time_throughput_fps": active_ontime / (active_end_ms / 1000) if active_end_ms else None,
        "queue_wait_mean_ms": statistics.mean(waits) if waits else None,
        "queue_wait_p50_ms": percentile(waits, .5), "queue_wait_p95_ms": percentile(waits, .95),
        "queue_wait_max_ms": max(waits) if waits else None,
        "max_queue_depth": queue_max,
        "worker_busy_ms_total": worker.busy_total_ms,
        "worker_busy_ms_active": worker.busy_active_ms,
        "worker_idle_ms_active": max(0.0, active_end_ms - worker.busy_active_ms),
        "worker_drain_after_input_ms": max(0.0, worker.last_service_complete_ms - active_end_ms),
        "decision_drain_after_input_ms": max(0.0, drain_end - active_end_ms),
        "aoi_active_mean_ms": aoi_active["mean_ms"], "aoi_active_p95_ms": aoi_active["p95_ms"],
        "aoi_active_peak_ms": aoi_active["peak_ms"], "aoi_active_integral_ms2":
            aoi_active["mean_ms"] * aoi_active["coverage_ms"] if aoi_active["mean_ms"] is not None else None,
        "aoi_active_coverage_ms": aoi_active["coverage_ms"], "aoi_active_undefined_ms": aoi_active["undefined_ms"],
        "aoi_drain_mean_ms": aoi_drain["mean_ms"], "aoi_drain_p95_ms": aoi_drain["p95_ms"],
        "aoi_drain_peak_ms": aoi_drain["peak_ms"], "aoi_drain_coverage_ms": aoi_drain["coverage_ms"],
        "aoi_drain_undefined_ms": aoi_drain["undefined_ms"],
        "conservation_accounted_count": mutually_exclusive,
        "conservation_unaccounted_count": n - mutually_exclusive,
        "deadline_basis": deadline_basis, "deadline_budget_ms": deadline_ms,
        "handoff_mode": handoff_mode, "handoff_fixed_ms": handoff_ms,
        "estimator": estimator_name, "actual_service_multiplier": service_scale,
    }
    return metrics, updates_per_task

