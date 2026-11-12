"""Explainable LEFT/HOLD/RIGHT policy."""

from ..common.messages import DecisionState


class RulePolicy:
    def __init__(self, threshold: float = 0.2):
        if threshold < 0:
            raise ValueError("threshold must be non-negative")
        self.threshold = threshold

    def predict(self, state: DecisionState) -> str:
        if not state.target_visible or state.target_error is None:
            return "HOLD"
        if state.target_error < -self.threshold:
            return "LEFT"
        if state.target_error > self.threshold:
            return "RIGHT"
        return "HOLD"
