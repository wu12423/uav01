"""Scheduling policy implementations with a common callback contract."""


class SchedulingPolicy:
    def __init__(self, name, capacity):
        if capacity < 1:
            raise ValueError("waiting capacity must be positive")
        self.name = name
        self.capacity = capacity
        self._queue = []
        self.superseded_count = 0

    def on_arrival(self, task, now_ms, context):
        if len(self._queue) >= self.capacity:
            return "reject_queue_full", None
        self._queue.append(task)
        return "admit", None

    def select_next(self, now_ms, context):
        return self._queue.pop(0) if self._queue else None

    def on_service_complete(self, task, now_ms):
        return None

    def can_start(self, task, now_ms, context):
        return True, None

    def get_queue_state(self):
        return list(self._queue)


class BoundedFifoPolicy(SchedulingPolicy):
    pass


class LatestOnlyPolicy(SchedulingPolicy):
    def __init__(self):
        super().__init__("latest_only", 1)

    def on_arrival(self, task, now_ms, context):
        replaced = None
        if self._queue:
            replaced = self._queue[0]
            self._queue[0] = task
            self.superseded_count += 1
        else:
            self._queue.append(task)
        return "admit", replaced


class DeadlineAwareFifoPolicy(BoundedFifoPolicy):
    def __init__(self, capacity=4):
        super().__init__("deadline_aware_fifo", capacity)

    def on_arrival(self, task, now_ms, context):
        c_hat, predicted = context.projected_finish(task, now_ms)
        task.estimated_service_time_ms = c_hat
        task.predicted_finish_time_ms = predicted
        task.prediction_slack_ms = task.absolute_deadline_ms - predicted
        if predicted > task.absolute_deadline_ms:
            return "reject_infeasible", predicted
        if len(self._queue) >= self.capacity:
            return "reject_queue_full", predicted
        self._queue.append(task)
        return "admit", predicted

    def can_start(self, task, now_ms, context):
        c_hat = context.estimate(task, now_ms)
        h_hat = context.handoff_estimate_ms
        predicted = now_ms + c_hat + h_hat
        task.estimated_service_time_ms = c_hat
        task.predicted_finish_time_ms = predicted
        task.prediction_slack_ms = task.absolute_deadline_ms - predicted
        return predicted <= task.absolute_deadline_ms, predicted

