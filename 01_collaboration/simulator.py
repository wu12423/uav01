"""Virtual-time, single-worker scheduling simulator."""

from dataclasses import asdict

from .event_engine import EventEngine
from .metrics import task_summary
from .policies import BoundedFifoPolicy, DeadlineAwareFifoPolicy, LatestOnlyPolicy
from .service_estimator import make_estimator
from .task import TaskRecord, TaskView
from .worker import SingleWorker


class SimulationContext:
    """Causal estimates visible to policies; never exposes actual task service."""

    def __init__(self, estimator, worker, records, policy, handoff_estimate_ms,
                 queued_prediction_mode="frozen"):
        self.estimator = estimator
        self.worker = worker
        self.records = records
        self.policy = policy
        self.handoff_estimate_ms = handoff_estimate_ms
        self.queued_prediction_mode = queued_prediction_mode

    def estimate(self, task_view, now_ms):
        return self.estimator.predict(task_view, now_ms)

    def refresh_waiting_estimates(self, now_ms):
        """Refresh queued predictions only from the estimator's current causal history."""
        if self.queued_prediction_mode == "refreshed":
            for queued in self.policy.get_queue_state():
                queued.estimated_service_time_ms = self.estimate(queued, now_ms)

    def projected_finish(self, task_view, now_ms):
        wait = self.worker.remaining_estimate(now_ms)
        for queued in self.policy.get_queue_state():
            estimate = queued.estimated_service_time_ms
            if estimate is None:
                estimate = self.estimate(queued, now_ms)
            wait += estimate
        c_hat = self.estimate(task_view, now_ms)
        return c_hat, now_ms + wait + c_hat + self.handoff_estimate_ms


def make_policy(policy_name, capacity):
    if policy_name == "latest_only":
        return LatestOnlyPolicy()
    if policy_name == "deadline_aware_fifo":
        return DeadlineAwareFifoPolicy(capacity)
    if policy_name.startswith("fifo_k"):
        return BoundedFifoPolicy(policy_name, capacity)
    raise ValueError(f"unknown policy: {policy_name}")


