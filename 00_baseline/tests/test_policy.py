"""验证规则决策对目标位置和无目标状态的处理。"""

import unittest

from uav01_baseline.messages import DecisionState
from uav01_baseline.policy import RulePolicy


class RulePolicyTest(unittest.TestCase):
    """覆盖偏左、居中、偏右和无目标四种规则输入。"""

    def setUp(self):
        """为每个用例创建阈值为 0.2 的规则决策器。"""
        self.policy = RulePolicy(0.2)

    def state(self, visible, error=None):
        """构造测试用的决策状态。

        :param visible: 是否检测到目标。
        :param error: 目标的归一化水平偏差；无目标时可省略。
        :returns: 使用固定帧编号和图像尺寸的状态。
        :rtype: DecisionState
        """
        return DecisionState(0, 100, 100, visible, target_error=error)

    def test_left(self):
        """目标明显偏左时输出 ``LEFT``。"""
        self.assertEqual(self.policy.predict(self.state(True, -0.5)), "LEFT")

    def test_center(self):
        """目标处于阈值范围内时输出 ``HOLD``。"""
        self.assertEqual(self.policy.predict(self.state(True, 0.0)), "HOLD")

    def test_right(self):
        """目标明显偏右时输出 ``RIGHT``。"""
        self.assertEqual(self.policy.predict(self.state(True, 0.5)), "RIGHT")

    def test_missing_target(self):
        """没有目标时输出 ``HOLD``。"""
        self.assertEqual(self.policy.predict(self.state(False)), "HOLD")


if __name__ == "__main__":
    unittest.main()
