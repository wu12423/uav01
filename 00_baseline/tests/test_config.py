import math
import unittest

from uav01_baseline.validation import finite_number
from uav01_baseline.config import InferenceConfig, validate_threshold


class ConfigTests(unittest.TestCase):
    def test_defaults_and_valid_values(self):
        self.assertEqual(InferenceConfig(), InferenceConfig(640, .25, "cpu"))
        self.assertEqual(finite_number("x", 2), 2.0)
        validate_threshold(0)
        validate_threshold(1)

    def test_invalid_values(self):
        for value in (True, "1", float("nan"), float("inf"), -1):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    finite_number("x", value)
        for kwargs in ({"image_size": 0}, {"confidence": 1.1}, {"device": " "}):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    InferenceConfig(**kwargs)
        for value in (-.01, 1.01, math.inf):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    validate_threshold(value)


if __name__ == "__main__":
    unittest.main()
