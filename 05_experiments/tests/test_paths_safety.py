import unittest
from pathlib import Path

from uav01_experiments import paths


class ProjectPathSafetyTests(unittest.TestCase):
    def test_roots_are_source_relative(self):
        root = paths.project_root()
        results = paths.results_root()
        self.assertEqual(results, root / "06_resources/results")
        self.assertEqual(paths.data_root(), root / "06_resources")
        self.assertEqual(paths.model_root(), root / "10_thirdparty")
        self.assertFalse(paths._overlaps(results, paths.model_root()))
        source = paths.__file__
        self.assertNotIn("/home/wu", Path(source).read_text(encoding="utf-8"))
        self.assertNotIn("/home/amov", Path(source).read_text(encoding="utf-8"))

    def test_result_path_inside_results_root_is_allowed(self):
        self.assertEqual(paths.safe_results_path("06_resources/results/research1/E0/run"),
                         paths.results_root() / "research1/E0/run")

    def test_historical_results_are_rejected(self):
        with self.assertRaises(ValueError):
            paths.safe_results_path("06_resources/results_old/research1/E0_baseline/new_run")


if __name__ == "__main__":
    unittest.main()
