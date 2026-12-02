import unittest

from uav01_baseline.messages import Detection, PerceptionResult, select_target, state_from_target
from uav01_baseline.policy import RulePolicy
from uav01_baseline.pipeline import process_frame


class PipelineTests(unittest.TestCase):
    def test_pipeline_matches_previous_inline_algorithm(self):
        perception = PerceptionResult(7, 200, 100, [
            Detection(0, "person", .8, 10, 0, 30, 20),
            Detection(0, "person", .95, 130, 0, 170, 20),
        ])
        policy = RulePolicy(.2)

        legacy_target = select_target(perception, "person")
        legacy_state = state_from_target(perception, legacy_target)
        legacy_action = policy.predict(legacy_state)
        target, state, action = process_frame(perception, "person", policy)

        self.assertIs(target, legacy_target)
        self.assertEqual(state, legacy_state)
        self.assertEqual(action, legacy_action)

    def test_multiple_targets_select_highest_confidence_and_keep_object(self):
        selected = Detection(0, "person", .9, 70, 10, 90, 30)
        other = Detection(0, "person", .7, 0, 10, 10, 30)
        perception = PerceptionResult(3, 100, 50, [other, selected])

        target, state, action = process_frame(perception, "person", RulePolicy(.2))

        self.assertIs(target, selected)
        self.assertEqual(state.frame_id, 3)
        self.assertEqual(state.target_error, .6)
        self.assertEqual(action, "RIGHT")

    def test_no_target_holds(self):
        perception = PerceptionResult(4, 100, 50, [])

        target, state, action = process_frame(perception, "person", RulePolicy(.2))

        self.assertIsNone(target)
        self.assertFalse(state.target_visible)
        self.assertEqual(action, "HOLD")

    def test_boundary_and_center_hold(self):
        at_boundary = Detection(0, "person", .8, 30, 0, 50, 10)
        centered = Detection(0, "person", .8, 40, 0, 60, 10)

        _, boundary_state, boundary_action = process_frame(
            PerceptionResult(1, 100, 20, [at_boundary]), "person", RulePolicy(.2))
        _, _, centered_action = process_frame(
            PerceptionResult(2, 100, 20, [centered]), "person", RulePolicy(.2))

        self.assertEqual(boundary_state.target_error, -.2)
        self.assertEqual(boundary_action, "HOLD")
        self.assertEqual(centered_action, "HOLD")


if __name__ == "__main__":
    unittest.main()
