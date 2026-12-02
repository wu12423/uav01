"""验证单消费者 FIFO 的顺序、容量告警和优雅排空。"""

import threading
import unittest

from uav01_collaboration.fifo_scheduler import FifoWorker, LatestOnlyWorker


class FifoWorkerTest(unittest.TestCase):
    def test_single_worker_processes_tasks_in_fifo_order(self):
        processed = []
        events = []
        worker = FifoWorker(4, lambda task, *_: processed.append(task["frame_id"]),
                            lambda event, task, **kw: events.append((event, task["frame_id"])))
        worker.start()
        for frame_id in range(4):
            self.assertTrue(worker.enqueue({"frame_id": frame_id})["accepted"])
        self.assertTrue(worker.drain_and_stop(2))
        self.assertEqual(processed, [0, 1, 2, 3])
        self.assertEqual(worker.worker_count, 1)
        self.assertEqual(worker.snapshot()["processed_count"], 4)
        self.assertEqual(worker.snapshot()["current_queue_depth"], 0)

    def test_full_queue_reports_overflow_without_replacing_old_tasks(self):
        entered = threading.Event()
        release = threading.Event()
        processed = []

        def process(task, *_):
            if task["frame_id"] == 0:
                entered.set()
                release.wait(2)
            processed.append(task["frame_id"])

        worker = FifoWorker(1, process, lambda *_args, **_kwargs: None)
        worker.start()
        self.assertTrue(worker.enqueue({"frame_id": 0})["accepted"])
        self.assertTrue(entered.wait(1))
        self.assertTrue(worker.enqueue({"frame_id": 1})["accepted"])
        overflow = worker.enqueue({"frame_id": 2})
        self.assertFalse(overflow["accepted"])
        self.assertEqual(overflow["status"], "queue_overflow")
        release.set()
        self.assertTrue(worker.drain_and_stop(2))
        self.assertEqual(processed, [0, 1])
        state = worker.snapshot()
        self.assertEqual(state["queue_overflow_count"], 1)
        self.assertEqual(state["scheduler_drop_count"], 1)
        self.assertEqual(state["max_queue_depth"], 1)

    def test_latest_only_replaces_waiting_task_without_cancelling_worker(self):
        entered = threading.Event()
        release = threading.Event()
        processed, events = [], []

        def process(task, *_):
            if task["frame_id"] == 0:
                entered.set()
                release.wait(2)
            processed.append(task["frame_id"])

        worker = LatestOnlyWorker(process,
            lambda event, task, **kw: events.append((event, task["frame_id"], kw)))
        worker.start()
        worker.enqueue({"frame_id": 0})
        self.assertTrue(entered.wait(1))
        worker.enqueue({"frame_id": 1})
        replaced = worker.enqueue({"frame_id": 2})
        self.assertEqual(replaced["status"], "replaced_old")
        self.assertEqual(replaced["replaced_frame_id"], 1)
        self.assertEqual(worker.current_queue_depth, 1)
        release.set()
        self.assertTrue(worker.drain_and_stop(2))
        self.assertEqual(processed, [0, 2])
        state = worker.snapshot()
        self.assertEqual(state["policy"], "latest_only")
        self.assertEqual(state["superseded_count"], 1)
        self.assertEqual(state["queue_overflow_count"], 0)
        self.assertEqual(state["scheduler_drop_count"], 0)
        self.assertEqual(state["processed_count"] + state["superseded_count"], 3)
        replaced_event = next(row for row in events if row[0] == "latest_replace_old")
        self.assertEqual(replaced_event[1], 1)
        self.assertEqual(replaced_event[2]["incoming_frame_id"], 2)


if __name__ == "__main__":
    unittest.main()
