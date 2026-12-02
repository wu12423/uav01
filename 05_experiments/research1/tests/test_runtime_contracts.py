"""验证进程故障、超时清理、消息校验与监控异常传播。"""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from uav01_baseline.config import InferenceConfig, validate_threshold
from uav01_baseline.messages import Detection, PerceptionResult
from uav01_experiments.research1.runners.config import validate_args
from uav01_experiments.experiment_io import write_json
from uav01_experiments.research1.runners.resource_monitor import ResourceMonitor
from uav01_experiments.research1.runners.supervisor import check_health, stop_processes, supervise
from uav01_ros.transport import (decode_perception, encode_perception, parse_source_header,
                                 parse_source_header_metadata, source_header)


class FakeProcess:
    def __init__(self, code=None):
        self.code = code
        self.signals = []

    def poll(self):
        return self.code

    def send_signal(self, value):
        self.signals.append("interrupt")

    def terminate(self):
        self.signals.append("terminate")

    def kill(self):
        self.signals.append("kill")
        self.code = -9

    def wait(self, timeout):
        if self.code is None:
            raise subprocess.TimeoutExpired("fake", timeout)
        return self.code


class RuntimeTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.output = Path(self.folder.name)
        self.processes = {name: FakeProcess() for name in ("replay", "perception", "decision")}
        self.monitor = SimpleNamespace(error=None)
        self.args = SimpleNamespace(startup_timeout=.01, run_timeout=.01, drain_timeout=.01, quiet_seconds=0)

    def test_worker_failure_detected_while_replay_alive(self):
        self.processes["perception"].code = 1
        with self.assertRaisesRegex(RuntimeError, "perception exited"):
            check_health(self.processes, self.monitor, self.output)

    def test_startup_timeout(self):
        with self.assertRaisesRegex(TimeoutError, "startup"):
            supervise(self.args, self.processes, self.monitor, self.output)

    def test_runtime_timeout(self):
        write_json(self.output / "replay_state.json", {"status": "running"})
        with self.assertRaisesRegex(TimeoutError, "run-timeout"):
            supervise(self.args, self.processes, self.monitor, self.output)

    def test_drain_timeout(self):
        write_json(self.output / "replay_state.json", {"status": "complete", "last_published_frame_id": 2})
        self.processes["replay"].code = 0
        with self.assertRaisesRegex(TimeoutError, "drain"):
            supervise(self.args, self.processes, self.monitor, self.output)

    def test_stubborn_processes_are_all_killed(self):
        self.assertEqual(stop_processes(self.processes, timeout=0), [])
        for process in self.processes.values():
            self.assertEqual(process.signals, ["interrupt", "terminate", "kill"])

    def test_monitor_exception_is_reported(self):
        monitor = ResourceMonitor(self.output / "missing" / "resources.csv", {}, .01)
        monitor.start()
        monitor.stop()
        self.assertIn("FileNotFoundError", monitor.error)
        with self.assertRaisesRegex(RuntimeError, "resource monitor failed"):
            check_health(self.processes, monitor, self.output)

    def test_configuration_rejects_nonfinite_and_invalid_ranges(self):
        for value in (float("nan"), float("inf"), -.1, 1.1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_threshold(value)
        with self.assertRaises(ValueError):
            InferenceConfig(image_size=0)

    def test_legacy_queue_value_fills_unset_topic_queues(self):
        args = SimpleNamespace(output=str(self.output), queue=2, image_pub_queue=None,
                               image_sub_queue=None, detection_pub_queue=None,
                               decision_sub_queue=None, decision_pub_queue=None,
                               scheduler_capacity=512, worker_shutdown_timeout=60,
                               duration=30.0, loop_video=True, perception_mode="fifo_worker")
        validate_args(args)
        self.assertEqual([args.image_pub_queue, args.image_sub_queue,
                          args.detection_pub_queue, args.decision_sub_queue,
                          args.decision_pub_queue], [2, 2, 2, 2, 2])
        self.assertEqual(args.scheduler_capacity, 512)

    def test_loop_video_requires_fixed_duration(self):
        args = SimpleNamespace(output=str(self.output), loop_video=True, duration=None)
        with self.assertRaisesRegex(ValueError, "requires --duration"):
            validate_args(args)

    def test_detection_protocol_roundtrip_and_validation(self):
        result = PerceptionResult(2, 100, 100, [Detection(0, "person", .9, 1, 2, 30, 40)], capture_timestamp=10)
        self.assertEqual(decode_perception(encode_perception(result)), result)
        payload = json.loads(encode_perception(result))
        payload["detections"][0]["x2"] = 0
        with self.assertRaises(ValueError):
            decode_perception(json.dumps(payload))
        with self.assertRaises(ValueError):
            parse_source_header("camera_optical_frame")

    def test_source_header_keeps_frame_id_and_carries_optional_monotonic_time(self):
        self.assertEqual(parse_source_header(source_header(12, 987654321)), 12)
        self.assertEqual(parse_source_header_metadata(source_header(12, 987654321)),
                         (12, 987654321))
        self.assertEqual(parse_source_header_metadata(source_header(12)), (12, None))
