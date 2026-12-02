"""One non-preemptive virtual worker."""


class SingleWorker:
    def __init__(self):
        self.current_task_id = None
        self.current_start_ms = None
        self.current_estimated_service_ms = None
        self.busy_total_ms = 0.0
        self.busy_active_ms = 0.0
        self.last_service_complete_ms = 0.0

    @property
    def idle(self):
        return self.current_task_id is None

    def start(self, task_id, now_ms, estimated_service_ms):
        if not self.idle:
            raise RuntimeError("non-preemptive worker is busy")
        self.current_task_id = task_id
        self.current_start_ms = now_ms
        self.current_estimated_service_ms = estimated_service_ms

    def remaining_estimate(self, now_ms):
        if self.idle:
            return 0.0
        elapsed = max(0.0, now_ms - self.current_start_ms)
        return max(0.0, self.current_estimated_service_ms - elapsed)

    def complete(self, now_ms, active_end_ms):
        if self.idle:
            raise RuntimeError("cannot complete while idle")
        duration = now_ms - self.current_start_ms
        self.busy_total_ms += duration
        self.busy_active_ms += max(0.0, min(now_ms, active_end_ms) - min(max(self.current_start_ms, 0.0), active_end_ms))
        self.last_service_complete_ms = now_ms
        task_id = self.current_task_id
        self.current_task_id = None
        self.current_start_ms = None
        self.current_estimated_service_ms = None
        return task_id, duration

