"""Verify the maintained experiment infrastructure contract."""
import csv
import hashlib
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from uav01_experiments import experiment_io, metrics
from uav01_experiments.experiment_io import rows, write_json, provenance
from uav01_experiments.research1.runners.config import validate_args
from uav01_experiments.research1.runners.resource_monitor import ResourceMonitor
from uav01_experiments.research1.analysis.summary import summarize
from uav01_experiments.research1.runners.supervisor import run

class CompatibilityTests(unittest.TestCase):

    def test_csv_and_json_writes(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            csv_path = folder / "events.csv"
            stream, writer = rows(csv_path, ["event", "count"])
            with stream:
                writer.writerow({"event": "done", "count": 1})
            with csv_path.open(encoding="utf-8", newline="") as stream:
                actual_rows = list(csv.DictReader(stream))
            self.assertEqual(actual_rows, [{"event": "done", "count": "1"}])
            json_path = folder / "state.json"
            write_json(json_path, {"state": "complete"})
            self.assertEqual(json_path.read_text(encoding="utf-8"), '{\n  "state": "complete"\n}\n')

    def test_resource_monitor_writes_existing_fields(self):
        class Process:
            pid = 1234
            def poll(self): return None
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "resources.csv"
            monitor = ResourceMonitor(path, {"worker": Process()}, 0.002)
            with patch("uav01_experiments.research1.runners.resource_monitor._process_usage",
                       return_value=(10, 2048)):
                monitor.start()
                time.sleep(0.02)
                monitor.stop()
            with path.open(newline="", encoding="utf-8") as stream:
                reader = csv.DictReader(stream)
                self.assertEqual(reader.fieldnames, ["time_unix_sec", "interval_start_unix_sec",
                    "interval_sec", "role", "pid", "sample_status", "cpu_percent_one_core", "rss_mb"])
                rows_read = list(reader)
            self.assertTrue(rows_read)
            self.assertEqual(rows_read[0]["role"], "worker")

    def test_provenance_hashes_inputs_and_project_code(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            source, model = folder / "source.bin", folder / "model.bin"
            source.write_bytes(b"source fixture")
            model.write_bytes(b"model fixture")
            record = provenance({"run": "fixture"}, source, model)
            self.assertEqual(record["source_sha256"], hashlib.sha256(source.read_bytes()).hexdigest())
            self.assertEqual(record["model_sha256"], hashlib.sha256(model.read_bytes()).hexdigest())
            self.assertEqual(record["schema_version"], 2)
            self.assertIn("05_experiments/experiment_io.py", record["code_sha256"])
            self.assertIn("00_baseline/pipeline.py", record["code_sha256"])
            ros_paths = [path for path in record["code_sha256"] if path.startswith("04_ros1_ws/")]
            self.assertTrue(ros_paths)
            self.assertTrue(all(path.startswith("04_ros1_ws/src/") for path in ros_paths))
