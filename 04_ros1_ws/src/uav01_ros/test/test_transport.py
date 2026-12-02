import json
import unittest

from uav01_baseline.messages import Detection, PerceptionResult
from uav01_ros.transport import (decode_perception, encode_perception,
                                parse_source_header_metadata, source_header)


class TransportProtocolTest(unittest.TestCase):
    def setUp(self):
        self.result = PerceptionResult(
            7, 640, 480, [Detection(0, "person", .9, 1.0, 2.0, 30.0, 40.0)],
            capture_timestamp=12.5, capture_monotonic_ns=987654321)

    def test_round_trip_preserves_protocol_fields(self):
        restored = decode_perception(encode_perception(self.result))
        self.assertEqual(restored, self.result)

    def test_optional_capture_monotonic_field_is_accepted(self):
        payload = json.loads(encode_perception(self.result))
        del payload["capture_monotonic_ns"]
        restored = decode_perception(json.dumps(payload))
        self.assertIsNone(restored.capture_monotonic_ns)

    def test_invalid_json_and_invalid_field_types_fail(self):
        with self.assertRaises(ValueError):
            decode_perception("{")
        payload = json.loads(encode_perception(self.result))
        payload["frame_id"] = True
        with self.assertRaises(ValueError):
            decode_perception(json.dumps(payload))

    def test_empty_detection_list_is_valid(self):
        empty = PerceptionResult(0, 1, 1, [], capture_timestamp=0.0)
        self.assertEqual(decode_perception(encode_perception(empty)), empty)

    def test_timestamp_boundaries_and_source_header(self):
        payload = json.loads(encode_perception(self.result))
        payload["inject_time_unix_sec"] = 0.0
        self.assertEqual(decode_perception(json.dumps(payload)).capture_timestamp, 0.0)
        self.assertEqual(parse_source_header_metadata(source_header(0, 0)), (0, 0))


if __name__ == "__main__":
    unittest.main()
