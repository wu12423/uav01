"""定义感知与决策共用的数据结构和目标选择函数。"""

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Detection:
    """单个检测框及其类别信息。

    :ivar class_id: 模型输出的类别编号。
    :ivar class_name: 类别名称。
    :ivar confidence: 检测置信度。
    :ivar x1: 检测框左边界的像素坐标。
    :ivar y1: 检测框上边界的像素坐标。
    :ivar x2: 检测框右边界的像素坐标。
    :ivar y2: 检测框下边界的像素坐标。
    """

    class_id: int
    class_name: str
    confidence: float
    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def center_x(self) -> float:
        """返回检测框的水平中心坐标，单位为像素。

        :rtype: float
        """
        return (self.x1 + self.x2) / 2.0


@dataclass
class PerceptionResult:
    """一帧图像的感知输出。

    :ivar frame_id: 源帧编号，用于关联各处理阶段。
    :ivar image_width: 图像宽度，单位为像素。
    :ivar image_height: 图像高度，单位为像素。
    :ivar detections: 该帧的检测框列表。
    :ivar inference_time_ms: 仅模型 API 调用耗时（兼容字段），单位为毫秒。
    :ivar capture_timestamp: 传入检测器的源帧时间戳，缺省为 ``None``。
    """

    frame_id: int
    image_width: int
    image_height: int
    detections: List[Detection] = field(default_factory=list)
    inference_time_ms: float = 0.0
    capture_timestamp: Optional[float] = None
    capture_monotonic_ns: Optional[int] = None


@dataclass
class DecisionState:
    """规则决策所需的目标状态。

    :ivar frame_id: 源帧编号。
    :ivar image_width: 图像宽度，单位为像素。
    :ivar image_height: 图像高度，单位为像素。
    :ivar target_visible: 是否选中了目标类别的检测框。
    :ivar target_class: 选中目标的类别名称；无目标时为 ``None``。
    :ivar target_confidence: 选中目标的置信度；无目标时为 ``None``。
    :ivar target_error: 目标相对画面中心的水平偏差，限制在 [-1, 1]；无目标时为 ``None``。
    :ivar timestamp: 从感知结果传递的源帧时间戳。
    """

    frame_id: int
    image_width: int
    image_height: int
    target_visible: bool
    target_class: Optional[str] = None
    target_confidence: Optional[float] = None
    target_error: Optional[float] = None
    timestamp: Optional[float] = None


def select_target(perception: PerceptionResult, target_class: str) -> Optional[Detection]:
    """选出指定类别中置信度最高的检测框。

    :param perception: 当前帧的感知结果。
    :param target_class: 需要跟踪的类别名称。
    :returns: 选中的检测框；没有匹配类别时返回 ``None``。
    :rtype: Optional[Detection]
    """
    candidates = [d for d in perception.detections if d.class_name == target_class]
    return max(candidates, key=lambda item: item.confidence, default=None)


def build_decision_state(perception: PerceptionResult, target_class: str) -> DecisionState:
    """把感知结果转换为规则决策使用的目标状态。

    水平偏差以画面半宽归一化：目标在左侧为负，右侧为正。
    无匹配目标或图像宽度无效时，返回 ``target_visible=False`` 的状态。

    :param perception: 当前帧的感知结果。
    :param target_class: 需要跟踪的类别名称。
    :returns: 保留源帧编号和时间戳的决策状态。
    :rtype: DecisionState
    """
    target = select_target(perception, target_class)
    return state_from_target(perception, target)


def state_from_target(perception: PerceptionResult, target: Optional[Detection]) -> DecisionState:
    """由已经选出的框构建状态，避免日志与决策重复选框。

    :param perception: 包含源帧信息和图像尺寸的感知结果。
    :param target: 已选中的目标；无目标时为 ``None``。
    :returns: 归一化水平偏差和目标可见状态。
    """
    if target is None or perception.image_width <= 0:
        return DecisionState(perception.frame_id, perception.image_width, perception.image_height,
                             False, timestamp=perception.capture_timestamp)
    half_width = perception.image_width / 2.0
    error = (target.center_x - half_width) / half_width
    return DecisionState(perception.frame_id, perception.image_width, perception.image_height, True,
                         target.class_name, target.confidence, max(-1.0, min(1.0, error)),
                         perception.capture_timestamp)