class DiscreteEventSimulator:
    def __init__(self, task_specs, calibration_services, policy_name, capacity,
                 deadline_ms, deadline_basis="e2e", handoff_ms=0.0,
                 handoff_mode="h0", estimator_name="rolling_p90_n50",
                 service_scale=1.0, active_end_ms=30000.0,
                 event_sink=None, task_sink=None, queued_prediction_mode="frozen"):
        if deadline_basis not in ("e2e", "scheduler"):
            raise ValueError("deadline_basis must be e2e or scheduler")
        if queued_prediction_mode not in ("frozen", "refreshed"):
            raise ValueError("queued_prediction_mode must be frozen or refreshed")
        if service_scale <= 0 or deadline_ms <= 0 or handoff_ms < 0:
            raise ValueError("invalid service, deadline, or handoff parameter")
        self.specs = list(task_specs)
        self.deadline_ms = float(deadline_ms)
        self.deadline_basis = deadline_basis
        self.handoff_ms = float(handoff_ms)
        self.handoff_mode = handoff_mode
        self.estimator_name = estimator_name
        self.service_scale = service_scale
        self.queued_prediction_mode = queued_prediction_mode
        self.active_end_ms = active_end_ms
        self.event_sink = event_sink or (lambda row: None)
        self.task_sink = task_sink or (lambda row: None)
        self.engine = EventEngine()
        self.policy = make_policy(policy_name, capacity)
        self.worker = SingleWorker()
        self.estimator = make_estimator(estimator_name, calibration_services)
        self.records = {}
        self._event_sequence = 0
        self._max_queue_depth = 0
        self._context = SimulationContext(self.estimator, self.worker, self.records,
                                          self.policy, self.handoff_ms,
                                          queued_prediction_mode)
        for spec in self.specs:
            self.engine.schedule(spec.scheduler_arrival_time_ms, "task_arrival", spec)

    def _emit(self, event, now_ms, record=None, **extra):
        view = record.view if record else None
        row = {"event_sequence": self._event_sequence, "time_ms": now_ms,
               "event": event, "task_id": view.task_id if view else extra.get("task_id", ""),
               "run_id": view.run_id if view else extra.get("run_id", ""),
               "source_frame_index": view.source_frame_index if view else extra.get("source_frame_index", ""),
               "video_loop_index": view.video_loop_index if view else extra.get("video_loop_index", ""),
               "task_status": view.task_status if view else extra.get("task_status", ""),
               "queue_depth": len(self.policy.get_queue_state()),
               "worker_task_id": self.worker.current_task_id or "",
               "estimated_service_time_ms": view.estimated_service_time_ms if view else "",
               "predicted_finish_time_ms": view.predicted_finish_time_ms if view else "",
               "actual_service_time_ms": extra.get("actual_service_time_ms", ""),
               "reason": extra.get("reason", ""), "related_task_id": extra.get("related_task_id", "")}
        self._event_sequence += 1
        self.event_sink(row)

    def _finish_terminal(self, record, status, now_ms):
        record.terminal_status = status
        record.view.task_status = status
        self._emit("task_terminal", now_ms, record)
        row = asdict(record.spec)
        row.update({"absolute_deadline_ms": record.view.absolute_deadline_ms,
            "estimated_at_admission_ms": record.estimated_at_admission_ms,
            "estimated_at_start_ms": record.estimated_at_start_ms,
            "predicted_finish_at_admission_ms": record.predicted_finish_at_admission_ms,
            "actual_finish_time_ms": record.actual_finish_time_ms,
            "service_start_time_ms": record.service_start_time_ms,
            "service_complete_time_ms": record.service_complete_time_ms,
            "handoff_complete_time_ms": record.handoff_complete_time_ms,
            "queue_wait_ms": record.queue_wait_ms,"task_status": status,
            "deadline_miss": status == "completed_late",
            "prediction_error_ms": (record.estimated_at_start_ms - record.spec.actual_service_time_ms * self.service_scale
                                    if record.estimated_at_start_ms is not None else None)})
        self.task_sink(row)

    def _start_next(self, now_ms):
        while self.worker.idle:
            view = self.policy.select_next(now_ms, self._context)
            if view is None:
                return
            record = self.records[view.task_id]
            self._emit("task_dequeue", now_ms, record)
            record.queue_wait_ms = max(0.0, now_ms - view.scheduler_arrival_time_ms)
            can_start, predicted = self.policy.can_start(view, now_ms, self._context)
            if not can_start:
                view.task_status = "expired"
                record.queue_wait_ms = max(0.0, now_ms - view.scheduler_arrival_time_ms)
                self._emit("task_expire", now_ms, record, reason="predicted_finish_after_deadline")
                self._finish_terminal(record, "expired", now_ms)
                continue
            estimate = self.estimator.predict(view, now_ms)
            view.estimated_service_time_ms = estimate
            view.predicted_finish_time_ms = predicted if predicted is not None else now_ms + estimate + self.handoff_ms
            record.estimated_at_start_ms = estimate
            record.service_start_time_ms = now_ms
            view.task_status = "running"
            self.worker.start(view.task_id, now_ms, estimate)
            self._emit("task_service_start", now_ms, record)
            service = record.spec.actual_service_time_ms * self.service_scale
            self.engine.schedule(now_ms + service, "service_complete", view.task_id)
            return

    def _handle_arrival(self, spec, now_ms):
        deadline_source = spec.source_arrival_time_ms if self.deadline_basis == "e2e" else spec.scheduler_arrival_time_ms
        view = TaskView(spec.task_id, spec.run_id, spec.source_frame_index, spec.video_loop_index,
                        spec.source_arrival_time_ms, spec.scheduler_arrival_time_ms,
                        deadline_source + self.deadline_ms)
        record = TaskRecord(spec, view)
        self.records[spec.task_id] = record
        self._emit("task_arrival", now_ms, record)
        # In refreshed mode this arrival is the refresh trigger. The estimator
        # only contains calibration and services completed before now_ms.
        self._context.refresh_waiting_estimates(now_ms)
        estimate, predicted = self._context.projected_finish(view, now_ms)
        record.estimated_at_admission_ms = estimate
        record.predicted_finish_at_admission_ms = predicted
        view.estimated_service_time_ms = estimate
        view.predicted_finish_time_ms = predicted
        view.prediction_slack_ms = view.absolute_deadline_ms - predicted
        action, detail = self.policy.on_arrival(view, now_ms, self._context)
        if action == "reject_infeasible":
            self._emit("task_reject_infeasible", now_ms, record, reason="predicted_finish_after_deadline")
            self._finish_terminal(record, "admission_rejected", now_ms)
            return
        if action == "reject_queue_full":
            self._emit("task_reject_queue_full", now_ms, record, reason="queue_capacity_reached")
            self._finish_terminal(record, "queue_full_rejected", now_ms)
            return
        replaced = detail if action == "admit" and self.policy.name == "latest_only" else None
        view.task_status = "enqueued"
        self._emit("task_admit", now_ms, record)
        if replaced is not None:
            old_record = self.records[replaced.task_id]
            old_record.queue_wait_ms = max(0.0, now_ms - replaced.scheduler_arrival_time_ms)
            self._emit("task_superseded", now_ms, old_record, reason="newer_arrival_replaced_waiter",
                       related_task_id=view.task_id)
            self._finish_terminal(old_record, "superseded", now_ms)
        self._emit("task_enqueue", now_ms, record, related_task_id=replaced.task_id if replaced else "")
        self._max_queue_depth = max(self._max_queue_depth, len(self.policy.get_queue_state()))
        self._start_next(now_ms)

    def _handle_service_complete(self, task_id, now_ms):
        record = self.records[task_id]
        actual_service = record.spec.actual_service_time_ms * self.service_scale
        self.worker.complete(now_ms, self.active_end_ms)
        record.service_complete_time_ms = now_ms
        record.view.task_status = "service_complete"
        self._emit("service_complete", now_ms, record, actual_service_time_ms=actual_service)
        self.policy.on_service_complete(record.view, now_ms)
        # Causal update: this service becomes visible only now.
        self.estimator.observe(actual_service)
        self.engine.schedule(now_ms + self.handoff_ms, "handoff_complete", task_id)
        # The worker is released before same-time arrivals are handled.
        self._start_next(now_ms)

    def _handle_handoff_complete(self, task_id, now_ms):
        record = self.records[task_id]
        record.actual_finish_time_ms = now_ms
        record.handoff_complete_time_ms = now_ms
        missed = now_ms > record.view.absolute_deadline_ms
        status = "completed_late" if missed else "completed_on_time"
        record.view.task_status = status
        self._emit("handoff_complete", now_ms, record)
        self._emit("task_complete", now_ms, record)
        if missed:
            self._emit("deadline_miss", now_ms, record, reason="actual_finish_after_deadline")
        self._finish_terminal(record, status, now_ms)

    def run(self):
        while self.engine:
            now_ms, _, event_type, payload = self.engine.pop()
            if event_type == "task_arrival":
                self._handle_arrival(payload, now_ms)
            elif event_type == "service_complete":
                self._handle_service_complete(payload, now_ms)
            elif event_type == "handoff_complete":
                self._handle_handoff_complete(payload, now_ms)
            else:
                raise RuntimeError(f"unknown event type: {event_type}")
        for record in self.records.values():
            if record.terminal_status is None:
                record.view.task_status = "pending"
                record.terminal_status = "pending"
                self._finish_terminal(record, "pending", max(self.active_end_ms, record.spec.scheduler_arrival_time_ms))
        metrics, per_task = task_summary(self.records, self.specs, self.active_end_ms,
            self.policy, self.worker, self._max_queue_depth, self.estimator_name,
            self.deadline_basis, self.deadline_ms, self.handoff_mode, self.handoff_ms,
            self.service_scale)
        metrics.update({"policy": self.policy.name, "capacity_waiting_tasks": self.policy.capacity,
                        "trace_id": self.specs[0].run_id if self.specs else "",
                        "queued_prediction_mode": self.queued_prediction_mode})
        return metrics, per_task

