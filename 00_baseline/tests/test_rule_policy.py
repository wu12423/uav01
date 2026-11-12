import unittest

from ..common.messages import DecisionState
from ..decision.rule_policy import RulePolicy


class RulePolicyTest(unittest.TestCase):
    def setUp(self):
        self.policy = RulePolicy(0.2)

    def state(self, visible, error=None):
        return DecisionState(0, 100, 100, visible, target_error=error)

    def test_left(self):
        self.assertEqual(self.policy.predict(self.state(True, -0.5)), "LEFT")

    def test_center(self):
        self.assertEqual(self.policy.predict(self.state(True, 0.0)), "HOLD")

    def test_right(self):
        self.assertEqual(self.policy.predict(self.state(True, 0.5)), "RIGHT")

    def test_missing_target(self):
        self.assertEqual(self.policy.predict(self.state(False)), "HOLD")


if __name__ == "__main__":
    unittest.main()
