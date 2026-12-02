"""根据目标的水平偏差输出 LEFT、HOLD 或 RIGHT。"""

from .messages import DecisionState
from .config import validate_threshold


class RulePolicy:
    """使用固定偏差阈值的规则决策器。"""

    def __init__(self, threshold: float = 0.2):
        """设置目标居中判定的阈值。

        :param threshold: 位于 [0, 1] 的有限归一化水平偏差阈值。
        :raises ValueError: 阈值非有限或超出范围。
        """
        validate_threshold(threshold)
        self.threshold = threshold

    def predict(self, state: DecisionState) -> str:
        """根据目标相对画面中心的位置选择动作。

        无目标或无偏差值时返回 ``HOLD``；偏差小于负阈值返回
        ``LEFT``，大于正阈值返回 ``RIGHT``，其余返回 ``HOLD``。

        :param state: 当前帧的决策状态。
        :returns: ``LEFT``、``HOLD`` 或 ``RIGHT``。
        :rtype: str
        """
        if not state.target_visible or state.target_error is None:
            return "HOLD"
        if state.target_error < -self.threshold:
            return "LEFT"
        if state.target_error > self.threshold:
            return "RIGHT"
        return "HOLD"
