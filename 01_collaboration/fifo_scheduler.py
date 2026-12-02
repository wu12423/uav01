"""单消费者 FIFO 工作线程；不执行覆盖或丢旧帧策略。"""

import threading
import time
from collections import deque


class FifoWorker:
    """用有界、线程安全 FIFO 将 ROS 回调与单个推理线程解耦。

    队列达到安全容量时拒绝新任务并返回明确溢出状态；既有排队任务仍按
    FIFO 顺序执行。任务执行异常由调用方记录，Worker 随后继续排空队列。
    """

    def __init__(self, capacity, processor, event_callback):
        if type(capacity) is not int or capacity < 1:
            raise ValueError("FIFO capacity must be a positive integer")
        self.capacity = capacity
        self.processor = processor
        self.event_callback = event_callback
        self._items = deque()
        self._condition = threading.Condition()
        self._accepting = True
        self._stop_requested = False
        self._thread = threading.Thread(target=self._run, name="perception-fifo-worker",
                                        daemon=False)
        self._started_ns = None
        self._stopped_ns = None
        self._busy_ns = 0
        self._idle_ns = 0
        self._processed_count = 0
        self._failed_count = 0
        self._overflow_count = 0
        self._scheduler_drop_count = 0
        self._max_queue_depth = 0
        self._queue_drained_ns = None
        self._queue_policy = "fifo"
        self._dequeue_event = "dequeue"
        self._complete_event = "task_complete"

    def start(self):
        """启动唯一 Worker。"""
        self._thread.start()

    @property
    def worker_count(self):
        return 1

    @property
    def max_queue_depth(self):
        with self._condition:
            return self._max_queue_depth

    @property
    def current_queue_depth(self):
        with self._condition:
            return len(self._items)

    def enqueue(self, task):
        """尝试将任务追加到 FIFO，返回深度及是否接受。"""
        with self._condition:
            if not self._accepting:
                self._scheduler_drop_count += 1
                return {"accepted": False, "status": "not_accepting",
                        "queue_depth": len(self._items),
                        "max_queue_depth": self._max_queue_depth}
            if len(self._items) >= self.capacity:
                self._overflow_count += 1
                self._scheduler_drop_count += 1
                return {"accepted": False, "status": "queue_overflow",
                        "queue_depth": len(self._items),
                        "max_queue_depth": self._max_queue_depth}
            self._items.append(task)
            task["enqueue_monotonic_ns"] = time.monotonic_ns()
            task["enqueue_time_unix_sec"] = time.time_ns() / 1e9
            depth = len(self._items)
            task["queue_depth_at_enqueue"] = depth
            self._max_queue_depth = max(self._max_queue_depth, depth)
            self.event_callback("enqueue", task, queue_depth=depth,
                                max_queue_depth=self._max_queue_depth,
                                time_monotonic_ns=task["enqueue_monotonic_ns"])
            self._condition.notify()
            return {"accepted": True, "status": "enqueued", "queue_depth": depth,
                    "max_queue_depth": self._max_queue_depth}

    def stop_accepting(self):
        """停止接收新任务；已入队任务仍会全部处理。"""
        with self._condition:
            self._accepting = False

    def drain_and_stop(self, timeout_sec):
        """停止入队并等待队列排空和 Worker 退出。"""
        self.stop_accepting()
        with self._condition:
            self._stop_requested = True
            self._condition.notify_all()
        self._thread.join(timeout=max(0.0, timeout_sec))
        return not self._thread.is_alive()

    def snapshot(self):
        """返回可序列化的队列与 Worker 统计。"""
        with self._condition:
            return {"policy": self._queue_policy, "worker_count": self.worker_count,
                    "worker_alive": self._thread.is_alive(),
                    "capacity": self.capacity, "current_queue_depth": len(self._items),
                    "max_queue_depth": self._max_queue_depth,
                    "scheduler_drop_count": self._scheduler_drop_count,
                    "queue_overflow_count": self._overflow_count,
                    "processed_count": self._processed_count,
                    "processing_error_count": self._failed_count,
                    "worker_start_monotonic_ns": self._started_ns,
                    "worker_stop_monotonic_ns": self._stopped_ns,
                    "queue_drained_monotonic_ns": self._queue_drained_ns,
                    "worker_busy_time_sec": self._busy_ns / 1e9,
                    "worker_idle_time_sec": self._idle_ns / 1e9,
                    "accepting": self._accepting}

    def _run(self):
        self._started_ns = time.monotonic_ns()
        while True:
            with self._condition:
                idle_start = time.monotonic_ns()
                while not self._items and not self._stop_requested:
                    self._condition.wait(timeout=0.1)
                self._idle_ns += time.monotonic_ns() - idle_start
                if not self._items and self._stop_requested:
                    break
                task = self._items.popleft()
                depth = len(self._items)
            dequeue_ns = time.monotonic_ns()
            task["dequeue_monotonic_ns"] = dequeue_ns
            task["dequeue_time_unix_sec"] = time.time_ns() / 1e9
            task["queue_depth_at_dequeue"] = depth
            try:
                self.event_callback(self._dequeue_event, task, queue_depth=depth,
                                    max_queue_depth=self._max_queue_depth,
                                    time_monotonic_ns=dequeue_ns,
                                    dequeue_time=task["dequeue_time_unix_sec"])
                self.processor(task, dequeue_ns, depth)
                with self._condition:
                    self._processed_count += 1
                    remaining_depth = len(self._items)
                    if remaining_depth == 0:
                        self._queue_drained_ns = time.monotonic_ns()
                    self.event_callback(self._complete_event, task, queue_depth=remaining_depth,
                                        max_queue_depth=self._max_queue_depth,
                                        time_monotonic_ns=time.monotonic_ns(), status="completed")
            except Exception as exc:  # processor failures are task-scoped and reported
                with self._condition:
                    self._failed_count += 1
                    remaining_depth = len(self._items)
                    if remaining_depth == 0:
                        self._queue_drained_ns = time.monotonic_ns()
                    try:
                        self.event_callback(self._complete_event, task, queue_depth=remaining_depth,
                                            max_queue_depth=self._max_queue_depth,
                                            time_monotonic_ns=time.monotonic_ns(), status="failed")
                    except Exception:
                        pass
                try:
                    self.event_callback("processing_error", task, queue_depth=depth,
                                        max_queue_depth=self._max_queue_depth,
                                        error=f"{type(exc).__name__}: {exc}")
                except Exception:
                    pass
            finally:
                self._busy_ns += time.monotonic_ns() - dequeue_ns
        self._stopped_ns = time.monotonic_ns()


