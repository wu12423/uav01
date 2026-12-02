"""Fixed Baseline inference and decision-threshold configuration."""

from dataclasses import dataclass

from .validation import finite_number


@dataclass(frozen=True)
class InferenceConfig:
    """固定推理配置；纯 Python 与 ROS 使用同一校验规则。"""

    image_size: int = 640
    confidence: float = 0.25
    device: str = "cpu"

    def __post_init__(self):
        if type(self.image_size) is not int or self.image_size < 1:
            raise ValueError("image_size must be a positive integer")
        finite_number("confidence", self.confidence)
        if self.confidence > 1:
            raise ValueError("confidence must be in [0, 1]")
        if not isinstance(self.device, str) or not self.device.strip():
            raise ValueError("device must be a nonempty string")


def validate_threshold(value) -> None:
    """归一化水平偏差阈值必须在 [0, 1] 内。"""
    finite_number("threshold", value)
    if value > 1:
        raise ValueError("threshold must be in [0, 1]")


__all__ = ["InferenceConfig", "validate_threshold"]
