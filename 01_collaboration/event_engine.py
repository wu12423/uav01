"""Deterministic virtual-time event queue."""

import heapq
import itertools


# A fixed ordering resolves events sharing a virtual timestamp.
EVENT_PRIORITY = {
    "service_complete": 0,
    "handoff_complete": 1,
    "task_arrival": 5,
}


class EventEngine:
    def __init__(self):
        self._heap = []
        self._sequence = itertools.count()

    def schedule(self, time_ms, event_type, payload):
        if time_ms < 0:
            raise ValueError("event time must be nonnegative")
        priority = EVENT_PRIORITY.get(event_type, 3)
        heapq.heappush(self._heap, (float(time_ms), priority, next(self._sequence), event_type, payload))

    def pop(self):
        time_ms, _, sequence, event_type, payload = heapq.heappop(self._heap)
        return time_ms, sequence, event_type, payload

    def __bool__(self):
        return bool(self._heap)