class LatestOnlyWorker(FifoWorker):
    """Single non-preemptive worker with one replaceable waiting slot.

    Worker lifecycle, processing and drain behavior are inherited from
    :class:`FifoWorker`; only the atomic admission policy differs.
    """

    def __init__(self, processor, event_callback):
        super().__init__(1, processor, event_callback)
        self._queue_policy = "latest_only"
        self._dequeue_event = "latest_dequeue"
        self._complete_event = "latest_task_complete"
        self._superseded_count = 0

    def enqueue(self, task):
        """Place task in the waiting slot, atomically superseding its prior item."""
        with self._condition:
            if not self._accepting:
                self._scheduler_drop_count += 1
                return {"accepted": False, "status": "not_accepting",
                        "queue_depth": len(self._items),
                        "max_queue_depth": self._max_queue_depth}
            now_ns = time.monotonic_ns()
            now_unix = time.time_ns() / 1e9
            task["enqueue_monotonic_ns"] = now_ns
            task["enqueue_time_unix_sec"] = now_unix
            task["queue_depth_at_enqueue"] = 1
            incoming_id = task.get("frame_id", "")
            replaced = bool(self._items)
            replaced_id = None
            if replaced:
                old = self._items[0]
                replaced_id = old.get("frame_id")
                self._items[0] = task
                self._superseded_count += 1
                self.event_callback("latest_replace_old", old,
                                    incoming_frame_id=incoming_id,
                                    replaced_frame_id=old.get("frame_id", ""),
                                    enqueue_time=now_unix, replace_time=now_unix,
                                    enqueue_monotonic_ns=now_ns,
                                    replace_monotonic_ns=now_ns,
                                    replacement_reason="newer_scheduler_arrival",
                                    queue_depth=1, max_queue_depth=1,
                                    time_monotonic_ns=now_ns)
                event_name = "latest_enqueue"
            else:
                self._items.append(task)
                event_name = "latest_enqueue"
            self._max_queue_depth = 1
            self.event_callback(event_name, task,
                                incoming_frame_id=incoming_id,
                                enqueue_time=now_unix,
                                enqueue_monotonic_ns=now_ns,
                                queue_depth=1, max_queue_depth=1,
                                time_monotonic_ns=now_ns)
            self._condition.notify()
            return {"accepted": True,
                    "status": "replaced_old" if replaced else "enqueued",
                    "queue_depth": 1, "max_queue_depth": 1,
                    "replaced_frame_id": replaced_id}

    def snapshot(self):
        result = super().snapshot()
        result.update({"policy": self._queue_policy,
                       "latest_replace_count": self._superseded_count,
                       "superseded_count": self._superseded_count})
        return result
