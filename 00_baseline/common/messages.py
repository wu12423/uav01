"""Small, serializable messages shared by perception and decision code."""

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Detection:
    class_id: int
    class_name: str
    confidence: float
    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def center_x(self) -> float:
        return (self.x1 + self.x2) / 2.0


@dataclass
class PerceptionResult:
    frame_id: int
    image_width: int
    image_height: int
    detections: List[Detection] = field(default_factory=list)
    inference_time_ms: float = 0.0
    capture_timestamp: Optional[float] = None


@dataclass
class DecisionState:
    frame_id: int
    image_width: int
    image_height: int
    target_visible: bool
    target_class: Optional[str] = None
    target_confidence: Optional[float] = None
    target_error: Optional[float] = None
    timestamp: Optional[float] = None


def build_decision_state(perception: PerceptionResult, target_class: str) -> DecisionState:
    candidates = [d for d in perception.detections if d.class_name == target_class]
    target = max(candidates, key=lambda item: item.confidence, default=None)
    if target is None or perception.image_width <= 0:
        return DecisionState(perception.frame_id, perception.image_width, perception.image_height,
                             False, timestamp=perception.capture_timestamp)
    half_width = perception.image_width / 2.0
    error = (target.center_x - half_width) / half_width
    return DecisionState(perception.frame_id, perception.image_width, perception.image_height, True,
                         target.class_name, target.confidence, max(-1.0, min(1.0, error)),
                         perception.capture_timestamp)
