"""覆盖指标边界、原始日志完整性和资源统计窗口。"""

import csv
import json
import tempfile
import unittest
from pathlib import Path

from uav01_experiments.experiment_io import prepare_output, write_json
from uav01_experiments.research1.analysis.metrics import aoi_metrics
from uav01_experiments.research1.analysis.summary import summarize, resource_summary


class MetricsTest(unittest.TestCase):
    def test_aoi_integrates_between_updates_and_tail(self):
        result = aoi_metrics([(2, 1), (5, 4)], 0, 10)
        self.assertAlmostEqual(result["aoi_time_mean_ms"], 3125)
        self.assertEqual(result["aoi_peak_ms"], 6000)
        self.assertEqual(result["aoi_undefined_sec"], 2)
        self.assertEqual(result["aoi_coverage_ratio"], .8)

    def test_old_frame_does_not_reset_age(self):
        self.assertEqual(aoi_metrics([(2, 1), (7, 0), (5, 4)], 0, 10),
                         aoi_metrics([(2, 1), (5, 4)], 0, 10))

    def test_time_weighted_p95_is_reported_and_old_frame_does_not_change_it(self):
        timely = aoi_metrics([(2, 1), (5, 4)], 0, 10)
        late_old = aoi_metrics([(2, 1), (7, 0), (5, 4)], 0, 10)
        self.assertAlmostEqual(timely["aoi_time_p95_ms"], late_old["aoi_time_p95_ms"])
        self.assertGreater(timely["aoi_time_p95_ms"], timely["aoi_time_mean_ms"])
        self.assertLessEqual(timely["aoi_time_p95_ms"], timely["aoi_peak_ms"])

    def test_no_updates_and_update_after_window(self):
        result = aoi_metrics([], 0, 10)
        self.assertIsNone(result["aoi_time_mean_ms"])
        self.assertEqual(result["aoi_undefined_sec"], 10)
        self.assertEqual(aoi_metrics([(11, 9)], 0, 10)["aoi_coverage_sec"], 0)

    def test_single_update_and_zero_duration(self):
        self.assertEqual(aoi_metrics([(2, 1)], 0, 10)["aoi_time_mean_ms"], 5000)
        self.assertIsNone(aoi_metrics([(2, 1)], 2, 2)["aoi_time_mean_ms"])

    def test_preexisting_update_covers_whole_window(self):
        self.assertEqual(aoi_metrics([(1, 0)], 2, 4)["aoi_time_mean_ms"], 3000)


class LogIntegrityTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.output = Path(self.folder.name)
        self.inputs = [dict(frame_id=i, video_time_sec=i, inject_time_unix_sec=i + 1,
                            publish_time_unix_sec=i + 1.01) for i in range(3)]
        self.perceptions = [dict(frame_id=i, receive_time_unix_sec=i + 1.02,
                                 inference_start_unix_sec=i + 1.03, inference_end_unix_sec=i + 1.04,
                                 perception_publish_time_unix_sec=i + 1.05, detection_count=0) for i in range(3)]
        self.decisions = [dict(frame_id=i, decision_receive_time_unix_sec=i + 1.06,
                               decision_output_time_unix_sec=i + 1.07, status="no_target",
                               action="HOLD", target_error="", selected_box="", target_visible=False) for i in range(3)]
        self.headers = [list(v[0]) for v in (self.inputs, self.perceptions, self.decisions)]
        write_json(self.output / "replay_state.json", {"status": "complete",
                   "observation_start_unix_sec": 1, "observation_end_unix_sec": 4})

    def save(self):
        for name, values, header in zip(("inputs", "perception", "decisions"),
                                        (self.inputs, self.perceptions, self.decisions), self.headers):
            with (self.output / f"{name}.csv").open("w", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=header)
                writer.writeheader()
                writer.writerows(values)

    def assert_invalid(self):
        self.save()
        with self.assertRaises(ValueError):
            summarize(self.output)
        self.assertFalse(json.loads((self.output / "validation.json").read_text())["valid"])
        self.assertEqual(json.loads((self.output / "summary.json").read_text())["status"], "invalid_logs")

    def test_zero_outputs_have_zero_frequency(self):
        self.decisions.clear()
        self.save()
        result = summarize(self.output)
        self.assertEqual(result["decision_fps"], 0)
        self.assertEqual(result["no_decision_ratio"], 1)
        self.assertEqual(result["aoi_undefined_sec"], 3)

    def test_duplicate_input_rejected(self):
        self.inputs.append(self.inputs[0].copy())
        self.assert_invalid()

    def test_duplicate_decision_rejected(self):
        self.decisions.append(self.decisions[0].copy())
        self.assert_invalid()

    def test_unknown_decision_rejected(self):
        self.decisions[0]["frame_id"] = 99
        self.assert_invalid()

    def test_time_reversal_rejected(self):
        self.perceptions[0]["inference_end_unix_sec"] = .5
        self.assert_invalid()

    def test_nan_rejected(self):
        self.decisions[0]["target_error"] = "nan"
        self.assert_invalid()

    def test_late_decision_does_not_extend_window(self):
        self.decisions[-1]["decision_output_time_unix_sec"] = 5
        self.save()
        result = summarize(self.output)
        self.assertEqual(result["late_decision_count"], 1)
        self.assertAlmostEqual(result["decision_fps"], 2 / 3)
        self.assertEqual(result["aoi_observation_end_unix_sec"], 4)

    def test_monotonic_measurements_and_stage_counts(self):
        base = 5_000_000_000
        for i in range(3):
            injected = base + i * 1_000_000_000
            self.inputs[i].update(inject_monotonic_ns=injected,
                                  publish_monotonic_ns=injected + 10_000_000)
            receive = injected + 20_000_000
            self.perceptions[i].update(
                receive_monotonic_ns=receive,
                image_conversion_complete_monotonic_ns=receive + 5_000_000,
                inference_start_monotonic_ns=receive + 5_000_000,
                yolo_start_monotonic_ns=receive + 6_000_000,
                yolo_end_monotonic_ns=receive + 25_000_000,
                inference_end_monotonic_ns=receive + 26_000_000,
                perception_publish_call_monotonic_ns=receive + 27_000_000,
                perception_publish_complete_monotonic_ns=receive + 28_000_000,
                callback_complete_monotonic_ns=receive + 35_000_000)
            decision_receive = injected + 60_000_000
            self.decisions[i].update(
                decision_receive_monotonic_ns=decision_receive,
                decision_output_monotonic_ns=injected + 70_000_000,
                decision_publish_call_monotonic_ns=injected + 71_000_000,
                decision_publish_complete_monotonic_ns=injected + 72_000_000,
                decision_callback_complete_monotonic_ns=injected + 73_000_000)
        write_json(self.output / "replay_state.json", {
            "status": "complete", "observation_start_unix_sec": 1,
            "observation_end_unix_sec": 4,
            "observation_start_monotonic_ns": base,
            "observation_end_monotonic_ns": base + 3_000_000_000})
        self.headers = [list(values[0]) for values in
                        (self.inputs, self.perceptions, self.decisions)]
        self.save()
        result = summarize(self.output)
        self.assertEqual(result["measurement_clock"], "CLOCK_MONOTONIC on one host")
        self.assertEqual(result["input_count"], 3)
        self.assertEqual(result["perception_received_count"], 3)
        self.assertEqual(result["perception_completed_count"], 3)
        self.assertEqual(result["no_target_count"], 3)
        self.assertEqual(result["no_decision_count"], 0)
        self.assertAlmostEqual(result["perception_service_p50_ms"], 35)
        self.assertAlmostEqual(result["decision_execution_p50_ms"], 10)
        self.assertAlmostEqual(result["end_to_end_latency_p50_ms"], 70)
        self.assertIsNotNone(result["aoi_time_p95_ms"])
        self.assertTrue((self.output / "report.md").is_file())

    def test_fifo_scheduler_metrics_and_frame_events(self):
        base = 5_000_000_000
        for i in range(3):
            injected = base + i * 1_000_000_000
            self.inputs[i].update(inject_monotonic_ns=injected,
                                  publish_monotonic_ns=injected + 10_000_000,
                                  scheduled_monotonic_ns=injected,
                                  publish_call_monotonic_ns=injected + 10_000_000,
                                  publish_jitter_ms=1.0,
                                  video_loop_index=i // 2, source_frame_index=i % 2)
            receive = injected + 20_000_000
            self.perceptions[i].update(
                receive_monotonic_ns=receive,
                image_conversion_complete_monotonic_ns=receive + 4_000_000,
                inference_start_monotonic_ns=receive + 5_000_000,
                yolo_start_monotonic_ns=receive + 6_000_000,
                yolo_end_monotonic_ns=receive + 25_000_000,
                inference_end_monotonic_ns=receive + 26_000_000,
                perception_publish_call_monotonic_ns=receive + 27_000_000,
                perception_publish_complete_monotonic_ns=receive + 28_000_000,
                callback_complete_monotonic_ns=receive + 35_000_000)
            decision_receive = injected + 60_000_000
            self.decisions[i].update(
                decision_receive_monotonic_ns=decision_receive,
                decision_output_monotonic_ns=injected + 70_000_000,
                decision_publish_call_monotonic_ns=injected + 71_000_000,
                decision_publish_complete_monotonic_ns=injected + 72_000_000,
                decision_callback_complete_monotonic_ns=injected + 73_000_000)
        self.headers = [list(values[0]) for values in
                        (self.inputs, self.perceptions, self.decisions)]
        self.save()
        (self.output / "config.json").write_text(json.dumps({
            "schema_version": 2, "perception_mode": "fifo_worker", "scheduler_capacity": 512}))
        events = []
        fields = ["frame_id", "event", "time_unix_sec", "time_monotonic_ns", "queue_depth",
                  "max_queue_depth", "queue_capacity", "worker_id", "status", "error"]
        for i in range(3):
            start = base + i * 1_000_000_000 + 20_000_000
            for name, offset, depth in (("scheduler_arrival", 0, 0), ("enqueue", 1_000_000, i + 1),
                                        ("dequeue", 2_000_000, i),
                                        ("inference_start", 5_000_000, i),
                                        ("inference_end", 26_000_000, i),
                                        ("perception_publish", 27_000_000, i),
                                        ("task_complete", 35_000_000, 0)):
                events.append({"frame_id": i, "event": name,
                               "time_unix_sec": 1.02 + i + offset / 1e9,
                               "time_monotonic_ns": start + offset,
                               "queue_depth": depth, "max_queue_depth": max(1, i + 1),
                               "queue_capacity": 512, "worker_id": 0,
                               "status": "completed" if name == "task_complete" else "", "error": ""})
        with (self.output / "scheduler_events.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader(); writer.writerows(events)
        write_json(self.output / "scheduler_state.json", {
            "worker_count": 1, "capacity": 512, "current_queue_depth": 0,
            "max_queue_depth": 3, "scheduler_drop_count": 0, "queue_overflow_count": 0,
            "processing_error_count": 0, "worker_busy_time_sec": .1,
            "worker_idle_time_sec": 2.9, "drain_duration_ms": 12.0,
            "remaining_task_count": 0, "shutdown_complete": True})
        result = summarize(self.output)
        self.assertEqual(result["scheduler_mode"], "fifo_worker")
        self.assertEqual(result["scheduler_arrival_count"], 3)
        self.assertEqual(result["scheduler_enqueue_count"], 3)
        self.assertEqual(result["scheduler_dequeue_count"], 3)
        self.assertEqual(result["worker_count"], 1)
        self.assertEqual(result["scheduler_max_queue_depth"], 3)
        self.assertAlmostEqual(result["scheduler_queue_wait_p50_ms"], 1.0)
        self.assertEqual(result["worker_drain_duration_ms"], 12.0)
        self.assertEqual(result["publish_jitter_p95_ms"], 1.0)
        with (self.output / "frames.csv").open(newline="") as stream:
            frame = next(csv.DictReader(stream))
        self.assertEqual(frame["video_loop_index"], "0")
        self.assertEqual(frame["source_frame_index"], "0")
        self.assertTrue(frame["enqueue_monotonic_ns"])

    def test_empty_input_is_distinct_from_zero_throughput(self):
        self.inputs.clear()
        self.perceptions.clear()
        self.decisions.clear()
        write_json(self.output / "replay_state.json", {"status": "complete",
                   "observation_start_unix_sec": None, "observation_end_unix_sec": None})
        self.save()
        self.assertIsNone(summarize(self.output)["decision_fps"])

    def test_output_directory_is_exclusive(self):
        p = self.output / "new_run"
        prepare_output(p)
        with self.assertRaises(FileExistsError):
            prepare_output(p)

    def test_resource_intervals_split_at_window_boundaries(self):
        path = self.output / "resources.csv"
        header = ["role", "sample_status", "time_unix_sec", "interval_start_unix_sec",
                  "interval_sec", "cpu_percent_one_core", "rss_mb"]
        with path.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=header)
            writer.writeheader()
            for left, right, cpu in [(0, 2, 500), (2, 3, 20), (3, 5, 80), (4.5, 6, 900), (5, 6, 0)]:
                writer.writerow(dict(role="perception", sample_status="ok", time_unix_sec=right,
                                     interval_start_unix_sec=left, interval_sec=right-left,
                                     cpu_percent_one_core=cpu, rss_mb=100))
        result = resource_summary(path, 2, 5)["by_role_and_phase"]["perception"]
        self.assertEqual(result["active"]["cpu_one_core_time_mean_percent"], 60)
        self.assertEqual(result["active"]["sample_count"], 2)
        self.assertEqual(result["boundary"]["sample_count"], 1)
